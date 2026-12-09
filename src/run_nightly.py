import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from db import DB_PATH

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "logs" / "nightly.log"

# Folder for a daily copy of the database (e.g. inside your OneDrive or Google Drive folder).
# Leave as None to skip the backup.
BACKUP_DIR = r"G:\My Drive\fc27-backup"

STEPS = [
    ("Add new cards", ["build_players.py"]),
    ("Load events", ["load_events.py"]),
    ("Daily tier prices", ["scrape_prices.py", "--tier", "daily"]),
    ("Weekly slice prices", ["scrape_prices.py", "--tier", "weekly"]),
]


def log(message):
    """Print a line and append it, with a timestamp, to logs/nightly.log."""
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def backup_database():
    """Copy fc27.db safely (even if something else has it open) into BACKUP_DIR."""
    target_dir = Path(BACKUP_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "fc27_backup.db"
    source = sqlite3.connect(DB_PATH)
    destination = sqlite3.connect(target)
    with destination:
        source.backup(destination)
    source.close()
    destination.close()
    return target


def main():
    LOG_FILE.parent.mkdir(exist_ok=True)
    log("=== Nightly run started ===")

    for name, args in STEPS:
        log(f"Starting: {name}")
        result = subprocess.run(
            [sys.executable, str(ROOT / "src" / args[0]), *args[1:]],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        # Keep the last few lines of each step's output (its summary) in the log
        for line in result.stdout.strip().splitlines()[-3:]:
            log(f"   {line}")
        if result.returncode != 0:
            log(f"   ERROR in {name}: {result.stderr.strip().splitlines()[-1:]}")

    if BACKUP_DIR:
        try:
            log(f"Backed up database to {backup_database()}")
        except Exception as error:
            log(f"   Backup failed: {error}")

    log("=== Nightly run finished ===")


if __name__ == "__main__":
    main()

