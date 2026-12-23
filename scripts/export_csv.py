"""Export all historical records to a CSV file in data/exports/.
Usage:  python scripts/export_csv.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets Python find psm_database

from datetime import datetime

from psm_database import db_session, records
from psm_database.config import get_db_path, get_export_dir


def main() -> int:
    if not get_db_path().exists():
        print("Database not found:", get_db_path())
        return 1
    get_export_dir().mkdir(parents=True, exist_ok=True)
    out = get_export_dir() / f"psm_dataset_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with db_session(readonly=True) as conn:
        n = records.export_records_csv(conn, out)
    print(f"Exported {n} record(s) to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
