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
import html
import logging
import re
import sqlite3
import sys
import time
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
    "the job you are looking for is no longer open",
    "is no longer open",
    "job has been filled",
    "position has been closed",
    "posting has been closed",
    "vacancy has been closed",
    "vacancy is closed",
    "this job is closed",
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
]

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


def ensure_schema(db_path: Path) -> None:
    """Stellt sicher, dass `failed_checks` in der Ziel-DB vorhanden ist."""
    with sqlite3.connect(str(db_path)) as conn:
        cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info(jobs)").fetchall()
        }
        if "failed_checks" not in cols:
            conn.execute(
                "ALTER TABLE jobs ADD COLUMN failed_checks INTEGER NOT NULL DEFAULT 0"
            )
            conn.commit()


def strip_html_text(raw_html: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html)
    cleaned = re.sub(r"(?s)<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_title_and_h1(raw_html: str) -> str:
    parts = []
    for tag in ("title", "h1"):
        for match in re.findall(rf"(?is)<{tag}[^>]*>(.*?)</{tag}>", raw_html):
            parts.append(strip_html_text(match))
    return " ".join(parts).lower()


def detect_soft_404(visible_text: str, title_h1: str = "") -> str | None:
    lower_text = visible_text.lower()
    for pattern in SOFT_404_PATTERNS:
        if pattern in lower_text:
            return f"Soft-404: '{pattern}'"

    # "404" nur werten, wenn es im Titel/H1 steht oder die Seite sehr kurz ist
    if re.search(r"\b404\b", title_h1):
        return "Soft-404: '404' im Titel/Heading"
    if len(lower_text) < 600 and re.search(r"\b404\b", lower_text):
        return "Soft-404: '404' auf Fehlerseite"
    return None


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

    def render_page(self, url: str) -> tuple[str, str, str] | None:
        """Rendert eine JS-Seite und gibt `(final_url, title_and_h1, body_text)` zurück."""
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
            title_text = page.title() or ""
            context.close()
            return final_url, f"{title_text} {h1_text}".lower(), f"{title_text}\n{body_text}"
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

                visible_text = strip_html_text(body_text)
                title_h1 = extract_title_and_h1(body_text)
                soft_reason = detect_soft_404(visible_text, title_h1)
                if soft_reason:
                    return "dead", soft_reason

                if needs_playwright_fallback(final_url, visible_text):
                    rendered = renderer.render_page(final_url)
                    if rendered:
                        rendered_url, rendered_title_h1, rendered_text = rendered
                        if is_dead_redirect(url, rendered_url):
                            return "dead", f"JS-Redirect auf Start-/Karriereseite ({rendered_url})"
                        soft_rendered = detect_soft_404(rendered_text, rendered_title_h1)
                        if soft_rendered:
                            return "dead", f"{soft_rendered} (JS)"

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

    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        jobs = conn.execute(
            "SELECT id, title, company, apply_url, COALESCE(failed_checks, 0) AS failed_checks "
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

                if apply_url.lower().startswith("mailto:"):
                    stats["aktiv"] += 1
                    continue

                try:
                    zustand, grund = check_url(session, apply_url, renderer)

                    if zustand == "dead":
                        with sqlite3.connect(str(db_path)) as conn:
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
                            with sqlite3.connect(str(db_path)) as conn:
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
                            with sqlite3.connect(str(db_path)) as conn:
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
                            with sqlite3.connect(str(db_path)) as conn:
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