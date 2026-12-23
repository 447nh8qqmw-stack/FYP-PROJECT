"""Restore psm.db from a backup file.  Your current database is backed up first.
Close the OCR tool before running this.
Usage:  python scripts/restore_backup.py                (lists backups)
        python scripts/restore_backup.py data/backups/psm_manual_20261208_101500.db
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets Python find psm_database

from pathlib import Path

from psm_database.backup import list_backups, restore_backup
from psm_database.config import get_backup_dir, get_db_path


def main() -> int:
    if len(sys.argv) < 2:
        items = list_backups(get_backup_dir())
        if not items:
            print("No backups found in", get_backup_dir())
            return 0
        print("Available backups (newest first):")
        for item in items:
            print(f"  {item['file']}   {item['size_kb']} KB   {item['modified']}")
        print("\nTo restore one:  python scripts/restore_backup.py data/backups/<file name>")
        return 0
    backup = Path(sys.argv[1])
    if not backup.is_file():
        print("Backup file not found:", backup)
        print("Run the script without arguments to list the available backups.")
        return 1
    print(f"This will REPLACE {get_db_path()} with {backup}.")
    print("A safety copy of the current database is made first.")
    if input("Type RESTORE to continue: ").strip() != "RESTORE":
        print("Cancelled. Nothing was changed.")
        return 0
    try:
        safety = restore_backup(backup, get_db_path(), get_backup_dir())
    except Exception as exc:
        print(f"Restore failed, your current database was not replaced: {exc}")
        return 1
    print("Restored.", f"Safety copy of the previous database: {safety}" if safety else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
