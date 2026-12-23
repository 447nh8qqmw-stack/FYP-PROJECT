"""Reset the password of any account (Pentadbir or Pelajar) from the terminal.

Use this if you forget the administrator password. Only someone with access to
this computer and the project folder can run it. The new password is typed at a
hidden prompt and stored only as a salted hash.
Usage (VS Code terminal, with (.venv) active):  python scripts/reset_password.py
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psm_database import backup, connect
from psm_database.config import get_backup_dir, get_db_path
from psm_database.security import MIN_PASSWORD_LENGTH
from web_ui import services


def main() -> int:
    path = get_db_path()
    if not path.exists():
        print(f"Database not found: {path}")
        return 1
    conn = connect(path)
    try:
        ident = input("E-mail or matric number of the account: ").strip()
        account = services.find_account(conn, ident)
        if account is None:
            print("No account found. Nothing was changed.")
            return 1
        print(f"Account: {account['nama']} <{account['emel']}> ({account['peranan']})")
        if input("Reset this password? [y/N]: ").strip().lower() != "y":
            print("Cancelled. Nothing was changed.")
            return 0
        print(f"New password (min {MIN_PASSWORD_LENGTH} characters, nothing is shown while you type).")
        new = getpass.getpass("New password     : ")
        again = getpass.getpass("Confirm password : ")
        backup.auto_daily_backup(path, get_backup_dir())
        try:
            services.set_password(conn, account["id_akaun"], new, again)
        except ValueError as exc:
            print(f"Not changed: {exc}")
            return 1
        print("Password changed. You can log in with the new password now.")
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing was changed.")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
