"""Test scripts/migrate_add_pensyarah.py on an OLD six-table database.
Run:  python -m unittest tests.test_migration -v
"""
import importlib.util
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from psm_database import accounts, connect, integrity, records

spec = importlib.util.spec_from_file_location("migrate", ROOT / "scripts" / "migrate_add_pensyarah.py")
migrate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migrate)

OLD_SCHEMA_PATCH = ("CHECK (PERANAN IN ('Pelajar', 'Pentadbir', 'Pensyarah'))",
                    "CHECK (PERANAN IN ('Pelajar', 'Pentadbir'))")


def make_old_database(path):
    """Build a database the way the six-table schema did (no PENSYARAH)."""
    statements = [s for s in migrate.schema_statements() if "PENSYARAH" not in s
                  or "CREATE TRIGGER IF NOT EXISTS TRG_PELAJAR" in s or "TRG_PENTADBIR" in s]
    conn = sqlite3.connect(path)
    for s in statements:
        s = s.replace(*OLD_SCHEMA_PATCH)
        s = s.replace("\n       OR EXISTS (SELECT 1 FROM PENSYARAH WHERE ID_AKAUN = NEW.ID_AKAUN)", "")
        conn.execute(s)
    conn.executemany("INSERT INTO KATEGORI VALUES (?, ?, ?)",
                     [(1, "Sistem Maklumat", ""), (2, "IoT", ""), (3, "Multimedia", ""), (4, "Penyelidikan", "")])
    conn.commit()
    conn.close()


class MigrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "old.db"
        make_old_database(self.db)
        conn = connect(self.db)
        self.admin = accounts.create_admin_account(conn, "Admin", "a@u.my", "S1", "admin-pass-ujian-01")
        self.student = accounts.create_student_account(conn, "Pelajar", "p@u.my", "M1", "pelajar-pass-01")
        self.rid = records.add_record(conn, self.admin["id_pentadbir"], 1, "Tajuk Lama Ujian",
                                      "Abstrak lama untuk ujian migrasi sahaja, bukan data sebenar.")
        conn.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_old_database_is_flagged_then_upgraded_without_losing_data(self):
        conn = connect(self.db)
        self.assertTrue(any("migrate_add_pensyarah" in p for p in integrity.verify_schema(conn)))
        with self.assertRaises(sqlite3.IntegrityError):  # old rule rejects the new role
            accounts.create_lecturer_account(conn, "Dr", "d@u.my", "P1", "pensyarah-pass-01")
        conn.close()

        self.assertTrue(migrate.migrate(self.db).startswith("Upgrade complete"))
        self.assertEqual(migrate.migrate(self.db), "Already upgraded. Nothing was changed.")

        conn = connect(self.db)
        self.assertEqual(integrity.verify_schema(conn), [])
        self.assertEqual(integrity.check_integrity(conn), [])
        self.assertEqual(accounts.verify_login(conn, "a@u.my", "admin-pass-ujian-01")["peranan"], "Pentadbir")
        self.assertEqual(accounts.verify_login(conn, "p@u.my", "pelajar-pass-01")["peranan"], "Pelajar")
        self.assertEqual(records.get_record(conn, self.rid)["tajuk"], "Tajuk Lama Ujian")
        lec = accounts.create_lecturer_account(conn, "Dr", "d@u.my", "P1", "pensyarah-pass-01")
        with self.assertRaises(sqlite3.DatabaseError):
            conn.execute("INSERT INTO PELAJAR (ID_AKAUN, NO_MATRIK) VALUES (?, 'X')", (lec["id_akaun"],))
        with self.assertRaises(sqlite3.DatabaseError):  # admin with records still protected
            with conn:
                conn.execute("DELETE FROM PENTADBIR WHERE ID_PENTADBIR=?", (self.admin["id_pentadbir"],))
        conn.close()


if __name__ == "__main__":
    unittest.main()
