"""
Pipeline-Runner: Scraper (headless, --no-pause) -> Link-Rot-Checker.

Alle Ausgaben landen zusätzlich in data/automation.log.

Aufruf:
    venv\\Scripts\\python.exe scraper\\run_pipeline.py
    venv\\Scripts\\python.exe scraper\\run_pipeline.py --no-pause
"""

import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJEKT_DIR = BASE_DIR.parent
LOG_PATH = PROJEKT_DIR / "data" / "automation.log"

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def log(line: str):
    print(line, flush=True)
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as datei:
            datei.write(line + "\n")
    except Exception as exc:
        print(f"[WARN] Log konnte nicht geschrieben werden: {exc}", file=sys.stderr, flush=True)


def run_step(name: str, skript: Path, args: list[str]) -> bool:
    """Führt ein Skript aus, streamt die Ausgabe ins Log und liefert den Erfolg."""
    if not skript.exists():
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | ERROR   | {name}: Datei fehlt: {skript}")
        return False

    log("")
    log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | INFO    | ===== START {name} =====")
    start = datetime.now()

    umgebung = os.environ.copy()
    umgebung["PYTHONIOENCODING"] = "utf-8"
    umgebung["PYTHONUTF8"] = "1"

    try:
        prozess = subprocess.Popen(
            [sys.executable, str(skript), *args],
            cwd=str(BASE_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=umgebung,
        )
    except Exception as exc:
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | ERROR   | {name} konnte nicht starten: {exc}")
        return False

    try:
        for zeile in prozess.stdout:
            log(zeile.rstrip())
        rueckgabe = prozess.wait()
    except KeyboardInterrupt:
        prozess.terminate()
        try:
            prozess.wait(timeout=10)
        except subprocess.TimeoutExpired:
            prozess.kill()
        raise

    dauer = (datetime.now() - start).total_seconds()
    status = "OK" if rueckgabe == 0 else f"FEHLER (Exit {rueckgabe})"
    log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | INFO    | ===== ENDE {name}: {status} in {dauer:.1f}s =====")
    return rueckgabe == 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Tägliche Scraping-Pipeline")
    parser.add_argument("--no-pause", action="store_true", help="Am Ende nicht auf Enter warten")
    parser.add_argument(
        "--publish",
        action="store_true",
        help="data/jobs.db nach frontend/data/jobs.db kopieren, committen und auf main pushen",
    )
    return parser.parse_args(argv)


def publish_frontend_db() -> bool:
    """Kopiert data/jobs.db nach frontend/data/jobs.db und pusht Aenderungen auf main."""
    src_db = PROJEKT_DIR / "data" / "jobs.db"
    dst_db = PROJEKT_DIR / "frontend" / "data" / "jobs.db"
    rel_db = "frontend/data/jobs.db"

    if not src_db.exists():
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | ERROR   | Publish: Quelle fehlt: {src_db}")
        return False

    log("")
    log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | INFO    | ===== START Publish (Snapshot + Git Push) =====")
    try:
        dst_db.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_db, dst_db)
    except Exception as exc:
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | ERROR   | DB-Kopie fehlgeschlagen: {exc}")
        return False

    def run_git(git_args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *git_args],
            cwd=str(PROJEKT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    status = run_git(["status", "--porcelain", "--", rel_db])
    if status.returncode != 0:
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | ERROR   | git status fehlgeschlagen: {status.stderr.strip()}")
        return False

    if not status.stdout.strip():
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | INFO    | Keine Aenderungen an {rel_db} - kein Push noetig.")
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | INFO    | ===== ENDE Publish: OK (unveraendert) =====")
        return True

    add_res = run_git(["add", rel_db])
    if add_res.returncode != 0:
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | ERROR   | git add fehlgeschlagen: {add_res.stderr.strip()}")
        return False

    commit_msg = f"chore(data): daily job scrape {datetime.now():%Y-%m-%d}"
    commit_res = run_git(["commit", "-m", commit_msg])
    if commit_res.returncode != 0:
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | ERROR   | git commit fehlgeschlagen: {commit_res.stderr.strip()}")
        return False

    pull_res = run_git(["pull", "--rebase", "--autostash", "origin", "main"])
    if pull_res.returncode != 0:
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | WARN    | git pull --rebase Warnung: {pull_res.stderr.strip()}")

    push_res = run_git(["push", "origin", "main"])
    if push_res.returncode != 0:
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | ERROR   | git push fehlgeschlagen: {push_res.stderr.strip()}")
        return False

    log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | INFO    | Gepusht auf origin/main ({commit_msg}) -> Vercel-Deploy getriggert.")
    log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | INFO    | ===== ENDE Publish: OK =====")
    return True


def main(argv=None) -> int:
    args = parse_args(argv)

    log("")
    log("#" * 60)
    log(f"# Pipeline-Lauf gestartet: {datetime.now():%Y-%m-%d %H:%M:%S}")
    log(f"# Python: {sys.executable}")
    log("#" * 60)

    ergebnisse = []
    ergebnisse.append(("Scraper", run_step("Scraper", BASE_DIR / "crawler.py", ["--no-pause"])))
    ergebnisse.append(("Link-Checker", run_step("Link-Checker", BASE_DIR / "check_links.py", [])))
    if args.publish:
        if ergebnisse[0][1]:
            ergebnisse.append(("Publish", publish_frontend_db()))
        else:
            log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | WARN    | Publish uebersprungen, weil der Scraper fehlgeschlagen ist.")

    fehlgeschlagen = [name for name, ok in ergebnisse if not ok]
    log("")
    log(
        f"{datetime.now():%Y-%m-%d %H:%M:%S} | INFO    | Pipeline beendet. "
        f"Status: {'OK' if not fehlgeschlagen else 'MIT FEHLERN: ' + ', '.join(fehlgeschlagen)}"
    )

    if not args.no_pause and sys.stdin and sys.stdin.isatty():
        try:
            input("\nPress Enter to exit...")
        except EOFError:
            pass

    return 0 if not fehlgeschlagen else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log(f"{datetime.now():%Y-%m-%d %H:%M:%S} | WARN    | Pipeline abgebrochen.")
        sys.exit(130)
