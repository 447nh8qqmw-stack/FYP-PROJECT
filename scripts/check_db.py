"""Check that psm.db matches the ERD (seven tables) and is internally consistent.
Usage:  python scripts/check_db.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets Python find psm_database

from psm_database import connect
from psm_database.config import get_db_path
from psm_database.integrity import check_integrity, table_counts, verify_schema


def main() -> int:
    path = get_db_path()
    if not path.exists():
        print(f"Database not found: {path}")
        return 1
    conn = connect(path, readonly=True)
    try:
        schema_problems = verify_schema(conn)
        data_problems = check_integrity(conn)
        counts = table_counts(conn) if not schema_problems else {}
    finally:
        conn.close()
    print(f"Database: {path}")
    for table, n in counts.items():
        print(f"  {table:<15} {n} row(s)")
    print("Schema check   :", "OK" if not schema_problems else "FAILED")
    for p in schema_problems:
        print("   -", p)
    print("Integrity check:", "OK" if not data_problems else "FAILED")
    for p in data_problems:
        print("   -", p)
    return 0 if not (schema_problems or data_problems) else 1


if __name__ == "__main__":
    sys.exit(main())
