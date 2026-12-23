"""Create an administrator (Pentadbir) account securely.

The password is typed at a hidden prompt and stored only as a salted hash.
Administrator accounts can only be created with this script - the OCR tool and
the future registration page cannot create them.
Usage (run in the VS Code terminal):  python scripts/create_admin.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets Python find psm_database

import getpass

from psm_database import accounts, connect
from psm_database.config import get_db_path
from psm_database.security import MIN_PASSWORD_LENGTH


def main() -> int:
    path = get_db_path()
    if not path.exists():
        print(f"Database not found: {path}\nRun  python scripts/init_db.py  first.")
        return 1
    conn = connect(path)
    try:
        existing = accounts.list_admins(conn)
        if existing:
            print("Administrator account(s) already in the database:")
            for a in existing:
                print(f"  ID {a['id_pentadbir']}: {a['nama']} <{a['emel']}> staff no. {a['no_staf']}")
            if input("Create another administrator? [y/N]: ").strip().lower() != "y":
                return 0

        print("Create administrator account (Ctrl+C to cancel)")
        nama = input("Full name        : ").strip()
        emel = input("E-mail           : ").strip()
        no_staf = input("Staff number     : ").strip()
        print(f"Password (min {MIN_PASSWORD_LENGTH} characters, nothing is shown while you type).")
        password = getpass.getpass("Password         : ")
        if password != getpass.getpass("Confirm password : "):
            print("The two passwords are different. Nothing was created.")
            return 1
        try:
            result = accounts.create_admin_account(conn, nama, emel, no_staf, password)
        except ValueError as exc:
            print(f"Not created: {exc}")
            return 1
        print(f"\nAdministrator created (ID_PENTADBIR = {result['id_pentadbir']}).")
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing was created.")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
