"""Tesseract OCR for images and PDFs.  Standalone: not part of the final FYP system."""
import io
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytesseract
from PIL import Image, ImageEnhance, ImageFilter, ImageOps, ImageSequence

from .text_utils import parse_page_range

IMAGE_TYPES = ["png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"]
WINDOWS_DEFAULT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    str(Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe"),
]
MAX_PAGES_WITHOUT_RANGE = 40


class OcrError(RuntimeError):
    """Problems the user can fix (Tesseract missing, language missing, bad file)."""


@dataclass
class OcrSettings:
    lang: str = "msa+eng"        # Tesseract language code(s)
    psm: int = 3                 # page segmentation mode
    grayscale: bool = True       # grey + auto-contrast
    sharpen: bool = False
    binarize: bool = False       # pure black/white (try for faint photos)
    threshold: int = 150         # used only when binarize=True
    rotate: int = 0              # extra clockwise rotation: 0/90/180/270
    pdf_dpi: int = 300
    use_pdf_text: bool = True    # use the PDF text layer when it has one
    page_range: str = ""         # e.g. "1-3,7"; empty = all pages


@dataclass
class PageResult:
    file_name: str
    page_no: int
    text: str
    source: str                  # 'ocr' or 'pdf-text'
    thumbnail_png: bytes


# --------------------------------------------------------------- Tesseract
def find_tesseract(custom_path: str = "") -> str:
    """Return the tesseract executable path, or '' if it cannot be found."""
    candidates = [custom_path, os.environ.get("TESSERACT_CMD", ""), shutil.which("tesseract") or ""]
    candidates += WINDOWS_DEFAULT_PATHS
    for c in candidates:
        if c and Path(c).is_file():
            return str(c)
    return ""


def configure_tesseract(custom_path: str = "") -> dict:
    """Point pytesseract at Tesseract and report version and installed languages."""
    path = find_tesseract(custom_path)
    if not path:
        return {"ok": False, "path": "", "version": "", "languages": [],
                "message": "Tesseract tidak dijumpai. Pasang Tesseract OCR atau isi laluan penuh tesseract.exe."}
    pytesseract.pytesseract.tesseract_cmd = path
    try:
        version = str(pytesseract.get_tesseract_version())
        languages = sorted(pytesseract.get_languages(config=""))
    except Exception as exc:  # pragma: no cover - depends on the local install
        return {"ok": False, "path": path, "version": "", "languages": [],
                "message": f"Tesseract dijumpai tetapi tidak boleh dijalankan: {exc}"}
    return {"ok": True, "path": path, "version": version, "languages": languages, "message": ""}


def check_languages(lang: str, installed) -> None:
    missing = [code for code in lang.split("+") if code not in installed]
    if missing:
        raise OcrError(
            f"Pek bahasa Tesseract tiada: {', '.join(missing)}. "
            "For Malay, install 'msa.traineddata' (see README, section Tesseract). "
            f"Installed languages: {', '.join(installed) or 'none'}.")


# ------------------------------------------------------------ preprocessing
def preprocess(img: Image.Image, s: OcrSettings) -> Image.Image:
    img = ImageOps.exif_transpose(img)           # phone photos: respect the camera rotation
    if s.rotate:
        img = img.rotate(-s.rotate, expand=True)  # PIL rotates anticlockwise, so negate
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    if min(img.size) < 1000:                      # tiny images OCR badly: enlarge
        factor = 2 if min(img.size) >= 500 else 3
        img = img.resize((img.width * factor, img.height * factor), Image.LANCZOS)
    if s.grayscale or s.binarize:
        img = ImageOps.autocontrast(ImageOps.grayscale(img))
    if s.sharpen:
        img = img.filter(ImageFilter.SHARPEN)
        img = ImageEnhance.Contrast(img).enhance(1.3)
    if s.binarize:
        img = img.point(lambda p: 255 if p > s.threshold else 0, mode="L")
    return img


def _thumbnail(img: Image.Image, width: int = 700) -> bytes:
    thumb = ImageOps.exif_transpose(img).convert("RGB")
    if thumb.width > width:
        thumb = thumb.resize((width, int(thumb.height * width / thumb.width)), Image.LANCZOS)
    buf = io.BytesIO()
    thumb.save(buf, format="PNG")
    return buf.getvalue()


def ocr_image(img: Image.Image, s: OcrSettings) -> str:
    processed = preprocess(img, s)
    return pytesseract.image_to_string(processed, lang=s.lang, config=f"--psm {s.psm}")


# --------------------------------------------------------------- file input
def extract_pages(file_name: str, data: bytes, s: OcrSettings) -> list:
    """OCR one uploaded image or PDF and return one PageResult per page."""
    suffix = Path(file_name).suffix.lower().lstrip(".")
    if suffix == "pdf":
        return _extract_pdf(file_name, data, s)
    if suffix in IMAGE_TYPES:
        return _extract_image(file_name, data, s)
    raise OcrError(f"Jenis fail tidak disokong: .{suffix}")


def _extract_image(file_name, data, s):
    try:
        image = Image.open(io.BytesIO(data))
        frames = [f.copy() for f in ImageSequence.Iterator(image)]  # multi-page TIFF support
    except Exception as exc:
        raise OcrError(f"Imej '{file_name}' tidak dapat dibuka: {exc}") from exc
    pages = []
    for number, frame in enumerate(frames, start=1):
        pages.append(PageResult(file_name, number, ocr_image(frame, s), "ocr", _thumbnail(frame)))
    return pages


def _extract_pdf(file_name, data, s):
    try:
        import pymupdf as fitz  # PyMuPDF (new import name)
    except ImportError:
        try:
            import fitz  # older PyMuPDF versions
        except ImportError as exc:  # pragma: no cover
            raise OcrError("PyMuPDF belum dipasang. Jalankan: pip install -r requirements.txt") from exc
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise OcrError(f"PDF '{file_name}' tidak dapat dibuka: {exc}") from exc
    with doc:
        if doc.needs_pass:
            raise OcrError(f"PDF '{file_name}' dikunci dengan kata laluan.")
        total = doc.page_count
        if not s.page_range.strip() and total > MAX_PAGES_WITHOUT_RANGE:
            raise OcrError(f"PDF '{file_name}' mempunyai {total} halaman. Isi 'Pages to read' "
                           f"(contoh 1-3) supaya hanya halaman abstrak diproses.")
        results = []
        for number in parse_page_range(s.page_range, total):
            page = doc[number - 1]
            pix = page.get_pixmap(dpi=s.pdf_dpi)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            embedded = page.get_text("text").strip() if s.use_pdf_text else ""
            if len(embedded) >= 40:
                results.append(PageResult(file_name, number, embedded, "pdf-text", _thumbnail(image)))
            else:
                results.append(PageResult(file_name, number, ocr_image(image, s), "ocr", _thumbnail(image)))
        return results
