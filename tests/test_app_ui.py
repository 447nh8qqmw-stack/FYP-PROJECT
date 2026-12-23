"""Drives the real Streamlit app headlessly (streamlit.testing.v1.AppTest).
Uses a temporary database; data/psm.db is never touched.
Not covered here: the browser file-upload widget (test it by hand, see README)."""
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover
    AppTest = None

from psm_database import accounts, connect, init_database, records

APP = str(ROOT / "ocr_tool" / "app.py")
BM = "Abstrak ujian untuk antara muka sahaja, ini bukan data penyelidikan sebenar."
BI = "Interface test abstract only, this is not real research data at all."


@unittest.skipUnless(AppTest, "streamlit not installed")
class UiBase(unittest.TestCase):
    with_admin = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.db = self.dir / "ui.db"
        init_database(self.db)
        if self.with_admin:
            c = connect(self.db)
            self.admin = accounts.create_admin_account(c, "Admin UI", "ui@test.my", "STF9", "kata-laluan-ui-test")
            c.close()
        self._old = os.environ.get("PSM_DB_PATH")
        os.environ["PSM_DB_PATH"] = str(self.db)
        self.at = AppTest.from_file(APP, default_timeout=60).run()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("PSM_DB_PATH", None)
        else:
            os.environ["PSM_DB_PATH"] = self._old
        self.tmp.cleanup()

    def rows(self, sql="SELECT COUNT(*) FROM REKOD_PSM"):
        c = sqlite3.connect(self.db)
        try:
            return c.execute(sql).fetchall()
        finally:
            c.close()

    def fill_and_save(self, title, bm=BM, bi=BI, kat=1, year=2023):
        at = self.at
        at.text_input(key="f_tajuk").input(title)
        at.selectbox(key="f_kategori").select(kat)
        at.number_input(key="f_tahun").set_value(year) if year else None
        at.text_area(key="f_bm").input(bm)
        at.text_area(key="f_bi").input(bi)
        at.checkbox(key="f_verified").check()
        at.run()
        return at

    def button(self, key):
        return [b for b in self.at.button if b.key == key][0]


class TestNoAdmin(UiBase):
    with_admin = False

    def test_loads_and_save_disabled_without_admin(self):
        self.assertFalse(self.at.exception)
        self.fill_and_save("Tajuk Ujian UI")
        self.assertTrue(self.button("btn_save").disabled)
        self.assertEqual(self.rows()[0][0], 0)


class TestAddFlow(UiBase):
    def test_loads_cleanly_with_four_categories(self):
        self.assertFalse(self.at.exception)
        self.assertEqual(len(self.at.selectbox(key="f_kategori").options), 4)
        self.assertTrue(self.button("btn_save").disabled)  # nothing entered yet

    def test_save_requires_verification_then_saves_and_resets(self):
        at = self.fill_and_save("Tajuk Ujian UI Satu")
        self.assertFalse(self.button("btn_save").disabled)
        self.button("btn_save").click()
        at.run()
        self.assertFalse(at.exception)
        saved = self.rows("SELECT t.TAJUK, r.ID_KATEGORI, r.TAHUN, r.ABSTRAK_BM, r.ABSTRAK_BI, r.ID_PENTADBIR "
                          "FROM REKOD_PSM r JOIN TAJUK t USING (ID_TAJUK)")
        self.assertEqual(saved, [("Tajuk Ujian UI Satu", 1, 2023, BM, BI, self.admin["id_pentadbir"])])
        self.assertTrue(any("Saved record" in s.value for s in at.success))
        self.assertEqual(at.text_input(key="f_tajuk").value, "")  # form cleared for the next record
        self.assertEqual(at.text_area(key="f_bm").value, "")

    def test_unverified_or_incomplete_cannot_save(self):
        at = self.fill_and_save("Tajuk Tidak Disahkan")
        at.checkbox(key="f_verified").uncheck().run()
        self.assertTrue(self.button("btn_save").disabled)
        at.checkbox(key="f_verified").check()
        at.text_area(key="f_bi").input("").run()          # only one abstract, box not ticked
        self.assertTrue(self.button("btn_save").disabled)
        at.checkbox(key="f_one_ok").check().run()
        self.assertFalse(self.button("btn_save").disabled)

    def test_duplicate_title_blocked(self):
        c = connect(self.db)
        records.add_record(c, self.admin["id_pentadbir"], 1, "Tajuk Pendua", "Abstrak asal yang panjang untuk ujian pendua.", None, 2020)
        c.close()
        self.at.run()
        self.fill_and_save("tajuk pendua!", bm="Abstrak lain sepenuhnya untuk ujian ini sahaja.", bi="Other text entirely for this test.")
        self.assertTrue(self.button("btn_save").disabled)
        self.assertTrue(any("same title" in e.value for e in self.at.error))
        self.assertEqual(self.rows()[0][0], 1)

    def test_near_title_needs_confirmation(self):
        c = connect(self.db)
        records.add_record(c, self.admin["id_pentadbir"], 1, "Sistem Tempahan Bilik Mesyuarat", "Abstrak asal tempahan.", None, 2020)
        c.close()
        self.at.run()
        self.fill_and_save("Sistem Tempahan Bilik Mesyuarat 2", bm="Abstrak berbeza sepenuhnya di sini ya.", bi="Different English text here.")
        self.assertTrue(self.button("btn_save").disabled)
        self.at.checkbox(key="f_near_ok").check().run()
        self.assertFalse(self.button("btn_save").disabled)

    def test_ocr_text_is_copied_into_form(self):
        at = self.at
        raw = f"ABSTRAK\nSistem ini membangunkan aplikasi\nuntuk pengguna.\n\nABSTRACT\nThis system builds an app\nfor users."
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (20, 20), "white").save(buf, format="PNG")
        at.session_state["ocr_pages"] = [{"file": "x.png", "page": 1, "text": raw, "source": "ocr",
                                          "thumb": buf.getvalue()}]
        at.session_state["ocrtext_0"] = raw
        at.run()
        self.assertFalse(at.exception)
        self.button("btn_apply").click()
        at.run()
        self.assertEqual(at.text_area(key="f_bm").value, "Sistem ini membangunkan aplikasi untuk pengguna.")
        self.assertEqual(at.text_area(key="f_bi").value, "This system builds an app for users.")


