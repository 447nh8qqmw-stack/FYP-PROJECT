"""Database tests. They always use a temporary database, never data/psm.db.
Run:  python -m unittest discover -s tests -v
All titles/abstracts below are obviously fake TEST strings, not research data.
"""
import csv
import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psm_database import accounts, backup, connect, init_database, integrity, records, security

LONG_BM = "Ini ialah abstrak ujian bahasa Melayu nombor satu untuk pengujian sistem sahaja."
LONG_BI = "This is test English abstract number one used only for software testing."


class DbTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "test.db"
        init_database(self.path)
        self.conn = connect(self.path)
        self.admin = accounts.create_admin_account(
            self.conn, "Admin Ujian", "admin@test.my", "STF001", "kata-laluan-ujian-1")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def add(self, title="Tajuk Ujian 001", bm=LONG_BM, bi=LONG_BI, kat=1, tahun=2024):
        return records.add_record(self.conn, self.admin["id_pentadbir"], kat, title, bm, bi, tahun)


class TestCreation(DbTestCase):
    def test_exactly_seven_tables_match_erd(self):
        self.assertEqual(integrity.list_user_tables(self.conn),
                         sorted(["AKAUN_PENGGUNA", "PELAJAR", "PENTADBIR", "PENSYARAH", "KATEGORI",
                                 "TAJUK", "REKOD_PSM"]))
        self.assertEqual(integrity.verify_schema(self.conn), [])

    def test_four_official_categories(self):
        cats = records.list_categories(self.conn)
        self.assertEqual([c["nama"] for c in cats], ["Sistem Maklumat", "IoT", "Multimedia", "Penyelidikan"])
        self.assertEqual([c["id_kategori"] for c in cats], [1, 2, 3, 4])

    def test_init_is_idempotent_and_keeps_data(self):
        rid = self.add()
        init_database(self.path)
        init_database(self.path)
        self.assertEqual(records.count_records(self.conn), 1)
        self.assertEqual(len(records.list_categories(self.conn)), 4)
        self.assertIsNotNone(records.get_record(self.conn, rid))

    def test_foreign_keys_enabled_on_connection(self):
        self.assertEqual(self.conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_no_student_submission_or_result_tables(self):
        forbidden = {"CADANGAN_PSM", "SEMAKAN_PERSAMAAN", "HASIL_PADANAN", "SIMILARITY_RESULTS", "ANALYSIS_HISTORY"}
        self.assertFalse(forbidden & set(integrity.list_user_tables(self.conn)))

    def test_old_five_table_db_is_rejected(self):
        old = self.dir / "old.db"
        c = sqlite3.connect(old)
        c.execute("CREATE TABLE REKOD_PSM (ID INTEGER PRIMARY KEY, TAJUK TEXT)")
        c.commit()
        c.row_factory = sqlite3.Row
        self.assertTrue(integrity.verify_schema(c))
        c.close()


class TestAccounts(DbTestCase):
    def test_password_is_hashed_not_plaintext(self):
        stored = self.conn.execute("SELECT HASH_KATA_LALUAN FROM AKAUN_PENGGUNA").fetchone()[0]
        self.assertTrue(stored.startswith("pbkdf2_sha256$"))
        self.assertNotIn("kata-laluan-ujian-1", stored)

    def test_login_success_and_failure(self):
        ok = accounts.verify_login(self.conn, "ADMIN@test.my", "kata-laluan-ujian-1")
        self.assertEqual(ok["peranan"], "Pentadbir")
        self.assertEqual(ok["id_pentadbir"], self.admin["id_pentadbir"])
        self.assertIsNone(accounts.verify_login(self.conn, "admin@test.my", "salah-salah-salah"))
        self.assertIsNone(accounts.verify_login(self.conn, "tiada@test.my", "kata-laluan-ujian-1"))

    def test_weak_password_rejected(self):
        with self.assertRaises(ValueError):
            accounts.create_student_account(self.conn, "A", "a@test.my", "M1", "short")

    def test_student_registration_always_creates_pelajar(self):
        s = accounts.create_student_account(self.conn, "Pelajar Satu", "p1@test.my", "m001", "kata-laluan-pelajar")
        row = self.conn.execute("SELECT PERANAN FROM AKAUN_PENGGUNA WHERE ID_AKAUN=?", (s["id_akaun"],)).fetchone()
        self.assertEqual(row[0], "Pelajar")
        self.assertEqual(len(accounts.list_admins(self.conn)), 1)  # still only the one admin

    def test_duplicate_email_matric_staff_rejected(self):
        accounts.create_student_account(self.conn, "P1", "p1@test.my", "M001", "kata-laluan-pelajar")
        with self.assertRaises(ValueError):
            accounts.create_student_account(self.conn, "P2", "P1@TEST.MY", "M002", "kata-laluan-pelajar")
        with self.assertRaises(ValueError):
            accounts.create_student_account(self.conn, "P3", "p3@test.my", "M001", "kata-laluan-pelajar")
        with self.assertRaises(ValueError):
            accounts.create_admin_account(self.conn, "A2", "a2@test.my", "STF001", "kata-laluan-ujian-2")

    def test_failed_profile_insert_rolls_back_account(self):
        before = self.conn.execute("SELECT COUNT(*) FROM AKAUN_PENGGUNA").fetchone()[0]
        with self.assertRaises(ValueError):
            accounts.create_admin_account(self.conn, "A2", "a2@test.my", "STF001", "kata-laluan-ujian-2")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM AKAUN_PENGGUNA").fetchone()[0], before)

    def test_xor_second_profile_blocked(self):
        s = accounts.create_student_account(self.conn, "P1", "p1@test.my", "M001", "kata-laluan-pelajar")
        with self.assertRaises(sqlite3.IntegrityError):  # pelajar account cannot get a Pentadbir profile
            self.conn.execute("INSERT INTO PENTADBIR (ID_AKAUN, NO_STAF) VALUES (?, 'X1')", (s["id_akaun"],))
        with self.assertRaises(sqlite3.IntegrityError):  # admin account cannot get a Pelajar profile
            self.conn.execute("INSERT INTO PELAJAR (ID_AKAUN, NO_MATRIK) VALUES (?, 'X2')", (self.admin["id_akaun"],))
        with self.assertRaises(sqlite3.IntegrityError):  # same account, second Pelajar row (UNIQUE)
            self.conn.execute("INSERT INTO PELAJAR (ID_AKAUN, NO_MATRIK) VALUES (?, 'X3')", (s["id_akaun"],))

    def test_role_cannot_be_escalated(self):
        s = accounts.create_student_account(self.conn, "P1", "p1@test.my", "M001", "kata-laluan-pelajar")
        with self.assertRaises(sqlite3.DatabaseError):
            self.conn.execute("UPDATE AKAUN_PENGGUNA SET PERANAN='Pentadbir' WHERE ID_AKAUN=?", (s["id_akaun"],))

    def test_invalid_role_value_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO AKAUN_PENGGUNA (NAMA_PENGGUNA,EMEL,HASH_KATA_LALUAN,PERANAN) "
                              "VALUES ('x','x@x.my','h','Penyelia')")

    def test_lecturer_account_and_xor(self):
        lec = accounts.create_lecturer_account(self.conn, "Dr L", "l@test.my", "p100", "kata-laluan-pensyarah")
        self.assertEqual(accounts.verify_login(self.conn, "l@test.my", "kata-laluan-pensyarah")["peranan"],
                         "Pensyarah")
        with self.assertRaises(sqlite3.DatabaseError):   # a lecturer cannot also be a student
            self.conn.execute("INSERT INTO PELAJAR (ID_AKAUN, NO_MATRIK) VALUES (?, 'M999')", (lec["id_akaun"],))
        with self.assertRaises(sqlite3.DatabaseError):   # ... or an administrator
            self.conn.execute("INSERT INTO PENTADBIR (ID_AKAUN, NO_STAF) VALUES (?, 'S999')", (lec["id_akaun"],))
        with self.assertRaises(sqlite3.DatabaseError):   # and the role can never be changed
            self.conn.execute("UPDATE AKAUN_PENGGUNA SET PERANAN='Pentadbir' WHERE ID_AKAUN=?", (lec["id_akaun"],))
        with self.assertRaisesRegex(ValueError, "No. staf ini sudah didaftarkan"):
            accounts.create_lecturer_account(self.conn, "Dr M", "m@test.my", "P100", "kata-laluan-pensyarah")
        self.assertEqual(integrity.check_integrity(self.conn), [])

    def test_deleting_account_removes_profile_but_admin_with_records_is_protected(self):
        s = accounts.create_student_account(self.conn, "P1", "p1@test.my", "M001", "kata-laluan-pelajar")
        with self.conn:
            self.conn.execute("DELETE FROM AKAUN_PENGGUNA WHERE ID_AKAUN=?", (s["id_akaun"],))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM PELAJAR").fetchone()[0], 0)
        self.add()
        with self.assertRaises(sqlite3.IntegrityError):
            with self.conn:
                self.conn.execute("DELETE FROM AKAUN_PENGGUNA WHERE ID_AKAUN=?", (self.admin["id_akaun"],))
        self.assertEqual(records.count_records(self.conn), 1)

    def test_password_helpers(self):
        h = security.hash_password("abcdef-123456")
        self.assertTrue(security.verify_password("abcdef-123456", h))
        self.assertFalse(security.verify_password("abcdef-123457", h))
        self.assertNotEqual(h, security.hash_password("abcdef-123456"))  # random salt
        self.assertFalse(security.verify_password("x", "garbage"))


