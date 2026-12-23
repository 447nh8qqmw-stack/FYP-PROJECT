"""One-time upgrade: add the Pensyarah (lecturer) role to an existing psm.db.

What it changes (nothing else is touched, no record is deleted):
  1. AKAUN_PENGGUNA: PERANAN may now also be 'Pensyarah'. SQLite cannot edit
     a CHECK rule in place, so the table is rebuilt with the same columns and
     every existing account is copied across with the same ID_AKAUN.
  2. New table PENSYARAH (ID_PENSYARAH, ID_AKAUN, NO_STAF).
  3. The XOR triggers now cover three profiles (Pelajar / Pentadbir / Pensyarah).

Safety:
  * a verified backup (data/backups/psm_sebelum_pensyarah_<date>.db) is made first;
  * everything happens in ONE transaction: if any check fails, nothing changes;
  * row counts of all tables, foreign keys and integrity are checked before commit;
  * running it again on an upgraded database does nothing.

Usage (VS Code terminal, (.venv) active, web app and OCR tool closed):
    python scripts/migrate_add_pensyarah.py
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psm_database import backup
from psm_database.config import get_backup_dir, get_db_path
from psm_database.integrity import check_integrity, verify_schema

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "psm_database" / "schema.sql"
OLD_TRIGGERS = ("TRG_PELAJAR_XOR_INSERT", "TRG_PELAJAR_XOR_UPDATE", "TRG_PENTADBIR_XOR_INSERT",
                "TRG_PENTADBIR_XOR_UPDATE", "TRG_PENSYARAH_XOR_INSERT", "TRG_PENSYARAH_XOR_UPDATE",
                "TRG_AKAUN_PERANAN_TETAP")
ACCOUNT_COLUMNS = "ID_AKAUN, NAMA_PENGGUNA, EMEL, HASH_KATA_LALUAN, PERANAN"


def schema_statements() -> list:
    """Split schema.sql into complete SQL statements (triggers contain ';')."""
    statements, current = [], []
    for line in SCHEMA_PATH.read_text(encoding="utf-8").splitlines():
        if not current and (not line.strip() or line.strip().startswith("--")):
            continue
        current.append(line)
        text = "\n".join(current)
        if sqlite3.complete_statement(text):
            statements.append(text.strip())
            current = []
    return statements


def needs_upgrade(conn) -> bool:
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='AKAUN_PENGGUNA'").fetchone()
    has_table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='PENSYARAH'").fetchone()
    return sql is None or "'Pensyarah'" not in sql[0] or not has_table


def counts(conn) -> dict:
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}


def migrate(path: Path) -> str:
    conn = sqlite3.connect(path, isolation_level=None)  # manual BEGIN / COMMIT
    try:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='AKAUN_PENGGUNA'").fetchone() is None:
            raise RuntimeError("This file has no AKAUN_PENGGUNA table. Is it the right psm.db?")
        if not needs_upgrade(conn):
            return "Already upgraded. Nothing was changed."
        before = counts(conn)
        statements = schema_statements()
        create_account = next(s for s in statements if "CREATE TABLE IF NOT EXISTS AKAUN_PENGGUNA" in s)

        conn.execute("PRAGMA foreign_keys = OFF")          # required while a table is rebuilt
        conn.execute("BEGIN IMMEDIATE")
        try:
            for name in OLD_TRIGGERS:
                conn.execute(f"DROP TRIGGER IF EXISTS {name}")
            conn.execute(create_account.replace("CREATE TABLE IF NOT EXISTS AKAUN_PENGGUNA",
                                                "CREATE TABLE AKAUN_PENGGUNA_BARU"))
            conn.execute(f"INSERT INTO AKAUN_PENGGUNA_BARU ({ACCOUNT_COLUMNS}) "
                         f"SELECT {ACCOUNT_COLUMNS} FROM AKAUN_PENGGUNA")
            conn.execute("DROP TABLE AKAUN_PENGGUNA")
            conn.execute("ALTER TABLE AKAUN_PENGGUNA_BARU RENAME TO AKAUN_PENGGUNA")
            for statement in statements:     # PENSYARAH table + all triggers (IF NOT EXISTS)
                conn.execute(statement)

            after = counts(conn)
            lost = {t: (n, after.get(t)) for t, n in before.items() if after.get(t) != n}
            if lost:
                raise RuntimeError(f"Row counts changed: {lost}")
            fk = conn.execute("PRAGMA foreign_key_check").fetchall()
            if fk:
                raise RuntimeError(f"Foreign key problems: {fk[:5]}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.execute("PRAGMA foreign_keys = ON")

        conn.row_factory = sqlite3.Row
        problems = verify_schema(conn) + check_integrity(conn)
        if problems:
            raise RuntimeError("Upgrade finished but checks report: " + "; ".join(problems))
        return ("Upgrade complete. " + ", ".join(f"{t}: {n}" for t, n in sorted(counts(conn).items())))
    finally:
        conn.close()


def main() -> int:
    path = get_db_path()
    if not path.exists():
        print(f"Database not found: {path}")
        return 1
    print(f"Database: {path}")
    conn = sqlite3.connect(path)
    try:
        if not needs_upgrade(conn):
            print("Already upgraded. Nothing was changed.")
            return 0
    finally:
        conn.close()
    saved = backup.backup_database(path, get_backup_dir(), label="sebelum_pensyarah")
    print(f"Backup  : {saved}")
    try:
        print(migrate(path))
    except Exception as exc:
        print(f"\nUPGRADE CANCELLED - nothing was changed.\nReason: {exc}\n"
              f"Your backup is still at: {saved}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