class TestBrowseEditExport(UiBase):
    def setUp(self):
        super().setUp()
        c = connect(self.db)
        self.r1 = records.add_record(c, self.admin["id_pentadbir"], 1, "Sistem Tempahan Ujian", BM, BI, 2022)
        self.r2 = records.add_record(c, self.admin["id_pentadbir"], 2, "Penderia Suhu Ujian",
                                     "Abstrak suhu berbeza sepenuhnya untuk ujian dua.", "Temperature sensor test.", None)
        c.close()
        self.at.run()

    def go(self, page):
        self.at.sidebar.radio(key="nav").set_value(page).run()
        self.assertFalse(self.at.exception)

    def test_search_filters_the_list(self):
        self.go("2. Browse, search and edit")
        self.assertEqual(len(self.at.selectbox(key="e_pick").options), 2)
        self.at.text_input(key="s_query").input("suhu").run()
        self.assertEqual(len(self.at.selectbox(key="e_pick").options), 1)
        self.at.text_input(key="s_query").input("tiadakeputusan").run()
        self.assertTrue(any("No records match" in i.value for i in self.at.info))

    def test_edit_and_save_changes(self):
        self.go("2. Browse, search and edit")
        self.at.selectbox(key="e_pick").select(self.r1).run()
        k = f"e_{self.r1}_"
        self.assertEqual(self.at.text_input(key=k + "tajuk").value, "Sistem Tempahan Ujian")
        self.at.text_input(key=k + "tajuk").input("Sistem Tempahan Ujian Dibetulkan")
        self.at.selectbox(key=k + "kat").select(3)
        self.at.number_input(key=k + "tahun").set_value(2019)
        self.at.text_area(key=k + "bm").input("Abstrak BM yang telah dibetulkan sepenuhnya.")
        self.at.run()
        self.assertTrue(self.button("btn_update").disabled)          # not verified yet
        self.at.checkbox(key=k + "ok").check().run()
        self.button("btn_update").click()
        self.at.run()
        self.assertFalse(self.at.exception)
        got = self.rows(f"SELECT t.TAJUK, r.ID_KATEGORI, r.TAHUN, r.ABSTRAK_BM, r.ABSTRAK_BI FROM REKOD_PSM r "
                        f"JOIN TAJUK t USING (ID_TAJUK) WHERE r.ID_REKOD_PSM={self.r1}")
        self.assertEqual(got, [("Sistem Tempahan Ujian Dibetulkan", 3, 2019,
                                "Abstrak BM yang telah dibetulkan sepenuhnya.", BI)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM TAJUK")[0][0], 2)

    def test_edit_cannot_copy_another_records_title(self):
        self.go("2. Browse, search and edit")
        self.at.selectbox(key="e_pick").select(self.r2).run()
        k = f"e_{self.r2}_"
        self.at.text_input(key=k + "tajuk").input("Sistem Tempahan Ujian")
        self.at.checkbox(key=k + "ok").check().run()
        self.assertTrue(self.button("btn_update").disabled)

    def test_csv_export_and_backup_buttons(self):
        os.environ["PSM_DB_PATH"] = str(self.db)
        self.go("3. Export CSV and backup")
        self.button("btn_csv").click()
        self.at.run()
        self.assertFalse(self.at.exception)
        csvs = list((self.dir / "exports").glob("psm_dataset_*.csv"))
        self.assertEqual(len(csvs), 1)
        self.assertIn("Sistem Tempahan Ujian", csvs[0].read_text(encoding="utf-8-sig"))
        self.button("btn_backup").click()
        self.at.run()
        self.assertFalse(self.at.exception)
        self.assertEqual(len(list((self.dir / "backups").glob("psm_manual_*.db"))), 1)

    def test_database_check_page(self):
        self.go("4. Database check")
        self.assertTrue(any("matches the ERD" in s.value for s in self.at.success))
        self.assertFalse(self.at.error)


class TestWrongDatabase(unittest.TestCase):
    @unittest.skipUnless(AppTest, "streamlit not installed")
    def test_old_design_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "old.db"
            c = sqlite3.connect(path)
            c.execute("CREATE TABLE REKOD_PSM (ID INTEGER PRIMARY KEY, TAJUK TEXT)")
            c.commit()
            c.close()
            os.environ["PSM_DB_PATH"] = str(path)
            try:
                at = AppTest.from_file(APP, default_timeout=60).run()
            finally:
                os.environ.pop("PSM_DB_PATH", None)
            self.assertFalse(at.exception)
            self.assertTrue(any("does NOT match" in e.value for e in at.error))
            self.assertEqual(len(at.sidebar.radio), 0)  # app stopped before drawing the menu


if __name__ == "__main__":
    unittest.main()
