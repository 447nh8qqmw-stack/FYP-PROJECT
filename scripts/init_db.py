"""Create psm.db with the seven tables and the four official categories.

Safe to run again at any time: it never deletes or overwrites existing data.
Usage:  python scripts/init_db.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets Python find psm_database

from psm_database import connect, init_database
from psm_database.config import get_db_path
from psm_database.integrity import check_integrity, table_counts, verify_schema


def main() -> int:
    path = get_db_path()
    existed = path.exists()
    init_database(path)
    conn = connect(path)
    try:
        problems = verify_schema(conn) + check_integrity(conn)
        counts = table_counts(conn)
    finally:
        conn.close()

    print(("Existing database checked: " if existed else "New database created: ") + str(path))
    for table, n in counts.items():
        print(f"  {table:<15} {n} row(s)")
    if problems:
        print("\nPROBLEMS FOUND:")
        for p in problems:
            print("  -", p)
        if any("migrate_add_pensyarah" in p for p in problems):
            print("\nThis is an older database. Run once: python scripts/migrate_add_pensyarah.py")
        else:
            print("\nThis file does not match the ERD. Rename it (do not delete it)"
                  " and run this script again to create a correct database.")
        return 1
    print("\nSchema matches the ERD. Next step: python scripts/create_admin.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
