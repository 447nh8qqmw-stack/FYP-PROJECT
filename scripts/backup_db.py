"""Make a verified backup copy of psm.db in data/backups/.
Usage:  python scripts/backup_db.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets Python find psm_database

from psm_database.backup import backup_database, verify_backup_file
from psm_database.config import get_backup_dir, get_db_path


def main() -> int:
    path = get_backup_dir()
    try:
        backup = backup_database(get_db_path(), path, label="manual")
    except FileNotFoundError as exc:
        print(exc)
        return 1
    counts = verify_backup_file(backup)
    print(f"Backup created and verified: {backup}")
    print("  rows:", ", ".join(f"{t}={n}" for t, n in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
