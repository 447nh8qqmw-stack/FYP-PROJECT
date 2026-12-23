"""Text-cleaning tests (always run) and real Tesseract tests (skipped if Tesseract
or PyMuPDF is missing).  Pictures are generated here from fake TEST sentences."""
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ocr_tool import ocr_engine, text_utils

BM = ("Projek ini membangunkan sistem untuk membantu pengguna menguruskan data dengan lebih mudah. "
      "Sistem ini akan diuji oleh pelajar di dalam kampus.")
BI = ("This project develops a system that helps users manage data more easily. "
      "The system will be tested by students on the campus.")


class TestTextUtils(unittest.TestCase):
    def test_clean_joins_lines_and_hyphenation(self):
        raw = "Sistem ini mem-\nbangunkan aplikasi\nuntuk   pengguna.\n\n\nPerenggan   kedua.\f"
        self.assertEqual(text_utils.clean_ocr_text(raw),
                         "Sistem ini membangunkan aplikasi untuk pengguna.\n\nPerenggan kedua.")
        self.assertEqual(text_utils.clean_ocr_text("mem-\nbangunkan", join_hyphenation=False), "mem- bangunkan")
        self.assertEqual(text_utils.clean_ocr_text("real-\nTime"), "real- Time")  # capital: not joined
        self.assertEqual(text_utils.clean_ocr_text(""), "")
        # a paragraph break in the middle of a sentence is repaired; a real one is kept
        self.assertEqual(text_utils.clean_ocr_text("di dalam\n\nkampus itu."), "di dalam kampus itu.")
        self.assertEqual(text_utils.clean_ocr_text("Ayat satu.\n\nayat dua."), "Ayat satu.\n\nayat dua.")

    def test_split_both_abstracts(self):
        text = f"ABSTRAK\n{BM}\n\nKata kunci: sistem\n\nABSTRACT\n{BI}\n\nPENGHARGAAN\nTerima kasih."
        r = text_utils.split_abstracts(text)
        self.assertTrue(r.bm.startswith("Projek ini"))
        self.assertIn("Kata kunci", r.bm)
        self.assertTrue(r.bi.startswith("This project"))
        self.assertNotIn("Terima kasih", r.bi)

    def test_split_english_first_and_colon_headings(self):
        r = text_utils.split_abstracts(f"Abstract:\n{BI}\nAbstrak.\n{BM}")
        self.assertTrue(r.bi.startswith("This project"))
        self.assertTrue(r.bm.startswith("Projek ini"))

    def test_split_without_headings(self):
        r = text_utils.split_abstracts(BM)
        self.assertEqual((r.bm, r.bi), ("", ""))
        self.assertTrue(r.notes)

    def test_guess_language(self):
        self.assertEqual(text_utils.guess_language(BM), "ms")
        self.assertEqual(text_utils.guess_language(BI), "en")
        self.assertEqual(text_utils.guess_language("xyz"), "unknown")

    def test_join_pages(self):
        self.assertEqual(text_utils.join_pages(["Ayat satu tamat.", "Ayat dua."]), "Ayat satu tamat.\n\nAyat dua.")
        self.assertEqual(text_utils.join_pages(["Ayat yang belum", "habis di sini."]), "Ayat yang belum habis di sini.")

    def test_page_range(self):
        self.assertEqual(text_utils.parse_page_range("", 3), [1, 2, 3])
        self.assertEqual(text_utils.parse_page_range("1-2, 5, 2", 10), [1, 2, 5])
        self.assertEqual(text_utils.parse_page_range("2-99", 4), [2, 3, 4])
        for bad in ("abc", "3-1", "9"):
            with self.assertRaises(ValueError):
                text_utils.parse_page_range(bad, 4)


def _tesseract():
    info = ocr_engine.configure_tesseract()
    return info if info["ok"] else None


def _make_image(text, size=(1700, 700), font_size=44, rotate=0):
    from PIL import Image, ImageDraw, ImageFont
    import textwrap
    candidates = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:\\Windows\\Fonts\\arial.ttf"]
    font = None
    for c in candidates:
        if Path(c).exists():
            font = ImageFont.truetype(c, font_size)
            break
    if font is None:
        raise unittest.SkipTest("no TrueType font found to draw the test picture")
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    y = 60
    for paragraph in text.split("\n"):
        for line in (textwrap.wrap(paragraph, 48) or [""]):
            d.text((60, y), line, fill="black", font=font)
            y += font_size + 18
    return img.rotate(rotate, expand=True) if rotate else img