class TestRecords(DbTestCase):
    def test_insert_and_retrieve_links_tajuk_and_rekod(self):
        rid = self.add()
        rec = records.get_record(self.conn, rid)
        self.assertEqual(rec["tajuk"], "Tajuk Ujian 001")
        self.assertEqual(rec["kategori"], "Sistem Maklumat")
        self.assertEqual(rec["tahun"], 2024)
        self.assertEqual(rec["abstrak_bm"], LONG_BM)
        self.assertEqual(rec["abstrak_bi"], LONG_BI)
        self.assertEqual(rec["id_pentadbir"], self.admin["id_pentadbir"])
        row = self.conn.execute("SELECT t.ID_TAJUK FROM TAJUK t JOIN REKOD_PSM r ON r.ID_TAJUK=t.ID_TAJUK "
                                "WHERE r.ID_REKOD_PSM=?", (rid,)).fetchone()
        self.assertEqual(row[0], rec["id_tajuk"])
        self.assertEqual(integrity.check_integrity(self.conn), [])

    def test_id_tajuk_is_not_the_primary_key(self):
        pk = [r["name"] for r in self.conn.execute("PRAGMA table_info(REKOD_PSM)") if r["pk"]]
        self.assertEqual(pk, ["ID_REKOD_PSM"])

    def test_year_optional_and_validated(self):
        rid = self.add(title="Tanpa Tahun", bm="Abstrak ujian tanpa tahun untuk rekod kedua ini.", bi=None, tahun=None)
        self.assertIsNone(records.get_record(self.conn, rid)["tahun"])
        with self.assertRaises(ValueError):
            self.add(title="Tahun Salah", bm="x" * 30, tahun=1800)
        with self.assertRaises(ValueError):
            self.add(title="Tahun Huruf", bm="y" * 30, tahun="abcd")

    def test_blank_title_rejected(self):
        with self.assertRaises(ValueError):
            self.add(title="   ")

    def test_invalid_foreign_keys_rejected_and_rolled_back(self):
        titles_before = self.conn.execute("SELECT COUNT(*) FROM TAJUK").fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            records.add_record(self.conn, 9999, 1, "Admin Tiada", LONG_BM, LONG_BI, 2024)
        with self.assertRaises(sqlite3.IntegrityError):
            records.add_record(self.conn, self.admin["id_pentadbir"], 99, "Kategori Tiada", LONG_BM, LONG_BI, 2024)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM TAJUK").fetchone()[0], titles_before)
        self.assertEqual(integrity.check_integrity(self.conn), [])

    def test_one_title_one_record(self):
        rid = self.add()
        id_tajuk = records.get_record(self.conn, rid)["id_tajuk"]
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO REKOD_PSM (ID_PENTADBIR,ID_KATEGORI,ID_TAJUK) VALUES (?,?,?)",
                              (self.admin["id_pentadbir"], 1, id_tajuk))

    def test_restrict_prevents_deleting_referenced_rows(self):
        rid = self.add()
        rec = records.get_record(self.conn, rid)
        for sql, arg in (("DELETE FROM TAJUK WHERE ID_TAJUK=?", rec["id_tajuk"]),
                         ("DELETE FROM KATEGORI WHERE ID_KATEGORI=?", rec["id_kategori"]),
                         ("DELETE FROM PENTADBIR WHERE ID_PENTADBIR=?", rec["id_pentadbir"])):
            with self.assertRaises(sqlite3.IntegrityError):
                self.conn.execute(sql, (arg,))
        self.assertEqual(records.count_records(self.conn), 1)

    def test_delete_record_removes_title_too(self):
        rid = self.add()
        records.delete_record(self.conn, rid)
        self.assertEqual(records.count_records(self.conn), 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM TAJUK").fetchone()[0], 0)
        with self.assertRaises(LookupError):
            records.delete_record(self.conn, rid)

    def test_edit_updates_both_tables(self):
        rid = self.add()
        records.update_record(self.conn, rid, 3, "Tajuk Ujian Diedit", "Abstrak BM diedit dengan teks baharu sepenuhnya.",
                              None, 2021)
        rec = records.get_record(self.conn, rid)
        self.assertEqual((rec["tajuk"], rec["id_kategori"], rec["tahun"]), ("Tajuk Ujian Diedit", 3, 2021))
        self.assertIsNone(rec["abstrak_bi"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM TAJUK").fetchone()[0], 1)
        self.assertEqual(integrity.check_integrity(self.conn), [])
        with self.assertRaises(LookupError):
            records.update_record(self.conn, 9999, 1, "x", None, None, None)
        with self.assertRaises(sqlite3.IntegrityError):
            records.update_record(self.conn, rid, 77, "Kategori Salah", LONG_BM, None, 2021)
        self.assertEqual(records.get_record(self.conn, rid)["tajuk"], "Tajuk Ujian Diedit")  # rolled back

    def test_edit_can_keep_own_title_but_not_take_anothers(self):
        a = self.add("Tajuk A Ujian")
        b = self.add("Tajuk B Ujian", bm="Abstrak berbeza untuk rekod B ujian sahaja sahaja.", bi="Different English text for B.")
        records.update_record(self.conn, a, 1, "Tajuk A Ujian", LONG_BM, LONG_BI, 2020)  # own title: fine
        with self.assertRaises(records.DuplicateRecordError):
            records.update_record(self.conn, b, 1, "tajuk a ujian!", "Abstrak berbeza untuk rekod B ujian sahaja sahaja.", None, 2020)

    def test_duplicate_detection(self):
        self.add()
        with self.assertRaises(records.DuplicateRecordError):
            self.add(title="  TAJUK   ujian 001!! ", bm="lain " * 10, bi=None)          # same title
        with self.assertRaises(records.DuplicateRecordError):
            self.add(title="Tajuk Lain Sekali", bm=LONG_BM.upper(), bi=None)           # same BM abstract
        with self.assertRaises(records.DuplicateRecordError):
            self.add(title="Tajuk Lain Dua", bm="lain " * 10, bi=LONG_BI + " ")         # same BI abstract
        dups = records.find_duplicates(self.conn, "Tajuk Ujian 002", None, None)
        self.assertEqual(len(dups["near_title"]), 1)  # near match is only a warning
        self.assertFalse(records.has_blocking_duplicates(dups))
        self.assertEqual(records.count_records(self.conn), 1)

    def test_search_and_filters(self):
        self.add("Sistem Tempahan Bilik", "Abstrak tentang tempahan bilik mesyuarat kampus.", "Booking system for rooms.", 1, 2023)
        self.add("Pemantauan Suhu IoT", "Abstrak tentang penderia suhu dan kelembapan udara.", "Temperature sensor monitoring.", 2, 2022)
        self.add("Permainan Edukasi", "Abstrak tentang permainan pendidikan kanak-kanak.", "Educational game for children.", 3, None)
        self.assertEqual(len(records.search_records(self.conn)), 3)
        self.assertEqual([r["tajuk"] for r in records.search_records(self.conn, "suhu")], ["Pemantauan Suhu IoT"])
        self.assertEqual(len(records.search_records(self.conn, "ROOMS booking")), 1)      # BI abstract, any case
        self.assertEqual(len(records.search_records(self.conn, "abstrak tentang")), 3)
        self.assertEqual(len(records.search_records(self.conn, "", id_kategori=2)), 1)
        self.assertEqual(len(records.search_records(self.conn, "", tahun=2023)), 1)
        self.assertEqual(len(records.search_records(self.conn, "100%")), 0)               # % is not a wildcard
        self.assertEqual(records.list_years(self.conn), [2022, 2023])
        counts = {c["nama"]: c["jumlah"] for c in records.counts_by_category(self.conn)}
        self.assertEqual(counts, {"Sistem Maklumat": 1, "IoT": 1, "Multimedia": 1, "Penyelidikan": 0})

    def test_unicode_and_multiline_text_roundtrip(self):
        text = "Kajian ini menggunakan “petikan”, aksara é ñ 中文 dan\n\nperenggan baharu."
        rid = self.add("Ujian Unikod ñ", bm=text, bi=None)
        self.assertEqual(records.get_record(self.conn, rid)["abstrak_bm"], text)

    def test_ids_are_never_reused(self):
        a = self.add("Satu Ujian")
        records.delete_record(self.conn, a)
        b = self.add("Dua Ujian", bm="Abstrak lain sekali untuk ujian kedua sahaja ya.", bi=None)
        self.assertGreater(b, a)


class TestCsvAndBackup(DbTestCase):
    def test_csv_export_roundtrip(self):
        tricky = 'Abstrak dengan koma, "petikan" dan\nbaris baharu é.'
        self.add("Tajuk, dengan koma", tricky, LONG_BI, 1, 2024)
        self.add("Tanpa Tahun", "Abstrak kedua yang berbeza sepenuhnya daripada yang pertama.", None, 4, None)
        out = self.dir / "out.csv"
        self.assertEqual(records.export_records_csv(self.conn, out), 2)
        raw = out.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertEqual(rows[0]["TAJUK"], "Tajuk, dengan koma")
        self.assertEqual(rows[0]["ABSTRAK_BM"], tricky)
        self.assertEqual(rows[1]["TAHUN"], "")
        self.assertEqual(rows[1]["KATEGORI"], "Penyelidikan")
        minimal = records.records_to_csv_bytes(self.conn, include_ids=False).decode("utf-8-sig")
        self.assertTrue(minimal.startswith("TAJUK,KATEGORI,TAHUN,ABSTRAK_BM,ABSTRAK_BI"))

    def test_backup_is_verified_and_matches(self):
        self.add()
        made = backup.backup_database(self.path, self.dir / "bk", label="manual")
        counts = backup.verify_backup_file(made)
        self.assertEqual(counts["REKOD_PSM"], 1)
        self.assertEqual(counts["KATEGORI"], 4)
        self.assertEqual(len(backup.list_backups(self.dir / "bk")), 1)
        made2 = backup.backup_database(self.path, self.dir / "bk", label="manual")
        self.assertNotEqual(made, made2)  # never overwrites an earlier backup

    def test_auto_backup_only_once_per_day_and_only_with_data(self):
        self.assertIsNone(backup.auto_daily_backup(self.path, self.dir / "bk"))  # empty archive
        self.add()
        self.assertIsNotNone(backup.auto_daily_backup(self.path, self.dir / "bk"))
        self.assertIsNone(backup.auto_daily_backup(self.path, self.dir / "bk"))

    def test_restore_brings_back_deleted_data_and_keeps_safety_copy(self):
        rid = self.add()
        made = backup.backup_database(self.path, self.dir / "bk")
        records.delete_record(self.conn, rid)
        self.conn.close()
        safety = backup.restore_backup(made, self.path, self.dir / "bk")
        self.conn = connect(self.path)
        self.assertEqual(records.count_records(self.conn), 1)
        self.assertEqual(backup.verify_backup_file(safety)["REKOD_PSM"], 0)

    def test_corrupt_backup_refused(self):
        bad = self.dir / "bad.db"
        bad.write_bytes(b"this is not a database" * 50)
        with self.assertRaises(Exception):
            backup.restore_backup(bad, self.path, self.dir / "bk")

    def test_readonly_connection_cannot_write(self):
        ro = connect(self.path, readonly=True)
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute("DELETE FROM KATEGORI")
        ro.close()


class TestFutureNlpUse(DbTestCase):
    def test_fetch_archive_feeds_tfidf(self):
        self.add("Sistem Tempahan Bilik", "Abstrak tempahan bilik mesyuarat kampus pelajar.", "Room booking.", 1, 2023)
        self.add("Sistem Pemantauan Suhu", "Abstrak penderia suhu kampus pelajar kini.", "Temperature.", 2, 2022)
        archive = records.fetch_archive(self.conn)
        self.assertEqual({"tajuk", "abstrak_bm", "abstrak_bi", "kategori", "tahun", "id_rekod_psm"} <= set(archive[0]), True)
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.metrics.pairwise import cosine_similarity
        except ImportError:
            self.skipTest("scikit-learn not installed")
        vec = TfidfVectorizer()
        matrix = vec.fit_transform([a["tajuk"] for a in archive])
        score = cosine_similarity(vec.transform(["Sistem Tempahan Dewan"]), matrix)[0]
        self.assertGreater(score[0], score[1])

    def test_pandas_can_read_the_file_directly(self):
        self.add()
        try:
            import pandas as pd
        except ImportError:
            self.skipTest("pandas not installed")
        ro = connect(self.path, readonly=True)
        df = pd.read_sql_query("SELECT t.TAJUK, r.ABSTRAK_BM FROM REKOD_PSM r JOIN TAJUK t USING (ID_TAJUK)", ro)
        ro.close()
        self.assertEqual(len(df), 1)


if __name__ == "__main__":
    unittest.main()
