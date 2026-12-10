"""
Link-Health-Checker für jobs.db.

Prüft alle aktiven Jobs (`status IN ('active', 'featured')`) über ihre `apply_url`
(Timeout 15s, 2 Retries bei Timeout/502/503/504/"envoy overloaded"):
- Hard-Dead: HTTP 404/410 oder Redirect auf eine allgemeine Start-/Karriereseite
  ohne Job-Slug/ID.
- Soft-404: HTTP 200 mit Expired-Texten (inkl. Playwright-Fallback für JS-Seiten).
- Temporäre Fehler (429, 500, 502, 503, 504, 403, Timeout, "envoy overloaded"):
  `failed_checks` hochzählen; erst bei >= 3 aufeinanderfolgenden Fehlern archivieren.
  Bei erfolgreichem Check wird `failed_checks` auf 0 zurückgesetzt.

Log: data/automation.log
"""

import argparse
import logging
import re
import sqlite3
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import db  # noqa: E402

LOG_PATH = Path(__file__).resolve().parent.parent / "data" / "automation.log"
TIMEOUT = 15
MAX_RETRIES = 2
RETRY_DELAYS = (1.5, 3.0)
DEAD_CODES = {404, 410}
RETRY_CODES = {502, 503, 504}
TEMP_CODES = {401, 403, 407, 408, 409, 418, 429, 500, 502, 503, 504}
MAX_FAILED_CHECKS = 3

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,de-CH;q=0.8,de;q=0.7",
}

GENERIC_CAREER_PATHS = {
    "",
    "/",
    "/jobs",
    "/en/jobs",
    "/careers",
    "/en/careers",
    "/career",
    "/karriere",
    "/de/karriere",
    "/open-positions",
    "/positions",
    "/vacancies",
    "/join-us",
    "/join",
    "/work-with-us",
    "/about",
    "/about-us",
    "/company",
    "/home",
    "/oops",
    "/not-found",
    "/404",
    "/error",
}

JOB_QUERY_KEYS = {"gh_jid", "jobid", "job_id", "id", "req", "position", "ashby_jid", "vacancyno"}

SOFT_404_PATTERNS = [
    "that job is no longer open for applications",
    "no longer open for applications",
    "no longer accepting applications",
    "no longer accepting",
    "the job you are looking for is no longer open",
    "is no longer open",
    "job has been filled",
    "position has been filled",
    "position has been closed",
    "posting has been closed",
    "vacancy has been closed",
    "vacancy is closed",
    "this job is closed",
    "job is closed",
    "job has expired",
    "position has expired",
    "job not found",
    "page not found",
    "it seems we cannot find this page",
    "we cannot find this page",
    "diese stelle ist nicht mehr verfügbar",
    "nicht mehr verfügbar",
    "nicht mehr aktiv",
    "stelle ist bereits besetzt",
    "stelle wurde besetzt",
    "inserat nicht gefunden",
    "seite nicht gefunden",
    "this job is no longer available",
    "this job may no longer be available",
    "position is no longer available",
    "the job you are looking for is no longer available",
    "this position has been filled",
    "application closed",
    "applications are closed",
]

TITLE_CLOSED_PATTERNS = (
    "job not found",
    "page not found",
    "inserat nicht gefunden",
    "seite nicht gefunden",
    "job is closed",
    "this job is closed",
    "position has been filled",
    "no longer accepting",
    "no longer available",
    "no longer open",
)

_VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
_SKIP_TAGS = {"script", "style", "noscript", "template", "svg"}

APPLY_BTN_RE = re.compile(
    r"\b(?:"
    r"apply(?:\s+(?:now|here|online|today|with\s+\w+|for\s+this\s+(?:job|position|role)))?"
    r"|submit\s+(?:your\s+)?application"
    r"|i['’]?m\s+interested"
    r"|(?:jetzt\s+|online\s+)?bewerben"
    r"|postuler(?:\s+maintenant)?"
    r")\b",
    re.IGNORECASE,
)
APPLY_BTN_EXCLUDE_RE = re.compile(
    r"\b(?:filter|filters|alert|alerts|cookie|cookies|similar|other\s+jobs|other\s+positions)\b",
    re.IGNORECASE,
)

