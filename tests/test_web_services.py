"""Tests for the web system logic (web_ui/services.py).  No Streamlit needed.

Every test uses a temporary database, so your real data/psm.db is never touched.
Run:  python -m unittest tests.test_web_services -v
"""
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from psm_database import accounts, connect, init_database, records
from web_ui import services

PW = "KataLaluan#2026"


class WebServicesTest(unittest.TestCase):
    def setUp(self):
        # Most tests use made-up e-mails, so the UPNM e-mail rule is switched
        # off here; test_email_domain_rule checks the rule itself.
        patcher = mock.patch.dict(services.EMAIL_DOMAINS, {services.ROLE_STUDENT: (), services.ROLE_LECTURER: ()})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "web.db"
        init_database(self.db)
        self.conn = connect(self.db)
        self.admin = accounts.create_admin_account(self.conn, "Pentadbir Ujian", "admin@ujian.my",
                                                   "STF001", "admin-pass-ujian-01")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def register(self, **kw):
        data = dict(nama="Ali bin Abu", no_matrik="3221001", emel="ali@ujian.my",
                    kata_laluan=PW, sahkan=PW)
        data.update(kw)
        return services.register_student(self.conn, **data)

    # ---------------------------------------------------- database status
    def test_database_status_ok(self):
        status = services.database_status(self.db)
        self.assertTrue(status["ok"], status)

    def test_database_status_missing_file_is_not_created(self):
        missing = Path(self.tmp.name) / "tiada.db"
        status = services.database_status(missing)
        self.assertFalse(status["exists"])
        self.assertFalse(missing.exists())

    def test_database_status_old_design(self):
        old = Path(self.tmp.name) / "lama.db"
        c = sqlite3.connect(old)
        c.execute("CREATE TABLE AKAUN_PENGGUNA (ID_AKAUN INTEGER PRIMARY KEY)")
        c.close()
        status = services.database_status(old)
        self.assertFalse(status["ok"])
        self.assertIn("REKOD_PSM", status["missing_tables"])

    # ------------------------------------------------------- registration
    def test_register_creates_student_only(self):
        result = self.register()
        row = self.conn.execute("SELECT PERANAN, HASH_KATA_LALUAN FROM AKAUN_PENGGUNA WHERE ID_AKAUN=?",
                                (result["id_akaun"],)).fetchone()
        self.assertEqual(row[0], "Pelajar")
        self.assertNotIn(PW, row[1])
        self.assertTrue(row[1].startswith("pbkdf2_sha256$"))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM PELAJAR").fetchone()[0], 1)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM PENTADBIR").fetchone()[0], 1)

    def test_register_duplicate_email_case_insensitive(self):
        self.register()
        with self.assertRaisesRegex(ValueError, "Emel ini sudah didaftarkan"):
            self.register(emel="ALI@ujian.my", no_matrik="3221002")

    def test_register_duplicate_matric(self):
        self.register()
        with self.assertRaisesRegex(ValueError, "No. matrik ini sudah didaftarkan"):
            self.register(emel="lain@ujian.my", no_matrik="3221001")

    def test_register_password_mismatch(self):
        with self.assertRaisesRegex(ValueError, "tidak sepadan"):
            self.register(sahkan=PW + "x")

    def test_register_weak_password(self):
        with self.assertRaisesRegex(ValueError, "sekurang-kurangnya"):
            self.register(kata_laluan="pendek", sahkan="pendek")

    def test_register_empty_fields_lists_every_error(self):
        errors = services.validate_registration("", "", "", "", "")
        self.assertEqual(len(errors), 4)

    def test_register_name_and_matric_rules(self):
        self.assertEqual(services.validate_registration(
            "Raj A/L Kumar", "B-2023/01", "raj@ujian.my", PW, PW), [])
        self.assertEqual(services.validate_registration(
            "Siti Nur'Aisyah @ Siti", "3221005", "siti@ujian.my", PW, PW), [])
        self.assertTrue(services.validate_registration("Ali123", "3221", "a@b.my", PW, PW))
        self.assertTrue(services.validate_registration("Ali", "32 21", "a@b.my", PW, PW))
        self.assertTrue(services.validate_registration("Ali", "3221", "bukan-emel", PW, PW))

    def test_failed_registration_writes_nothing(self):
        before = self.conn.execute("SELECT COUNT(*) FROM AKAUN_PENGGUNA").fetchone()[0]
        with self.assertRaises(ValueError):
            self.register(sahkan="lain-lain-lain")
        after = self.conn.execute("SELECT COUNT(*) FROM AKAUN_PENGGUNA").fetchone()[0]
        self.assertEqual(before, after)

    # -------------------------------------------------------------- login
    def test_login_student_role_from_database(self):
        self.register()
        user = services.authenticate(self.conn, "  ALI@ujian.my ", PW)
        self.assertEqual(user["peranan"], "Pelajar")
        self.assertIsNotNone(user["id_pelajar"])
        self.assertNotIn("hash", " ".join(user.keys()).lower())

    def test_login_with_matric_number(self):
        self.register(no_matrik="2240226")
        user = services.authenticate(self.conn, " 2240226 ", PW)
        self.assertEqual(user["peranan"], "Pelajar")
        self.assertIsNone(services.authenticate(self.conn, "2240226", "salah-kata-laluan"))
        self.assertIsNone(services.authenticate(self.conn, "9999999", PW))

    def test_find_account_and_set_password(self):
        result = self.register(no_matrik="2240226")
        self.assertEqual(services.find_account(self.conn, "2240226")["id_akaun"], result["id_akaun"])
        self.assertEqual(services.find_account(self.conn, "ALI@ujian.my")["id_akaun"], result["id_akaun"])
        self.assertIsNone(services.find_account(self.conn, "tiada@ujian.my"))
        with self.assertRaisesRegex(ValueError, "tidak sepadan"):
            services.set_password(self.conn, result["id_akaun"], "KataBaharu#2026", "lain")
        with self.assertRaisesRegex(ValueError, "sekurang-kurangnya"):
            services.set_password(self.conn, result["id_akaun"], "pendek", "pendek")
        services.set_password(self.conn, result["id_akaun"], "KataBaharu#2026", "KataBaharu#2026")
        self.assertIsNone(services.authenticate(self.conn, "2240226", PW))
        self.assertEqual(services.authenticate(self.conn, "2240226", "KataBaharu#2026")["peranan"], "Pelajar")

    def test_student_self_service_reset(self):
        self.register(nama="Nur Farah Binti Ali", no_matrik="2240226", emel="farah@ujian.my")
        new = "KataBaharu#2026"
        for matrik, emel, nama in (("2240226", "lain@ujian.my", "Nur Farah Binti Ali"),
                                   ("2240226", "farah@ujian.my", "Orang Lain"),
                                   ("9999999", "farah@ujian.my", "Nur Farah Binti Ali")):
            with self.assertRaises(ValueError) as cm:
                services.reset_student_password(self.conn, matrik, emel, nama, new, new)
            self.assertEqual(str(cm.exception), services.RESET_MISMATCH)  # same message every time
        with self.assertRaisesRegex(ValueError, "tidak sepadan"):
            services.reset_student_password(self.conn, "2240226", "farah@ujian.my", "Nur Farah Binti Ali", new, "x")
        services.reset_student_password(self.conn, " 2240226", "FARAH@ujian.my", "nur  farah binti ali", new, new)
        self.assertIsNotNone(services.authenticate(self.conn, "2240226", new))
        self.assertIsNone(services.authenticate(self.conn, "2240226", PW))

    def test_admin_cannot_be_reset_from_public_page(self):
        with self.assertRaises(ValueError):
            services.reset_student_password(self.conn, "STF001", "admin@ujian.my", "Pentadbir Ujian",
                                            "KataBaharu#2026", "KataBaharu#2026")
        self.assertIsNotNone(services.authenticate(self.conn, "admin@ujian.my", "admin-pass-ujian-01"))

    def test_lecturer_register_and_login_with_staff_number_or_email(self):
        r = services.register_account(self.conn, services.ROLE_LECTURER, "Dr Siti Aminah", "p0123",
                                      "siti@ujian.my", PW, PW)
        self.assertIn("id_pensyarah", r)
        for ident in ("P0123", " p0123 ", "SITI@ujian.my"):
            user = services.authenticate(self.conn, ident, PW)
            self.assertEqual(user["peranan"], "Pensyarah")
            self.assertEqual(user["no_staf"], "P0123")
        self.assertIsNone(services.authenticate(self.conn, "P0123", "salah-kata-laluan"))
        with self.assertRaisesRegex(ValueError, "No. staf ini sudah didaftarkan"):
            services.register_account(self.conn, services.ROLE_LECTURER, "Dr Lain", "P0123", "lain@ujian.my", PW, PW)
        with self.assertRaisesRegex(ValueError, "Nombor staf wajib diisi"):
            services.register_account(self.conn, services.ROLE_LECTURER, "Dr Lain", "", "lain@ujian.my", PW, PW)

    def test_public_registration_can_never_create_admin(self):
        with self.assertRaisesRegex(ValueError, "Jenis akaun tidak sah"):
            services.register_account(self.conn, services.ROLE_ADMIN, "Penceroboh", "X999", "x@ujian.my", PW, PW)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM PENTADBIR").fetchone()[0], 1)

    def test_same_number_for_student_and_lecturer_logs_in_the_right_account(self):
        self.register(no_matrik="A100")
        services.register_account(self.conn, services.ROLE_LECTURER, "Dr Sama", "A100", "sama@ujian.my",
                                  "KataPensyarah#2026", "KataPensyarah#2026")
        self.assertEqual(services.authenticate(self.conn, "A100", PW)["peranan"], "Pelajar")
        self.assertEqual(services.authenticate(self.conn, "A100", "KataPensyarah#2026")["peranan"], "Pensyarah")

    def test_lecturer_can_reset_own_password(self):
        services.register_account(self.conn, services.ROLE_LECTURER, "Dr Siti Aminah", "P0123",
                                  "siti@ujian.my", PW, PW)
        services.reset_own_password(self.conn, "p0123", "siti@ujian.my", "dr siti aminah",
                                    "KataBaharu#2026", "KataBaharu#2026")
        self.assertEqual(services.authenticate(self.conn, "P0123", "KataBaharu#2026")["peranan"], "Pensyarah")

    def test_email_domain_decides_the_account_type(self):
        rules = {services.ROLE_STUDENT: ("alfateh.upnm.edu.my",), services.ROLE_LECTURER: ("upnm.edu.my",)}
        with mock.patch.dict(services.EMAIL_DOMAINS, rules):
            self.assertEqual(services.role_for_email("ali@alfateh.upnm.edu.my"), "Pelajar")
            self.assertEqual(services.role_for_email("Dr.Siti@UPNM.EDU.MY"), "Pensyarah")
            for other in ("ali@gmail.com", "x@student.upnm.edu.my", "x@upnm.edu.my.evil.com", "x@fakeupnm.edu.my"):
                self.assertIsNone(services.role_for_email(other))
            _, role = services.register_by_email(self.conn, "Ali bin Abu", "2240226", "ali@alfateh.upnm.edu.my", PW, PW)
            self.assertEqual(role, "Pelajar")
            _, role = services.register_by_email(self.conn, "Dr Siti", "P0123", "siti@upnm.edu.my", PW, PW)
            self.assertEqual(role, "Pensyarah")
            self.assertEqual(services.authenticate(self.conn, "P0123", PW)["peranan"], "Pensyarah")
            with self.assertRaisesRegex(ValueError, "Sila gunakan emel UPNM"):
                services.register_by_email(self.conn, "Orang Luar", "X100", "x@gmail.com", PW, PW)
            self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM AKAUN_PENGGUNA").fetchone()[0], 3)

    def test_login_admin_role_from_database(self):
        user = services.authenticate(self.conn, "admin@ujian.my", "admin-pass-ujian-01")
        self.assertEqual(user["peranan"], "Pentadbir")
        self.assertEqual(user["id_pentadbir"], self.admin["id_pentadbir"])

    def test_login_wrong_password_unknown_email_empty(self):
        self.register()
        self.assertIsNone(services.authenticate(self.conn, "ali@ujian.my", "salah-kata-laluan"))
        self.assertIsNone(services.authenticate(self.conn, "tiada@ujian.my", PW))
        self.assertIsNone(services.authenticate(self.conn, "", PW))
        self.assertIsNone(services.authenticate(self.conn, "ali@ujian.my", ""))

    def test_load_account_and_deleted_account(self):
        result = self.register()
        user = services.load_account(self.conn, result["id_akaun"])
        self.assertEqual(user["no_matrik"], "3221001")
        with self.conn:
            self.conn.execute("DELETE FROM AKAUN_PENGGUNA WHERE ID_AKAUN=?", (result["id_akaun"],))
        self.assertIsNone(services.load_account(self.conn, result["id_akaun"]))

    def test_account_without_profile_cannot_log_in(self):
        from psm_database.security import hash_password
        with self.conn:
            self.conn.execute("INSERT INTO AKAUN_PENGGUNA (NAMA_PENGGUNA, EMEL, HASH_KATA_LALUAN, PERANAN)"
                              " VALUES ('Tanpa Profil', 'tp@ujian.my', ?, 'Pentadbir')",
                              (hash_password(PW),))
        self.assertIsNone(services.authenticate(self.conn, "tp@ujian.my", PW))

    # --------------------------------------------------------- statistics
    def test_stats_follow_the_database(self):
        stats = services.archive_stats(self.conn)
        self.assertEqual((stats["jumlah_rekod"], stats["jumlah_kategori"], stats["abstrak_bm"]), (0, 4, 0))
        aid = self.admin["id_pentadbir"]
        records.add_record(self.conn, aid, 1, "Sistem Ujian Satu", abstrak_bm="Abstrak ujian satu " * 3,
                           tahun=2021)
        records.add_record(self.conn, aid, 2, "Sistem Ujian Dua", abstrak_bi="Test abstract two " * 3)
        stats = services.archive_stats(self.conn)
        self.assertEqual(stats["jumlah_rekod"], 2)
        self.assertEqual(stats["abstrak_bm"], 1)
        self.assertEqual(stats["tanpa_abstrak_bm"], 1)
        self.assertEqual({c["nama"]: c["jumlah"] for c in stats["kategori"]}["IoT"], 1)
        self.assertEqual(services.recent_titles(self.conn, 1)[0]["tajuk"], "Sistem Ujian Dua")

    def test_no_new_tables_created(self):
        self.register()
        services.authenticate(self.conn, "ali@ujian.my", PW)
        services.archive_stats(self.conn)
        tables = {r[0] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        self.assertEqual(tables, set(services.REQUIRED_TABLES))


if __name__ == "__main__":
    unittest.main()
