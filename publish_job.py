#!/usr/bin/env python3
"""Publish a pending direct job listing into both SQLite databases, optionally
send a confirmation email via Resend, and push the frontend DB snapshot to main.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent
DB_PATHS = [
    ROOT_DIR / "data" / "jobs.db",
    ROOT_DIR / "frontend" / "data" / "jobs.db",
]
TRACKED_DB_REL = "frontend/data/jobs.db"
DEFAULT_FROM_EMAIL = "Swiss Web3 Jobs <onboarding@resend.dev>"
KNOWN_ATS_DOMAINS = (
    "greenhouse.io",
    "lever.co",
    "workday.com",
    "myworkdayjobs.com",
    "ashbyhq.com",
    "personio.de",
    "personio.com",
    "smartrecruiters.com",
    "breezy.hr",
)
URL_SHORTENER_DOMAINS = (
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "ow.ly",
    "is.gd",
    "buff.ly",
    "rb.gy",
    "shorturl.at",
    "cutt.ly",
    "rebrand.ly",
    "tiny.cc",
)
CO_AUTHOR_TRAILER = (
    "Co-authored-by: OpenBot <335604065+openbotgit[bot]@users.noreply.github.com>"
)

REQUIRED_FIELDS = (
    "listingId",
    "title",
    "company",
    "website",
    "location",
    "employmentType",
    "apply",
    "description",
    "billingEmail",
)


def load_env_fallback() -> None:
    """Load RESEND_API_KEY / MAIL_FROM from local .env files if not in env."""
    for env_path in (
        ROOT_DIR / "frontend" / ".env.local",
        ROOT_DIR / "frontend" / ".env",
        ROOT_DIR / ".env",
    ):
        if not env_path.is_file():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key in ("RESEND_API_KEY", "MAIL_FROM") and key not in os.environ:
                os.environ[key] = val


def parse_payload(raw_json: str | None, file_path: str | None) -> dict[str, str]:
    if file_path:
        raw_text = Path(file_path).read_text(encoding="utf-8")
    elif raw_json and raw_json != "-":
        raw_text = raw_json
    elif not sys.stdin.isatty():
        raw_text = sys.stdin.read()
    else:
        raise ValueError("Provide a JSON string argument, --file, or pipe JSON via stdin.")

    data = json.loads(raw_text)
    if not isinstance(data, dict):
        raise ValueError("JSON payload must be an object.")

    missing = [k for k in REQUIRED_FIELDS if not str(data.get(k, "")).strip()]
    if missing:
        raise ValueError(f"Missing required field(s): {', '.join(missing)}")

    return {k: str(v).strip() for k, v in data.items()}


def normalize_website(website: str) -> str:
    url = website.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url


def extract_domain(value: str) -> str:
    raw = value.strip()
    if "@" in raw and "://" not in raw:
        return raw.split("@", 1)[1].strip().lower().removeprefix("www.")
    parsed = urllib.parse.urlparse(normalize_website(raw))
    return (parsed.hostname or "").lower().removeprefix("www.")


def matches_domain(host: str, target: str) -> bool:
    return host == target or host.endswith(f".{target}")


def check_phishing_risk(data: dict[str, str]) -> bool:
    """Return True if safe to proceed (or user confirmed)."""
    website_domain = extract_domain(data["website"])
    apply_domain = extract_domain(data["apply"])

    is_shortener = any(matches_domain(apply_domain, s) for s in URL_SHORTENER_DOMAINS)
    same_org = bool(
        website_domain
        and apply_domain
        and (
            matches_domain(apply_domain, website_domain)
            or matches_domain(website_domain, apply_domain)
        )
    )
    known_ats = any(matches_domain(apply_domain, ats) for ats in KNOWN_ATS_DOMAINS)

    if not is_shortener and (same_org or known_ats):
        return True

    reason = (
        "URL-Shortener erkannt"
        if is_shortener
        else "Apply-Domain stimmt nicht mit Website-Domain oder bekannten ATS-Domains überein"
    )
    print(
        f"\033[91m[PHISHING-WARNUNG]\033[0m \033[93m{reason}!\033[0m\n"
        f"  Website-Domain : {website_domain or '(unbekannt)'}\n"
        f"  Apply-Domain   : {apply_domain or '(unbekannt)'} ({data['apply']})",
        file=sys.stderr,
    )
    answer = input("Trotzdem veröffentlichen? [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def insert_job(db_path: Path, data: dict[str, str], is_featured: int = 1) -> int:
    if not db_path.is_file():
        raise FileNotFoundError(f"Database not found: {db_path}")

    website = normalize_website(data["website"])
    source_url = f"{website}#{data['listingId']}"
    posted_at = date.today().isoformat()
    dedupe_key = (
        f"{data['title'].lower()}|{data['company'].lower()}|{data['location'].lower()}"
    )

    with sqlite3.connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO jobs (
                title,
                company,
                location,
                employment_type,
                summary,
                source_url,
                apply_url,
                source_site,
                status,
                posted_at,
                dedupe_key,
                is_featured
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'direct', 'active', ?, ?, ?)
            """,
            (
                data["title"],
                data["company"],
                data["location"],
                data["employmentType"],
                data["description"],
                source_url,
                data["apply"],
                posted_at,
                dedupe_key,
                is_featured,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def send_live_email(data: dict[str, str]) -> None:
    api_key = os.environ.get("RESEND_API_KEY", "").strip()
    if not api_key:
        print("[email] RESEND_API_KEY not set; skipping live notification email.")
        return

    from_email = os.environ.get("MAIL_FROM", "").strip() or DEFAULT_FROM_EMAIL
    subject = f"Your job listing is now live! ({data['title']} - {data['listingId']})"
    text_body = (
        "Hello,\n\n"
        "Good news — your job listing is now live on Swiss Web3 Jobs!\n\n"
        f"Listing ID: {data['listingId']}\n"
        f"Job Title: {data['title']}\n"
        f"Company: {data['company']}\n"
        "URL: https://swissweb3jobs.ch\n\n"
        "Thank you for using Swiss Web3 Jobs.\n\n"
        "Best regards,\n"
        "Swiss Web3 Jobs\n"
    )
    payload = json.dumps(
        {
            "from": from_email,
            "to": [data["billingEmail"]],
            "subject": subject,
            "text": text_body,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "SwissWeb3Jobs-Publisher/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            print(f"[email] Live notification sent to {data['billingEmail']} (HTTP {resp.status}).")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"[email] Resend failed ({exc.code}): {detail}", file=sys.stderr)
    except Exception as exc:
        print(f"[email] Resend request failed: {exc}", file=sys.stderr)


def git_commit_and_push(data: dict[str, str]) -> None:
    subprocess.run(
        ["git", "-C", str(ROOT_DIR), "add", TRACKED_DB_REL],
        check=True,
    )
    commit_msg = f"Publish job listing {data['listingId']}: {data['title']}"
    subprocess.run(
        [
            "git",
            "-C",
            str(ROOT_DIR),
            "commit",
            "-m",
            commit_msg,
            "-m",
            CO_AUTHOR_TRAILER,
        ],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(ROOT_DIR), "push", "origin", "main"],
        check=True,
    )
    print("[git] Committed and pushed frontend/data/jobs.db to main.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Publish a pending job JSON payload to jobs.db and push to main."
    )
    parser.add_argument(
        "json_payload",
        nargs="?",
        help="JSON string from the admin email (or '-' / omit to read from stdin).",
    )
    parser.add_argument("--file", help="Optional path to a JSON file.")
    parser.add_argument(
        "--no-email",
        action="store_true",
        help="Skip sending the Resend live notification email.",
    )
    parser.add_argument(
        "--no-push",
        action="store_true",
        help="Skip git commit and push to main.",
    )
    parser.add_argument(
        "--no-featured",
        action="store_true",
        help="Insert job with is_featured=0 instead of 1.",
    )
    args = parser.parse_args()

    load_env_fallback()

    try:
        data = parse_payload(args.json_payload, args.file)
    except Exception as exc:
        print(f"Error parsing input: {exc}", file=sys.stderr)
        return 1

    if not check_phishing_risk(data):
        print("Abgebrochen.", file=sys.stderr)
        return 1

    is_featured = 0 if args.no_featured else 1

    for db_path in DB_PATHS:
        try:
            row_id = insert_job(db_path, data, is_featured=is_featured)
            print(f"[db] Inserted into {db_path.relative_to(ROOT_DIR)} (id={row_id}).")
        except sqlite3.IntegrityError as exc:
            print(
                f"[db] Could not insert into {db_path.relative_to(ROOT_DIR)} (duplicate?): {exc}",
                file=sys.stderr,
            )
            return 1

    if not args.no_email:
        send_live_email(data)

    if not args.no_push:
        git_commit_and_push(data)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())