_PLAYWRIGHT_APPLY_JS = """() => {
  const applyRe = /\\b(?:apply(?:\\s+(?:now|here|online|today|with\\s+\\w+|for\\s+this\\s+(?:job|position|role)))?|submit\\s+(?:your\\s+)?application|i['’]?m\\s+interested|(?:jetzt\\s+|online\\s+)?bewerben|postuler(?:\\s+maintenant)?)\\b/i;
  const excludeRe = /\\b(?:filter|filters|alert|alerts|cookie|cookies|similar|other\\s+jobs|other\\s+positions)\\b/i;
  const els = document.querySelectorAll('a, button, input[type="submit"], input[type="button"], [role="button"]');
  for (const el of els) {
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
    const style = window.getComputedStyle(el);
    if (!style || style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity || '1') === 0) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) continue;
    const label = (el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('title') || '').replace(/\\s+/g, ' ').trim();
    if (label && applyRe.test(label) && !excludeRe.test(label)) return true;
  }
  return false;
}"""

JS_ATS_DOMAINS = (
    "ashbyhq.com",
    "lever.co",
    "greenhouse.io",
    "myworkdayjobs.com",
    "smartrecruiters.com",
    "personio.de",
    "personio.com",
    "bamboohr.com",
    "recruitee.com",
    "rippling.com",
    "workable.com",
    "icims.com",
    "onlyfy.jobs",
    "join.com",
    "salesforce-sites.com",
    "force.com",
)


def setup_logging() -> logging.Logger:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("link_checker")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(message)s", "%Y-%m-%d %H:%M:%S"
    )

    datei = logging.FileHandler(LOG_PATH, encoding="utf-8")
    datei.setFormatter(formatter)
    logger.addHandler(datei)

    konsole = logging.StreamHandler(sys.stdout)
    konsole.setFormatter(formatter)
    logger.addHandler(konsole)

    return logger


def _open_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=30)
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA journal_mode = DELETE")
    return conn


def ensure_schema(db_path: Path) -> None:
    """Stellt sicher, dass `failed_checks` in der Ziel-DB vorhanden ist."""
    with _open_db(db_path) as conn:
        cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info(jobs)").fetchall()
        }
        if "failed_checks" not in cols:
            conn.execute(
                "ALTER TABLE jobs ADD COLUMN failed_checks INTEGER NOT NULL DEFAULT 0"
            )
            conn.commit()


