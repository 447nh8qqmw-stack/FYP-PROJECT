"""Interface tests for app.py using Streamlit's AppTest (needs streamlit installed).

Each test uses a temporary database (PSM_DB_PATH), never your real data/psm.db.
Run:  python -m unittest tests.test_web_app -v
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Keep the test embedding cache away from the real model_cache folder.
_CACHE_TMP = tempfile.TemporaryDirectory()
os.environ["PSM_MODEL_CACHE"] = _CACHE_TMP.name

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover
    AppTest = None

from psm_database import accounts, connect, init_database

APP = str(ROOT / "app.py")
STUDENT_PW = "KataLaluan#2026"
ADMIN_PW = "admin-pass-ujian-01"


@unittest.skipUnless(AppTest, "streamlit not installed")
class WebAppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "web.db"
        init_database(self.db)
        conn = connect(self.db)
        accounts.create_admin_account(conn, "Pentadbir Ujian", "admin@ujian.my", "STF001", ADMIN_PW)
        conn.close()
        self._old = os.environ.get("PSM_DB_PATH")
        os.environ["PSM_DB_PATH"] = str(self.db)
        self.at = AppTest.from_file(APP, default_timeout=60).run()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("PSM_DB_PATH", None)
        else:
            os.environ["PSM_DB_PATH"] = self._old
        self.tmp.cleanup()

    def button(self, key):
        return [b for b in self.at.button if b.key == key][0]

    def click(self, key):
        self.button(key).click()
        self.at.run()

    def login(self, emel, password):
        self.click("nav_log_masuk")
        self.at.text_input(key="login_emel").input(emel)
        self.at.text_input(key="login_kl").input(password)
        self.click("btn_login")

    def register(self, emel="ali@alfateh.upnm.edu.my", matrik="3221001", pw=STUDENT_PW, sahkan=STUDENT_PW):
        self.click("nav_daftar")
        self.at.text_input(key="reg_nama").input("Ali bin Abu")
        self.at.text_input(key="reg_id").input(matrik)
        self.at.text_input(key="reg_emel").input(emel)
        self.at.text_input(key="reg_kl").input(pw)
        self.at.text_input(key="reg_sahkan").input(sahkan)
        self.click("btn_register")

    # ------------------------------------------------------------ tests
    def test_landing_page_loads(self):
        self.assertFalse(self.at.exception)
        self.assertEqual(self.at.session_state["page"], "utama")
        self.assertTrue(self.button("nav_log_masuk"))

    def test_register_then_login_then_logout(self):
        self.register()
        self.assertFalse(self.at.exception)
        self.assertEqual(self.at.session_state["page"], "log_masuk")
        self.assertIn("Pendaftaran berjaya", self.at.success[0].value)
        self.at.text_input(key="login_kl").input(STUDENT_PW)
        self.click("btn_login")
        self.assertEqual(self.at.session_state["page"], "pelajar_utama")
        self.click("nav_logout")
        self.assertEqual(self.at.session_state["page"], "log_masuk")
        self.assertIsNone(self.at.session_state["id_akaun"])

    def test_registration_errors_are_shown(self):
        self.register(sahkan="lain-lain-lain")
        self.assertEqual(self.at.session_state["page"], "daftar")
        self.assertIn("tidak sepadan", self.at.error[0].value)

    def test_wrong_password(self):
        self.login("admin@ujian.my", "salah-kata-laluan")
        self.assertIn("tidak sah", self.at.error[0].value)
        self.assertIsNone(self.at.session_state["id_akaun"])

    def test_admin_login_goes_to_admin_dashboard(self):
        self.login("admin@ujian.my", ADMIN_PW)
        self.assertFalse(self.at.exception)
        self.assertEqual(self.at.session_state["page"], "admin_utama")

    def test_student_cannot_open_admin_page(self):
        self.student_login()
        self.at.session_state["page"] = "arkib"
        self.at.run()
        self.assertEqual(self.at.session_state["page"], "pelajar_utama")

    def student_login(self):
        self.register()
        self.at.text_input(key="login_kl").input(STUDENT_PW)  # matric number is prefilled
        self.click("btn_login")

    def test_login_with_matric_number(self):
        self.student_login()
        self.assertEqual(self.at.session_state["page"], "pelajar_utama")

    def test_forgot_password_page(self):
        self.register()
        self.click("to_forgot")
        self.assertEqual(self.at.session_state["page"], "lupa")
        self.at.text_input(key="rs_id").input("3221001")
        self.at.text_input(key="rs_emel").input("ali@alfateh.upnm.edu.my")
        self.at.text_input(key="rs_nama").input("Ali bin Abu")
        self.at.text_input(key="rs_kl").input("KataBaharu#2026")
        self.at.text_input(key="rs_sahkan").input("KataBaharu#2026")
        self.click("btn_reset_pw")
        self.assertEqual(self.at.session_state["page"], "log_masuk")
        self.at.text_input(key="login_kl").input("KataBaharu#2026")
        self.click("btn_login")
        self.assertEqual(self.at.session_state["page"], "pelajar_utama")

    def test_lecturer_registers_with_upnm_email_and_logs_in_with_staff_number(self):
        self.register(emel="siti@upnm.edu.my", matrik="P0123")     # @upnm.edu.my -> Pensyarah
        self.assertEqual(self.at.session_state["page"], "log_masuk")
        self.at.text_input(key="login_kl").input(STUDENT_PW)       # staff number is prefilled
        self.click("btn_login")
        self.assertEqual(self.at.session_state["page"], "pensyarah_utama")
        self.assertTrue(self.at.text_input(key="ps_cari"))         # Cari Tajuk on the same page
        self.at.session_state["page"] = "arkib"                    # admin page: not allowed
        self.at.run()
        self.assertEqual(self.at.session_state["page"], "pensyarah_utama")

    def test_other_email_domains_cannot_register(self):
        self.register(emel="ali@gmail.com")
        self.assertEqual(self.at.session_state["page"], "daftar")
        self.assertIn("Sila gunakan emel UPNM", self.at.error[0].value)

    def test_empty_form_shows_errors_and_runs_nothing(self):
        self.student_login()
        self.click("start_check")
        self.assertEqual(self.at.session_state["page"], "semakan")
        self.click("btn_semak")
        self.assertIn("wajib diisi", self.at.error[0].value)
        self.assertEqual(self.at.session_state["page"], "semakan")

    def test_admin_adds_record_and_sees_it_in_archive(self):
        self.login("admin@ujian.my", ADMIN_PW)
        self.click("nav_tambah")
        self.at.text_input(key="a_tajuk").input("Sistem Ujian Antara Muka Arkib")
        self.at.selectbox(key="a_kategori").select(1)
        self.at.text_area(key="a_bm").input("Abstrak ujian antara muka sahaja, bukan data penyelidikan sebenar.")
        self.click("btn_simpan_rekod")
        self.assertIn("berjaya disimpan", self.at.success[0].value)
        self.click("nav_arkib")
        self.assertTrue([b for b in self.at.button if b.key and b.key.startswith("lihat_")])

    @unittest.skipUnless(os.environ.get("PSM_TEST_SBERT") == "1",
                         "set PSM_TEST_SBERT=1 to run with the real Sentence-BERT model")
    def test_full_analysis_with_real_model(self):
        conn = connect(self.db)
        from psm_database import records
        records.add_record(conn, 1, 1, "Aplikasi Kad Perniagaan Digital Menggunakan NFC",
                           "Aplikasi kad perniagaan digital untuk berkongsi maklumat hubungan melalui NFC.")
        conn.close()
        self.student_login()
        self.click("start_check")
        self.at.text_input(key="w_tajuk").input("Aplikasi Kad Perniagaan Digital NFC")
        self.at.selectbox(key="w_kategori").select(1)
        self.at.text_area(key="w_objektif").input("Membangunkan aplikasi berkongsi kad perniagaan secara digital.")
        self.at.text_area(key="w_skop").input("Pengguna sasaran ialah usahawan dan pelajar universiti.")
        self.at.text_area(key="w_konsep").input("Aplikasi mudah alih membaca tag NFC untuk bertukar maklumat.")
        self.click("btn_semak")
        self.assertEqual(self.at.session_state["page"], "hasil")
        self.assertEqual(len(self.at.session_state["results"]["padanan"]), 1)

    def test_missing_database_is_not_created(self):
        missing = Path(self.tmp.name) / "tiada.db"
        os.environ["PSM_DB_PATH"] = str(missing)
        at = AppTest.from_file(APP, default_timeout=60).run()
        self.assertFalse(at.exception)
        self.assertTrue(at.error)
        self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
