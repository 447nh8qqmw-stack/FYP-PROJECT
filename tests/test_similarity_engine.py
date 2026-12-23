"""Tests for psm_similarity (four pairs x TF-IDF + SBERT, ranking, cache, refresh).

Sentence-BERT is replaced here by a small word-hashing encoder so the tests run
fast and offline. These tests check the PLUMBING (scores, ranking, cache,
refresh), not the semantic quality of the real model.
Run:  python -m unittest tests.test_similarity_engine -v
"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from psm_database import accounts, connect, init_database, records
from psm_similarity import EmptyArchiveError, SimilarityConfig, SimilarityEngine, validate_proposal


class HashEncoder:
    """Test stand-in for Sentence-BERT: bag of words (one slot per word), L2-normalised.
    Only identical words are similar; it knows no meaning."""

    _vocab = {}     # shared, so every encoder gives a word the same slot

    def __init__(self, dim=8192):
        self.dim, self.texts = dim, 0

    def encode(self, texts):
        self.texts += len(texts)
        out = np.zeros((len(texts), self.dim), np.float32)
        for i, t in enumerate(texts):
            for w in re.findall(r"\w+", t.lower()):
                out[i, self._vocab.setdefault(w, len(self._vocab) % self.dim)] += 1
            n = np.linalg.norm(out[i])
            out[i] /= n if n else 1
        return out


ABS = {
    "parkir": "Sistem ini memantau kekosongan petak parkir menggunakan penderia ultrasonik dan papan mikro.",
    "kad": "Aplikasi kad perniagaan digital membolehkan pengguna berkongsi maklumat hubungan melalui NFC.",
    "game": "Permainan pendidikan realiti tambahan membantu kanak-kanak mempelajari huruf dan nombor.",
}


def proposal(tajuk, kat=1, text="Membangunkan aplikasi kad perniagaan digital untuk berkongsi maklumat."):
    return {"tajuk": tajuk, "id_kategori": kat, "objektif": text,
            "skop": "Pengguna ialah pelajar dan staf universiti di kampus.",
            "konsep": "Aplikasi mudah alih yang membaca tag NFC dan menyimpan maklumat hubungan."}


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "e.db"
        init_database(self.db)
        self.conn = connect(self.db)
        self.aid = accounts.create_admin_account(self.conn, "Admin", "a@u.my", "S1", "admin-pass-ujian-01")["id_pentadbir"]
        self.ids = {
            "parkir": records.add_record(self.conn, self.aid, 2, "Sistem Pengesanan Kekosongan Parkir", ABS["parkir"], tahun=2023),
            "kad": records.add_record(self.conn, self.aid, 1, "Aplikasi Kad Perniagaan Digital Menggunakan NFC", ABS["kad"], tahun=2022),
            "game": records.add_record(self.conn, self.aid, 3, "Permainan Pendidikan Realiti Tambahan", ABS["game"], tahun=2021),
        }
        self.cache = Path(self.tmp.name) / "cache"
        self.enc = HashEncoder()
        self.engine = SimilarityEngine(SimilarityConfig(cache_dir=self.cache), encoder=self.enc)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def top(self, result):
        return result["padanan"][0]

    # ------------------------------------------------------------- TF-IDF
    def test_identical_title_scores_one(self):
        r = self.engine.analyse(self.conn, proposal("Aplikasi Kad Perniagaan Digital Menggunakan NFC"))
        self.assertEqual(self.top(r)["id_rekod_psm"], self.ids["kad"])
        self.assertAlmostEqual(self.top(r)["pasangan_tajuk"]["tfidf"], 1.0, places=5)
        self.assertAlmostEqual(self.top(r)["pasangan_tajuk"]["sbert"], 1.0, places=5)

    def test_unrelated_title_scores_zero(self):
        r = self.engine.analyse(self.conn, proposal("Robot Penyapu Lantai Automatik"))
        self.assertTrue(all(m["pasangan_tajuk"]["tfidf"] == 0 for m in r["padanan"]))

    def test_unknown_words_lower_the_title_score(self):
        a = self.engine.analyse(self.conn, proposal("Kad Perniagaan Digital"))
        b = self.engine.analyse(self.conn, proposal("Kad Perniagaan Digital Blokrantai Kriptografi Teragih"))
        score = lambda r: next(m["pasangan_tajuk"]["tfidf"] for m in r["padanan"]
                               if m["id_rekod_psm"] == self.ids["kad"])
        self.assertLess(score(b), score(a))

    def test_four_pairs_and_flowchart_formula(self):
        r = self.engine.analyse(self.conn, proposal("Sistem Parkir Pintar"))
        self.assertEqual(r["pemberat_kaedah"], (0.4, 0.6))
        self.assertEqual(r["pemberat_medan"], (0.4, 0.6))
        for m in r["padanan"]:
            pairs = [m["pasangan_tajuk"]] + [m["pasangan_medan"][f] for f in ("objektif", "skop", "konsep")]
            for p in pairs:
                for k in ("tfidf", "sbert", "hibrid"):
                    self.assertTrue(0.0 <= p[k] <= 1.0)
                self.assertAlmostEqual(p["hibrid"], 0.4 * p["tfidf"] + 0.6 * p["sbert"], places=6)
            content = sum(p["hibrid"] for p in pairs[1:]) / 3
            self.assertAlmostEqual(m["skor_kandungan"], content, places=6)
            self.assertAlmostEqual(m["skor_akhir"], 0.4 * pairs[0]["hibrid"] + 0.6 * content, places=6)
            self.assertTrue(0.0 <= m["skor_akhir"] <= 1.0)

    def test_content_tfidf_uses_abstract_words(self):
        p = proposal("Tajuk Lain Sama Sekali", text="Penderia ultrasonik memantau kekosongan petak parkir.")
        r = self.engine.analyse(self.conn, p)
        parkir = next(m for m in r["padanan"] if m["id_rekod_psm"] == self.ids["parkir"])
        game = next(m for m in r["padanan"] if m["id_rekod_psm"] == self.ids["game"])
        self.assertGreater(parkir["pasangan_medan"]["objektif"]["tfidf"], 0.0)
        self.assertEqual(game["pasangan_medan"]["objektif"]["tfidf"], 0.0)

    def test_closest_sentence_is_a_sentence_of_the_abstract(self):
        r = self.engine.analyse(self.conn, proposal("Sistem Parkir Pintar"))
        for m in r["padanan"]:
            self.assertIn(m["ayat_hampir"], m["abstrak_bm"])

    def test_title_similarity_helper(self):
        self.engine.refresh(self.conn)
        same = self.engine.title_similarity("Sistem Tempahan Bilik", "SISTEM TEMPAHAN BILIK")
        self.assertAlmostEqual(same["sbert"], 1.0, places=5)
        self.assertAlmostEqual(same["tfidf"], 1.0, places=5)
        # different words are not ignored just because the archive has never seen them
        diff = self.engine.title_similarity("Sistem Reservasi Bilik", "Sistem Tempahan Bilik")
        self.assertLess(diff["tfidf"], 0.9)

    # ------------------------------------------------------------ ranking
    def test_returns_available_records_when_fewer_than_five(self):
        r = self.engine.analyse(self.conn, proposal("Sistem Parkir Pintar"))
        self.assertEqual(len(r["padanan"]), 3)
        self.assertEqual([m["kedudukan"] for m in r["padanan"]], [1, 2, 3])
        scores = [m["skor_akhir"] for m in r["padanan"]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_never_more_than_five(self):
        for i in range(6):
            records.add_record(self.conn, self.aid, 4, f"Kajian Prestasi Algoritma Nombor {i}",
                               f"Abstrak kajian algoritma bernombor {i} untuk penilaian prestasi model.")
        r = self.engine.analyse(self.conn, proposal("Kajian Algoritma"))
        self.assertEqual(len(r["padanan"]), 5)

    def test_equal_scores_put_selected_category_first(self):
        twin_title, twin_abs = "Sistem Kembar Ujian Kategori", "Abstrak kembar yang sama untuk ujian susunan kategori."
        a = records.add_record(self.conn, self.aid, 1, twin_title, twin_abs, check_duplicates=False)
        b = records.add_record(self.conn, self.aid, 4, twin_title + " ", twin_abs, check_duplicates=False)
        for kat, first in ((1, a), (4, b)):
            r = self.engine.analyse(self.conn, proposal(twin_title, kat=kat, text=twin_abs))
            self.assertEqual(self.top(r)["id_rekod_psm"], first)
            self.assertTrue(self.top(r)["kategori_sama"])

    def test_cross_category_matches_are_kept(self):
        r = self.engine.analyse(self.conn, proposal("Aplikasi Kad Perniagaan Digital Menggunakan NFC", kat=4))
        self.assertEqual(self.top(r)["id_rekod_psm"], self.ids["kad"])
        self.assertFalse(self.top(r)["kategori_sama"])

    def test_same_category_only_option(self):
        eng = SimilarityEngine(SimilarityConfig(cache_dir=self.cache, same_category_only=True), encoder=self.enc)
        r = eng.analyse(self.conn, proposal("Aplikasi Kad", kat=2))
        self.assertEqual([m["id_rekod_psm"] for m in r["padanan"]], [self.ids["parkir"]])

    def test_records_without_malay_abstract_are_not_compared(self):
        records.add_record(self.conn, self.aid, 1, "Rekod Tanpa Abstrak Melayu", None, "English only abstract text here.")
        r = self.engine.analyse(self.conn, proposal("Rekod Tanpa Abstrak Melayu"))
        self.assertEqual(r["bilangan_dibandingkan"], 3)
        self.assertEqual(r["tanpa_abstrak"], 1)

    def test_empty_archive(self):
        for rid in self.ids.values():
            records.delete_record(self.conn, rid)
        with self.assertRaises(EmptyArchiveError):
            self.engine.analyse(self.conn, proposal("Sistem Apa Sahaja"))

    # -------------------------------------------------- refresh and cache
    def test_unchanged_archive_is_not_re_encoded(self):
        self.engine.analyse(self.conn, proposal("Sistem Parkir"))
        before = self.enc.texts
        r = self.engine.analyse(self.conn, proposal("Sistem Parkir"))
        self.assertFalse(r["dikemas_kini"])
        self.assertEqual(self.enc.texts - before, 4)  # only the proposal: title + 3 fields

    def test_new_edited_and_deleted_records_are_detected(self):
        self.engine.analyse(self.conn, proposal("Sistem Parkir"))
        # A record added through another connection (e.g. the OCR tool)
        other = connect(self.db)
        new_id = records.add_record(other, self.aid, 2, "Sistem Pemantauan Kualiti Udara",
                                    "Penderia gas memantau kualiti udara di dalam bilik kuliah.")
        other.close()
        r = self.engine.analyse(self.conn, proposal("Sistem Pemantauan Kualiti Udara"))
        self.assertTrue(r["dikemas_kini"])
        self.assertEqual(self.top(r)["id_rekod_psm"], new_id)
        self.assertEqual(self.engine.last_refresh["encoded"], 1)
        self.assertEqual(self.engine.last_refresh["encoded_titles"], 1)
        # edit a title only: title re-embedded, abstract not re-encoded
        records.update_record(self.conn, self.ids["game"], 3, "Permainan Matematik Interaktif", ABS["game"])
        r = self.engine.analyse(self.conn, proposal("Permainan Matematik Interaktif"))
        self.assertEqual(self.top(r)["id_rekod_psm"], self.ids["game"])
        self.assertEqual(self.engine.last_refresh["encoded"], 0)
        self.assertEqual(self.engine.last_refresh["encoded_titles"], 1)
        # edit an abstract: exactly one record re-encoded
        records.update_record(self.conn, self.ids["parkir"], 2, "Sistem Pengesanan Kekosongan Parkir",
                              ABS["parkir"] + " Data dipaparkan dalam aplikasi web.")
        self.engine.analyse(self.conn, proposal("Sistem Parkir"))
        self.assertEqual(self.engine.last_refresh["encoded"], 1)
        self.assertEqual(self.engine.last_refresh["encoded_titles"], 0)
        # delete
        records.delete_record(self.conn, self.ids["kad"])
        r = self.engine.analyse(self.conn, proposal("Aplikasi Kad Perniagaan Digital Menggunakan NFC"))
        self.assertNotIn(self.ids["kad"], [m["id_rekod_psm"] for m in r["padanan"]])
        self.assertNotIn(self.ids["kad"], self.engine._emb)

    def test_cache_file_is_reused_and_holds_no_student_input(self):
        secret = "RahsiaCadanganPelajarXYZ"
        self.engine.analyse(self.conn, proposal("Sistem Parkir " + secret, text=secret + " objektif projek ujian."))
        enc2 = HashEncoder()
        eng2 = SimilarityEngine(SimilarityConfig(cache_dir=self.cache), encoder=enc2)
        eng2.refresh(self.conn)
        self.assertEqual(enc2.texts, 0)  # embeddings loaded from the cache file
        files = list(self.cache.glob("*.npz"))
        self.assertEqual(len(files), 1)
        self.assertNotIn(secret.encode(), files[0].read_bytes())

    def test_analysis_writes_nothing_to_the_database(self):
        def snapshot():
            tables = [r[0] for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            return tables, [self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables]
        before = snapshot()
        self.engine.analyse(self.conn, proposal("Sistem Parkir"))
        self.assertEqual(before, snapshot())

    # ------------------------------------------- Pensyarah Cari Tajuk
    def test_title_search_lists_titles_with_the_same_word(self):
        r = self.engine.search_titles(self.conn, "Kad Perniagaan")
        self.assertEqual([h["id_rekod_psm"] for h in r["padanan"]], [self.ids["kad"]])
        h = r["padanan"][0]
        self.assertEqual(h["perkataan_sama"], ["kad", "perniagaan"])
        t, a = h["pasangan_tajuk"], h["pasangan_abstrak"]
        self.assertAlmostEqual(t["hibrid"], 0.3 * t["tfidf"] + 0.7 * t["sbert"], places=6)
        self.assertAlmostEqual(a["hibrid"], 0.3 * a["tfidf"] + 0.7 * a["sbert"], places=6)
        self.assertAlmostEqual(h["skor"], 0.6 * t["hibrid"] + 0.4 * a["hibrid"], places=6)
        self.assertEqual(r["pemberat_kaedah"], (0.3, 0.7))
        self.assertEqual(r["pemberat_medan"], (0.6, 0.4))

    def test_word_only_in_the_abstract_is_also_listed(self):
        # "ultrasonik" and "penderia" are only in the parking ABSTRACT
        r = self.engine.search_titles(self.conn, "Penderia Ultrasonik")
        self.assertEqual([h["id_rekod_psm"] for h in r["padanan"]], [self.ids["parkir"]])
        m = r["padanan"][0]["padanan_perkataan"]
        self.assertEqual([(x["kata"], x["dalam_tajuk"], x["dalam_abstrak"]) for x in m],
                         [("penderia", False, True), ("ultrasonik", False, True)])
        self.assertIn("ultrasonik", m[0]["ayat"])
        self.assertEqual(self.engine.search_titles(self.conn, "Robot Penyapu Lantai")["padanan"], [])

    def test_word_in_the_abstract_raises_the_percentage(self):
        records.add_record(self.conn, self.aid, 2, "Sistem Penderia Pintar Rumah",
                           "Abstrak ujian rumah pintar dengan kawalan lampu dan kipas sahaja.")
        r = self.engine.search_titles(self.conn, "Penderia")
        scores = [h["skor"] for h in r["padanan"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        parkir = next(h for h in r["padanan"] if h["id_rekod_psm"] == self.ids["parkir"])
        self.assertGreater(parkir["pasangan_abstrak"]["tfidf"], 0.0)   # "penderia" is in its abstract

    def test_word_count_in_abstract_is_reported(self):
        records.add_record(self.conn, self.aid, 2, "Sistem Kawalan Lampu Rumah",
                           "Penderia cahaya digunakan. Data penderia dihantar ke pelayan. "
                           "Setiap penderia diuji tiga kali dalam projek ini.")
        r = self.engine.search_titles(self.conn, "penderia")
        h = next(h for h in r["padanan"] if h["tajuk"] == "Sistem Kawalan Lampu Rumah")
        m = h["padanan_perkataan"][0]
        self.assertEqual((m["kata"], m["dalam_tajuk"], m["kali_abstrak"]), ("penderia", False, 3))
        self.assertIn("ayat", h["pasangan_abstrak"])

    def test_generic_word_adds_no_tfidf(self):
        """'sistem' is generic: a title sharing only 'sistem' gets 0 title TF-IDF."""
        records.add_record(self.conn, self.aid, 2, "Sistem Kawalan Lampu Rumah",
                           "Abstrak ujian tentang penderia cahaya untuk lampu rumah sahaja.")
        r = self.engine.search_titles(self.conn, "sistem penderia")
        h = next(h for h in r["padanan"] if h["tajuk"] == "Sistem Kawalan Lampu Rumah")
        self.assertEqual(h["pasangan_tajuk"]["tfidf"], 0.0)

    def test_generic_words_alone_are_not_enough(self):
        r = self.engine.search_titles(self.conn, "Sistem Aplikasi Menggunakan")
        self.assertEqual(r["kata_kunci"], [])
        self.assertEqual(r["padanan"], [])
        self.assertIn("sistem", r["kata_umum"])

    def test_synonym_list_finds_related_titles(self):
        # tempahan = reservasi is in psm_similarity/sinonim.py
        records.add_record(self.conn, self.aid, 1, "Sistem Reservasi Bilik Mesyuarat",
                           "Abstrak ujian sistem reservasi bilik mesyuarat untuk pejabat sahaja.")
        r = self.engine.search_titles(self.conn, "Tempahan Dewan")
        self.assertEqual([h["tajuk"] for h in r["padanan"]], ["Sistem Reservasi Bilik Mesyuarat"])
        self.assertEqual(r["padanan"][0]["perkataan_seerti"], [{"kata_anda": "tempahan", "kata_tajuk": "reservasi"}])
        self.assertIn("reservasi", r["kata_seerti"])
        # two-word group member: "aliran optik" -> "optical flow"
        records.add_record(self.conn, self.aid, 3, "Pengesanan Gerakan Teknik Optical Flow",
                           "Abstrak ujian pengesanan gerakan menggunakan teknik optical flow sahaja.")
        r = self.engine.search_titles(self.conn, "Aliran Optik")
        self.assertEqual([h["tajuk"] for h in r["padanan"]], ["Pengesanan Gerakan Teknik Optical Flow"])

    def test_unrelated_word_is_never_matched_by_meaning_alone(self):
        # the real model once scored "alam" ~ "penyulitan" 0.82; meaning alone no longer lists a title
        records.add_record(self.conn, self.aid, 4, "Sistem Penyembunyian Dan Penyulitan Teks",
                           "Abstrak ujian penyulitan teks ke dalam imej sahaja untuk tujuan ujian.")
        r = self.engine.search_titles(self.conn, "Bencana Alam")
        self.assertNotIn("Sistem Penyembunyian Dan Penyulitan Teks", [h["tajuk"] for h in r["padanan"]])

    def test_title_search_says_where_the_word_appears(self):
        r = self.engine.search_titles(self.conn, "Sistem NFC")
        m = r["padanan"][0]["padanan_perkataan"]
        self.assertEqual(len(m), 1)
        self.assertEqual((m[0]["kata"], m[0]["dalam_tajuk"], m[0]["dalam_abstrak"]), ("nfc", True, True))
        self.assertIn("NFC", m[0]["ayat"])
        # a title word that is not in the abstract
        records.add_record(self.conn, self.aid, 1, "Sistem Kod QR Stor Senjata",
                           "Abstrak ujian tentang keselamatan stor dan pengeluaran senjata sahaja.")
        r = self.engine.search_titles(self.conn, "Sistem QR")
        hit = next(h for h in r["padanan"] if h["tajuk"] == "Sistem Kod QR Stor Senjata")
        self.assertEqual([(x["kata"], x["dalam_abstrak"]) for x in hit["padanan_perkataan"]], [("qr", False)])
        self.assertEqual(hit["perkataan_seerti"], [])      # "kod qr" not repeated after "qr"

    def test_title_search_filters(self):
        r = self.engine.search_titles(self.conn, "Kad Perniagaan", id_kategori=2)
        self.assertEqual(r["padanan"], [])
        r = self.engine.search_titles(self.conn, "Kad Perniagaan", tahun=2022)
        self.assertEqual(len(r["padanan"]), 1)

    def test_tiny_sentence_fragments_are_joined(self):
        from psm_similarity.text import excerpt_sentences
        parts = excerpt_sentences("Sistem ini dibangunkan untuk pelajar universiti. Hal ini kerana. "
                                  "Banyak masalah berlaku setiap tahun di kampus. Ok.")
        self.assertEqual(parts, ["Sistem ini dibangunkan untuk pelajar universiti.",
                                 "Hal ini kerana. Banyak masalah berlaku setiap tahun di kampus. Ok."])

    def test_weights_must_add_up_to_one(self):
        with self.assertRaises(ValueError):
            SimilarityConfig(weight_tfidf=0.5, weight_sbert=0.6)
        with self.assertRaises(ValueError):
            SimilarityConfig(weight_title=0.5, weight_content=0.6)
        with self.assertRaises(ValueError):
            SimilarityConfig(search_weight_tfidf=0.5, search_weight_sbert=0.6)


class ValidationTest(unittest.TestCase):
    def test_valid_proposal(self):
        self.assertEqual(validate_proposal(proposal("Aplikasi Kad Perniagaan Digital NFC"), [1, 2, 3, 4]), [])

    def test_empty_short_and_meaningless(self):
        p = {"tajuk": "", "id_kategori": None, "objektif": "pendek", "skop": "asdfgh qwrtzx zxcvbn mnbvcx lkjhgf",
             "konsep": "ujian ujian ujian ujian ujian ujian ujian"}
        errors = validate_proposal(p, [1, 2, 3, 4])
        self.assertEqual(len(errors), 5)

    def test_acronyms_are_allowed(self):
        p = proposal("Sistem IoT NFC QR ESP32")
        self.assertEqual(validate_proposal(p, [1, 2, 3, 4]), [])


if __name__ == "__main__":
    unittest.main()