class _VisiblePageParser(HTMLParser):
    """Extrahiert sichtbaren Text, Title/H1 und aktive Apply-Buttons ohne script/style."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_stack: list[str] = []
        self._hidden_stack: list[tuple[str, bool]] = []
        self._text_parts: list[str] = []
        self._title_h1_parts: list[str] = []
        self._in_title_h1 = 0
        self._btn_stack: list[tuple[str, bool, list[str]]] = []
        self.apply_buttons: list[str] = []

    @staticmethod
    def _is_hidden(attrs: dict[str, str]) -> bool:
        if "hidden" in attrs:
            return True
        if (attrs.get("aria-hidden") or "").lower() == "true":
            return True
        style = (attrs.get("style") or "").lower()
        return bool(re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", style))

    @staticmethod
    def _is_apply_label(label: str) -> bool:
        return bool(label and APPLY_BTN_RE.search(label) and not APPLY_BTN_EXCLUDE_RE.search(label))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attrs_dict = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if tag in _SKIP_TAGS:
            self._skip_stack.append(tag)
            return
        if self._skip_stack:
            return

        is_void = tag in _VOID_TAGS
        hidden = self._is_hidden(attrs_dict) or (self._hidden_stack[-1][1] if self._hidden_stack else False)
        if not is_void:
            self._hidden_stack.append((tag, hidden))
        if hidden:
            return

        if tag in ("title", "h1"):
            self._in_title_h1 += 1

        if tag == "input":
            itype = (attrs_dict.get("type") or "").lower()
            disabled = ("disabled" in attrs_dict) or ((attrs_dict.get("aria-disabled") or "").lower() == "true")
            if itype in ("submit", "button") and not disabled:
                label = re.sub(
                    r"\s+", " ", f"{attrs_dict.get('value', '')} {attrs_dict.get('aria-label', '')}"
                ).strip()
                if self._is_apply_label(label):
                    self.apply_buttons.append(label)
        elif tag in ("a", "button") or (attrs_dict.get("role") or "").lower() == "button":
            disabled = ("disabled" in attrs_dict) or ((attrs_dict.get("aria-disabled") or "").lower() == "true")
            self._btn_stack.append((
                tag,
                disabled,
                [attrs_dict.get("aria-label", ""), attrs_dict.get("title", "")],
            ))

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self._skip_stack:
            if tag in self._skip_stack:
                while self._skip_stack:
                    if self._skip_stack.pop() == tag:
                        break
            return
        if tag in _VOID_TAGS:
            return

        if self._btn_stack and self._btn_stack[-1][0] == tag:
            _, disabled, parts = self._btn_stack.pop()
            if not disabled:
                label = re.sub(r"\s+", " ", " ".join(p.strip() for p in parts if p and p.strip())).strip()
                if self._is_apply_label(label):
                    self.apply_buttons.append(label)

        if tag in ("title", "h1") and self._in_title_h1 > 0:
            self._in_title_h1 -= 1

        if self._hidden_stack:
            for idx in range(len(self._hidden_stack) - 1, -1, -1):
                if self._hidden_stack[idx][0] == tag:
                    del self._hidden_stack[idx:]
                    break

    def handle_data(self, data: str) -> None:
        if self._skip_stack:
            return
        if self._hidden_stack and self._hidden_stack[-1][1]:
            return
        self._text_parts.append(data)
        if self._in_title_h1 > 0:
            self._title_h1_parts.append(data)
        for _, _, parts in self._btn_stack:
            parts.append(data)


def parse_visible_html(raw_html: str) -> tuple[str, str, bool]:
    """Gibt `(visible_text, title_and_h1_lower, has_active_apply_button)` zurück."""
    parser = _VisiblePageParser()
    parser.feed(raw_html or "")
    parser.close()
    visible_text = re.sub(r"\s+", " ", " ".join(parser._text_parts)).strip()
    title_h1 = re.sub(r"\s+", " ", " ".join(parser._title_h1_parts)).strip().lower()
    return visible_text, title_h1, bool(parser.apply_buttons)


def strip_html_text(raw_html: str) -> str:
    visible_text, _, _ = parse_visible_html(raw_html)
    return visible_text


def extract_title_and_h1(raw_html: str) -> str:
    _, title_h1, _ = parse_visible_html(raw_html)
    return title_h1


def has_active_apply_button(raw_html: str) -> bool:
    _, _, has_apply = parse_visible_html(raw_html)
    return has_apply


def detect_soft_404(
    visible_text: str,
    title_h1: str = "",
    has_apply_button: bool = False,
) -> str | None:
    lower_text = (visible_text or "").lower()
    lower_title_h1 = (title_h1 or "").lower()

    # "404" nur werten, wenn es im Titel/H1 steht oder die Seite sehr kurz ist
    if re.search(r"\b404\b", lower_title_h1):
        return "Soft-404: '404' im Titel/Heading"
    if len(lower_text) < 600 and re.search(r"\b404\b", lower_text):
        return "Soft-404: '404' auf Fehlerseite"

    for pattern in TITLE_CLOSED_PATTERNS:
        if pattern in lower_title_h1:
            return f"Soft-404: '{pattern}' im Titel/Heading"

    if has_apply_button:
        return None

    for pattern in SOFT_404_PATTERNS:
        if pattern in lower_text:
            return f"Soft-404: '{pattern}'"

    return None


def detect_closed_html(raw_html: str) -> str | None:
    """Prüft sichtbaren HTML-Text (ohne script/style) auf Closed-Signale ohne Apply-Button."""
    visible_text, title_h1, has_apply = parse_visible_html(raw_html)
    return detect_soft_404(visible_text, title_h1, has_apply_button=has_apply)


def _norm_path(path: str) -> str:
    if path == "/":
        return "/"
    return path.rstrip("/").lower()


def _has_job_query(url_str: str) -> bool:
    query = parse_qs(urlparse(url_str).query)
    return any(k.lower() in JOB_QUERY_KEYS for k in query)


def _has_error_query(url_str: str) -> bool:
    query = parse_qs(urlparse(url_str).query)
    for k, vals in query.items():
        kl = k.lower()
        if kl in {"error", "not_found", "notfound"} and any(
            v.lower() in {"1", "true", "yes"} for v in vals
        ):
            return True
    return False


def is_dead_redirect(original_url: str, final_url: str) -> bool:
    """
    True, wenn die Ursprungs-URL einen konkreten Job-Pfad/-Parameter hatte,
    der Redirect aber auf eine allgemeine Start-/Karriere-/Fehlerseite führt.
    """
    orig_parsed = urlparse(original_url)
    final_parsed = urlparse(final_url)

    orig_path = _norm_path(orig_parsed.path)
    final_path = _norm_path(final_parsed.path)

    orig_was_specific = (
        orig_path not in GENERIC_CAREER_PATHS or _has_job_query(original_url)
    )
    if not orig_was_specific:
        return False

    if _has_error_query(final_url) and not _has_error_query(original_url):
        return True

    final_is_generic = (
        final_path in GENERIC_CAREER_PATHS and not _has_job_query(final_url)
    )
    if final_is_generic and orig_path != final_path:
        return True

    # Redirect von /firma/jobs/12345 zurück auf die Firmen-Übersicht /firma (ohne Job-Param)
    final_segments = [seg for seg in final_path.split("/") if seg]
    if (
        final_path != orig_path
        and orig_path.startswith(final_path + "/")
        and len(final_segments) <= 2
        and not _has_job_query(final_url)
    ):
        return True

    return False


def needs_playwright_fallback(url: str, visible_text: str) -> bool:
    if len(visible_text) < 200:
        return True
    host = urlparse(url).netloc.lower()
    return any(domain in host for domain in JS_ATS_DOMAINS)


class PlaywrightRenderer:
    """Lazy-Browser für JS-gerenderte Jobseiten (wird nur bei Bedarf gestartet)."""

    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._unavailable = False

    def render_page(self, url: str) -> tuple[str, str, str, bool] | None:
        """Rendert eine JS-Seite und gibt `(final_url, title_and_h1, body_text, has_apply)` zurück."""
        if self._unavailable:
            return None
        try:
            if self._browser is None:
                from playwright.sync_api import sync_playwright

                self._pw = sync_playwright().start()
                self._browser = self._pw.chromium.launch(headless=True)
        except Exception:
            self._unavailable = True
            return None

        page = None
        try:
            context = self._browser.new_context(user_agent=HEADERS["User-Agent"])
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=TIMEOUT * 1000)
            try:
                page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
            page.wait_for_timeout(1200)
            final_url = page.url or url
            body_text = page.evaluate("() => document.body ? document.body.innerText : ''") or ""
            h1_text = page.evaluate(
                "() => Array.from(document.querySelectorAll('h1')).map(e => e.innerText).join(' ')"
            ) or ""
            has_apply = bool(page.evaluate(_PLAYWRIGHT_APPLY_JS))
            title_text = page.title() or ""
            context.close()
            return final_url, f"{title_text} {h1_text}".lower(), f"{title_text}\n{body_text}", has_apply
        except Exception:
            if page is not None:
                try:
                    page.context.close()
                except Exception:
                    pass
            return None

    def close(self) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass


def check_url(
    session: requests.Session,
    url: str,
    renderer: PlaywrightRenderer,
) -> tuple[str, str]:
    """
    Rückgabe: (zustand, grund)
        "ok"        -> erreichbar und aktiv
        "dead"      -> Hard-Dead (404/410/Redirect) oder Soft-404
        "temporary" -> Timeout, 429, 5xx, "envoy overloaded", Netzwerkfehler
    """
    if not url or not url.startswith(("http://", "https://")):
        return "dead", "Ungültige URL"

    last_temp_reason = "Unbekannter Fehler"

    for attempt in range(MAX_RETRIES + 1):
        try:
            resp = session.get(url, allow_redirects=True, timeout=TIMEOUT)
            code = resp.status_code
            final_url = resp.url or url
            body_text = resp.text or ""
            resp.close()

            lower_body = body_text.lower()
            if "envoy overloaded" in lower_body:
                last_temp_reason = f"HTTP {code} (envoy overloaded)"
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAYS[attempt])
                    continue
                return "temporary", last_temp_reason

            if code in RETRY_CODES:
                last_temp_reason = f"HTTP {code}"
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAYS[attempt])
                    continue
                return "temporary", last_temp_reason

            if code in DEAD_CODES:
                return "dead", f"HTTP {code}"

            if code in TEMP_CODES or code >= 500:
                return "temporary", f"HTTP {code}"

            if 200 <= code < 400:
                if is_dead_redirect(url, final_url):
                    return "dead", f"Redirect auf Start-/Karriereseite ({final_url})"

                visible_text, title_h1, has_apply = parse_visible_html(body_text)
                soft_reason = detect_soft_404(
                    visible_text, title_h1, has_apply_button=has_apply
                )

                if needs_playwright_fallback(final_url, visible_text):
                    rendered = renderer.render_page(final_url)
                    if rendered:
                        rendered_url, rendered_title_h1, rendered_text, rendered_has_apply = rendered
                        if is_dead_redirect(url, rendered_url):
                            return "dead", f"JS-Redirect auf Start-/Karriereseite ({rendered_url})"
                        soft_rendered = detect_soft_404(
                            rendered_text,
                            rendered_title_h1,
                            has_apply_button=rendered_has_apply,
                        )
                        if soft_rendered:
                            return "dead", f"{soft_rendered} (JS)"
                        return "ok", f"HTTP {code}"

                if soft_reason:
                    return "dead", soft_reason

                return "ok", f"HTTP {code}"

            return "temporary", f"HTTP {code}"

        except requests.Timeout:
            last_temp_reason = "Timeout (15s)"
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAYS[attempt])
                continue
            return "temporary", last_temp_reason
        except requests.RequestException as exc:
            last_temp_reason = type(exc).__name__
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAYS[attempt])
                continue
            return "temporary", last_temp_reason

    return "temporary", last_temp_reason


def run(db_path: Path) -> int:
    log = setup_logging()
    log.info("=" * 60)
    log.info("Link-Health-Check gestartet. DB: %s", db_path)

    ensure_schema(db_path)

    stats = {"geprueft": 0, "aktiv": 0, "deaktiviert": 0, "temporaer": 0, "fehler": 0}
    deactivated_items: list[tuple[int, str, str, str, str]] = []
    temp_items: list[tuple[int, str, str, str, int]] = []

    with _open_db(db_path) as conn:
        conn.row_factory = sqlite3.Row
        jobs = conn.execute(
            "SELECT id, title, company, apply_url, posted_at, COALESCE(failed_checks, 0) AS failed_checks "
            "FROM jobs WHERE status IN ('active', 'featured') ORDER BY id"
        ).fetchall()

    log.info("%d aktive Jobs gefunden.", len(jobs))

    renderer = PlaywrightRenderer()
    try:
        with requests.Session() as session:
            session.headers.update(HEADERS)

            for job in jobs:
                stats["geprueft"] += 1
                job_id = job["id"]
                titel = job["title"]
                firma = job["company"]
                apply_url = job["apply_url"] or ""
                posted_at = job["posted_at"]

                if db.is_expired_posted_at(posted_at):
                    reason = f"Max-Age > {db.MAX_JOB_AGE_DAYS} Tage (posted_at={posted_at})"
                    with _open_db(db_path) as conn:
                        conn.execute(
                            "UPDATE jobs SET status = 'archived' WHERE id = ?",
                            (job_id,),
                        )
                        conn.commit()
                    stats["deaktiviert"] += 1
                    deactivated_items.append((job_id, titel, firma, apply_url, reason))
                    log.info("TOT  [id=%s] %s (%s) -> %s | %s", job_id, titel, firma, reason, apply_url)
                    continue

                if apply_url.lower().startswith("mailto:"):
                    stats["aktiv"] += 1
                    continue

                try:
                    zustand, grund = check_url(session, apply_url, renderer)

                    if zustand == "dead":
                        with _open_db(db_path) as conn:
                            conn.execute(
                                "UPDATE jobs SET status = 'archived' WHERE id = ?",
                                (job_id,),
                            )
                            conn.commit()
                        stats["deaktiviert"] += 1
                        deactivated_items.append((job_id, titel, firma, apply_url, grund))
                        log.info("TOT  [id=%s] %s (%s) -> %s | %s", job_id, titel, firma, grund, apply_url)

                    elif zustand == "temporary":
                        new_fails = int(job["failed_checks"]) + 1
                        if new_fails >= MAX_FAILED_CHECKS:
                            with _open_db(db_path) as conn:
                                conn.execute(
                                    "UPDATE jobs SET status = 'archived', failed_checks = ? WHERE id = ?",
                                    (new_fails, job_id),
                                )
                                conn.commit()
                            stats["deaktiviert"] += 1
                            reason_3x = f"{grund} ({new_fails}x in Folge)"
                            deactivated_items.append((job_id, titel, firma, apply_url, reason_3x))
                            log.info("TOT  [id=%s] %s (%s) -> %s | %s", job_id, titel, firma, reason_3x, apply_url)
                        else:
                            with _open_db(db_path) as conn:
                                conn.execute(
                                    "UPDATE jobs SET failed_checks = ? WHERE id = ?",
                                    (new_fails, job_id),
                                )
                                conn.commit()
                            stats["temporaer"] += 1
                            stats["aktiv"] += 1
                            temp_items.append((job_id, titel, firma, grund, new_fails))
                            log.warning(
                                "TEMP [id=%s] %s (%s) -> %s (failed_checks=%d/%d) | %s",
                                job_id, titel, firma, grund, new_fails, MAX_FAILED_CHECKS, apply_url,
                            )

                    else:
                        if int(job["failed_checks"]) != 0:
                            with _open_db(db_path) as conn:
                                conn.execute(
                                    "UPDATE jobs SET failed_checks = 0 WHERE id = ?",
                                    (job_id,),
                                )
                                conn.commit()
                        stats["aktiv"] += 1
                        log.info("OK   [id=%s] %s (%s)", job_id, titel, firma)

                except Exception as exc:
                    stats["fehler"] += 1
                    log.exception("Unerwarteter Fehler bei [id=%s] %s: %s", job_id, titel, exc)
    finally:
        renderer.close()

    log.info("-" * 60)
    log.info(
        "REPORT: %d geprueft | %d aktiv | %d deaktiviert | %d temporaere Fehler | %d Ausnahmen",
        stats["geprueft"],
        stats["aktiv"],
        stats["deaktiviert"],
        stats["temporaer"],
        stats["fehler"],
    )
    if deactivated_items:
        log.info("Deaktivierte Inserate:")
        for jid, jtitle, jcomp, jurl, jreason in deactivated_items:
            log.info("  - [id=%s] %s (%s) | Grund: %s | URL: %s", jid, jtitle, jcomp, jreason, jurl)
    if temp_items:
        log.info("Temporaere Fehler (bleiben aktiv bis 3x):")
        for jid, jtitle, jcomp, jreason, jfails in temp_items:
            log.info("  - [id=%s] %s (%s) | %s (%d/%d)", jid, jtitle, jcomp, jreason, jfails, MAX_FAILED_CHECKS)
    log.info("=" * 60)
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Link-Health-Check für jobs.db")
    parser.add_argument(
        "--db",
        type=Path,
        default=db.DB_PATH,
        help="Pfad zur SQLite-Datenbank (Standard: data/jobs.db)",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    try:
        args = parse_args()
        sys.exit(run(args.db.resolve()))
    except KeyboardInterrupt:
        print("\nAbgebrochen.")
        sys.exit(130)