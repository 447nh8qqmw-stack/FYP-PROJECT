"""Tests for CSV import (web_ui/record_import.py). Temporary databases only.
Run:  python -m unittest tests.test_record_import -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from psm_database import accounts, connect, init_database, records
from web_ui import record_import as RI

ABS = "Abstrak ujian import CSV sahaja, bukan data penyelidikan sebenar untuk tesis ini."


def csv_bytes(rows, header="TAJUK,KATEGORI,TAHUN,ABSTRAK_BM", sep=",", encoding="utf-8-sig"):
    lines = [header] + [sep.join(f'"{v}"' for v in r) for r in rows]
    return "\r\n".join(lines).encode(encoding)


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "i.db"
        init_database(self.db)
        self.conn = connect(self.db)
        self.aid = accounts.create_admin_account(self.conn, "A", "a@u.my", "S1", "admin-pass-ujian-01")["id_pentadbir"]
        records.add_record(self.conn, self.aid, 1, "Sistem Tempahan Bilik Mesyuarat", ABS + " Satu.")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_valid_rows_and_category_names(self):
        res = RI.parse_and_validate(self.conn, csv_bytes([
            ("Sistem Ujian Satu", "sistem maklumat", "2022", ABS + " A"),
            ("Sistem Ujian Dua", "IoT", "", ABS + " B"),
            ("Sistem Ujian Tiga", "4", "2021", ABS + " C"),
        ]))
        self.assertEqual(res["errors"], [])
        self.assertEqual([r["status"] for r in res["rows"]], [RI.STATUS_OK] * 3)
        self.assertEqual([r["id_kategori"] for r in res["rows"]], [1, 2, 4])
        self.assertIsNone(res["rows"][1]["tahun"])

    def test_errors_duplicates_and_warnings(self):
        res = RI.parse_and_validate(self.conn, csv_bytes([
            ("", "IoT", "2022", ABS),                                   # no title
            ("Sistem Kategori Salah", "Robotik", "2022", ABS + " x"),   # bad category
            ("Sistem Tahun Salah", "IoT", "dua ribu", ABS + " y"),      # bad year
            ("Sistem Abstrak Pendek", "IoT", "2022", "pendek"),        # short abstract
            ("SISTEM TEMPAHAN BILIK MESYUARAT", "IoT", "2022", ABS + " z"),  # exists in DB
            ("Sistem Baharu Sama", "IoT", "2022", ABS + " p"),
            ("Sistem Baharu Sama", "IoT", "2022", ABS + " q"),          # repeated in file
            ("Sistem Tempahan Bilik Mesyuaratt", "IoT", "2022", ABS + " r"),  # near title
        ]))
        statuses = [r["status"] for r in res["rows"]]
        self.assertEqual(statuses, [RI.STATUS_ERROR] * 4 + [RI.STATUS_DUP, RI.STATUS_OK, RI.STATUS_DUP, RI.STATUS_WARN])
        self.assertEqual(res["counts"][RI.STATUS_OK], 1)

    def test_missing_columns(self):
        res = RI.parse_and_validate(self.conn, csv_bytes([("x", "y")], header="TAJUK,TAHUN"))
        self.assertTrue(res["errors"])
        self.assertIn("KATEGORI", res["errors"][0])

    def test_semicolon_and_excel_ansi_file(self):
        data = csv_bytes([("Sistem Ujian Pelajar Universiti", "Multimedia", "2023", ABS + " é")],
                         header="tajuk;kategori;tahun;abstrak bm", sep=";", encoding="cp1252")
        res = RI.parse_and_validate(self.conn, data)
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["rows"][0]["status"], RI.STATUS_OK)

    def test_export_file_can_be_read_back(self):
        data = records.records_to_csv_bytes(self.conn)
        res = RI.parse_and_validate(self.conn, data)
        self.assertEqual([r["status"] for r in res["rows"]], [RI.STATUS_DUP])

    def test_import_saves_only_allowed_rows(self):
        res = RI.parse_and_validate(self.conn, csv_bytes([
            ("Sistem Ujian Satu", "IoT", "2022", ABS + " A"),
            ("Sistem Tempahan Bilik Mesyuaratt", "IoT", "2022", ABS + " r"),
            ("", "IoT", "2022", ABS),
        ], header="TAJUK,KATEGORI,TAHUN,ABSTRAK_BM"))
        out = RI.import_rows(self.conn, self.aid, res["rows"], include_warnings=False)
        self.assertEqual(len(out["saved"]), 1)
        self.assertEqual(records.count_records(self.conn), 2)
        out = RI.import_rows(self.conn, self.aid, res["rows"], include_warnings=True)
        self.assertEqual(records.count_records(self.conn), 3)   # warning row added; the first is now a duplicate
        self.assertEqual(len(out["failed"]), 1)
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM TAJUK").fetchone()[0], 3)

    def test_english_abstract_column_is_kept(self):
        res = RI.parse_and_validate(self.conn, csv_bytes(
            [("Sistem Dwibahasa Ujian", "IoT", "2022", ABS + " d", "English abstract for this test only.")],
            header="TAJUK,KATEGORI,TAHUN,ABSTRAK_BM,ABSTRAK_BI"))
        RI.import_rows(self.conn, self.aid, res["rows"], False)
        rec = records.search_records(self.conn, "Dwibahasa")[0]
        self.assertEqual(rec["abstrak_bi"], "English abstract for this test only.")


if __name__ == "__main__":
    unittest.main()