def _png(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@unittest.skipUnless(_tesseract(), "Tesseract not installed")
class TestRealOcr(unittest.TestCase):
    def setUp(self):
        self.info = _tesseract()

    def words(self, text):
        return set(text_utils.re.findall(r"[a-z]+", text.lower()))

    def test_english_image(self):
        r = ocr_engine.extract_pages("en.png", _png(_make_image(BI)), ocr_engine.OcrSettings(lang="eng"))
        self.assertEqual(len(r), 1)
        self.assertGreater(len(self.words(r[0].text) & self.words(BI)) / len(self.words(BI)), 0.85)
        self.assertEqual(r[0].source, "ocr")
        self.assertTrue(r[0].thumbnail_png.startswith(b"\x89PNG"))

    def test_malay_image_with_msa_eng(self):
        if "msa" not in self.info["languages"]:
            self.skipTest("msa language data not installed")
        r = ocr_engine.extract_pages("ms.png", _png(_make_image(BM)), ocr_engine.OcrSettings(lang="msa+eng"))
        self.assertGreater(len(self.words(r[0].text) & self.words(BM)) / len(self.words(BM)), 0.85)

    def test_missing_language_gives_clear_error(self):
        with self.assertRaises(ocr_engine.OcrError):
            ocr_engine.check_languages("xyz+eng", self.info["languages"])

    def test_rotation_option_fixes_sideways_photo(self):
        sideways = _make_image(BI, rotate=90)          # rotated anticlockwise by 90
        r = ocr_engine.extract_pages("s.png", _png(sideways), ocr_engine.OcrSettings(lang="eng", rotate=90))
        self.assertGreater(len(self.words(r[0].text) & self.words(BI)) / len(self.words(BI)), 0.8)

    def test_exif_orientation_is_respected(self):
        img = _make_image(BI)
        exif = img.getexif()
        exif[0x0112] = 6                                # "rotate 90 CW to display"
        sideways = img.rotate(90, expand=True)          # stored sideways, as phones do
        buf = io.BytesIO()
        sideways.save(buf, format="JPEG", exif=exif)
        r = ocr_engine.extract_pages("p.jpg", buf.getvalue(), ocr_engine.OcrSettings(lang="eng"))
        self.assertGreater(len(self.words(r[0].text) & self.words(BI)) / len(self.words(BI)), 0.8)

    def test_binarize_and_sharpen_options_run(self):
        s = ocr_engine.OcrSettings(lang="eng", binarize=True, sharpen=True)
        r = ocr_engine.extract_pages("b.png", _png(_make_image(BI)), s)
        self.assertGreater(len(r[0].text), 40)

    def test_bad_files_raise_ocr_error(self):
        with self.assertRaises(ocr_engine.OcrError):
            ocr_engine.extract_pages("x.png", b"not an image", ocr_engine.OcrSettings(lang="eng"))
        with self.assertRaises(ocr_engine.OcrError):
            ocr_engine.extract_pages("x.docx", b"abc", ocr_engine.OcrSettings(lang="eng"))
        with self.assertRaises(ocr_engine.OcrError):
            ocr_engine.extract_pages("x.pdf", b"not a pdf", ocr_engine.OcrSettings(lang="eng"))


try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:  # pragma: no cover
        fitz = None


@unittest.skipUnless(_tesseract() and fitz, "Tesseract or PyMuPDF not installed")
class TestPdf(unittest.TestCase):
    def words(self, text):
        return set(text_utils.re.findall(r"[a-z]+", text.lower()))

    def scanned_pdf(self, texts):
        doc = fitz.open()
        for t in texts:
            page = doc.new_page(width=595, height=842)
            page.insert_image(page.rect, stream=_png(_make_image(t, size=(1240, 1754), font_size=40)))
        return doc.tobytes()

    def text_pdf(self, texts):
        doc = fitz.open()
        for t in texts:
            page = doc.new_page()
            page.insert_textbox(fitz.Rect(50, 50, 545, 700), t, fontsize=12)
        return doc.tobytes()

    def test_scanned_pdf_uses_ocr(self):
        r = ocr_engine.extract_pages("scan.pdf", self.scanned_pdf([BI, "Second page of the scanned test file " * 3]),
                                     ocr_engine.OcrSettings(lang="eng"))
        self.assertEqual([p.page_no for p in r], [1, 2])
        self.assertTrue(all(p.source == "ocr" for p in r))
        self.assertGreater(len(self.words(r[0].text) & self.words(BI)) / len(self.words(BI)), 0.8)

    def test_digital_pdf_uses_text_layer(self):
        r = ocr_engine.extract_pages("dig.pdf", self.text_pdf([BI]), ocr_engine.OcrSettings(lang="eng"))
        self.assertEqual(r[0].source, "pdf-text")
        self.assertIn("system", r[0].text)
        r2 = ocr_engine.extract_pages("dig.pdf", self.text_pdf([BI]),
                                      ocr_engine.OcrSettings(lang="eng", use_pdf_text=False))
        self.assertEqual(r2[0].source, "ocr")

    def test_page_range_and_large_pdf_guard(self):
        data = self.text_pdf(["Halaman nombor %d dalam fail ujian ini sahaja ya." % i for i in range(1, 46)])
        with self.assertRaises(ocr_engine.OcrError):
            ocr_engine.extract_pages("big.pdf", data, ocr_engine.OcrSettings(lang="eng"))
        r = ocr_engine.extract_pages("big.pdf", data, ocr_engine.OcrSettings(lang="eng", page_range="2-3"))
        self.assertEqual([p.page_no for p in r], [2, 3])

    def test_password_pdf_refused(self):
        doc = fitz.open()
        doc.new_page()
        data = doc.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="secret")
        with self.assertRaises(ocr_engine.OcrError):
            ocr_engine.extract_pages("locked.pdf", data, ocr_engine.OcrSettings(lang="eng"))


if __name__ == "__main__":
    unittest.main()
