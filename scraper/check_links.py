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
    "/careers",
    "/career",
    "/karriere",
    "/open-positions",
    "/positions",
    "/vacancies",
    "/join-us",
    "/join",
    "/work-with-us",
}

JOB_QUERY_KEYS = {"gh_jid", "jobid", "job_id", "id", "req", "position", "ashby_jid"}

SOFT_404_PATTERNS = [
    "that job is no longer open for applications",
    "no longer accepting applications",
    "job has been filled",
    "position has been closed",
    "job not found",
    "diese stelle ist nicht mehr verfügbar",
    "stelle ist bereits besetzt",
    "this job is no longer available",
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


def is_dead_redirect(original_url: str, final_url: str) -> bool:
    """
    True, wenn die Ursprungs-URL einen konkreten Job-Pfad/-Parameter hatte,
    der Redirect aber auf eine allgemeine Start- oder Karriereseite führt.
    """
    orig_parsed = urlparse(original_url)
    final_parsed = urlparse(final_url)

    orig_path = _norm_path(orig_parsed.path)
    final_path = _norm_path(final_parsed.path)

    orig_was_specific = (
        orig_path not in GENERIC_CAREER_PATHS or _has_job_query(original_url)
    )
    final_is_generic = (
        final_path in GENERIC_CAREER_PATHS and not _has_job_query(final_url)
    )
    return orig_was_specific and final_is_generic and orig_path != final_path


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

    def render_text(self, url: str) -> str | None:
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
            page.wait_for_timeout(2000)
            body_text = page.evaluate("() => document.body ? document.body.innerText : ''")
            title_text = page.title() or ""
            context.close()
            return f"{title_text}\n{body_text}"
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
                    rendered = renderer.render_text(final_url)
                    if rendered:
                        soft_rendered = detect_soft_404(rendered, rendered[:300].lower())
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