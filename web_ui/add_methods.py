"""Other ways to add records on the Tambah Rekod PSM page (Pentadbir only):

* Muat Naik PDF / Gambar (OCR): Tesseract reads the abstract page(s); the
  Pentadbir checks and corrects the text, then copies it into the normal
  form, completes title / category / year and saves. Nothing is saved
  without that review. Uploaded files and OCR text are kept in memory only.
* Import CSV: preview, validation and duplicate checks first; records are
  saved only after "Import", with a verified backup made just before.

The OCR code is reused from ocr_tool/ (ocr_engine.py, text_utils.py).
"""
import streamlit as st

from psm_database import backup, db_session
from psm_database.config import get_backup_dir, get_db_path

from . import components as ui
from . import record_import, services, session

MODE_FORM = "Isi Borang"
MODE_OCR = "Muat Naik PDF / Gambar (OCR)"
MODE_CSV = "Import CSV"
MODES = (MODE_FORM, MODE_OCR, MODE_CSV)


def _admin_or_logout(conn):
    user = services.load_account(conn, st.session_state.get("id_akaun"))
    if not user or user["peranan"] != services.ROLE_ADMIN:
        session.logout("Akses tidak dibenarkan. Sila log masuk sebagai pentadbir.", "error")
        return None
    return user


def _bump(counter_key) -> None:
    """Give a file uploader a new key, which empties it."""
    st.session_state[counter_key] = st.session_state.get(counter_key, 0) + 1


# ===================================================================== CSV
def _do_csv_import() -> None:
    stored = st.session_state.get("csv_data")
    if not stored:
        return
    include_warn = bool(st.session_state.get("csv_warn_ok"))
    with db_session() as conn:
        admin = _admin_or_logout(conn)
        if admin is None:
            return
        checked = record_import.parse_and_validate(conn, stored)  # check again against the latest archive
        if checked["errors"] and not checked["rows"]:
            st.session_state["csv_message"] = ("error", " ".join(checked["errors"]))
            return
        try:
            saved_backup = backup.backup_database(get_db_path(), get_backup_dir(), label="sebelum_import")
        except Exception as exc:
            st.session_state["csv_message"] = ("error", f"Import dibatalkan kerana salinan sandaran gagal: {exc}")
            return
        outcome = record_import.import_rows(conn, admin["id_pentadbir"], checked["rows"], include_warn)
    skipped = len(checked["rows"]) - len(outcome["saved"]) - len(outcome["failed"])
    message = f"{len(outcome['saved'])} rekod berjaya diimport."
    if skipped:
        message += f" {skipped} baris dilangkau (ralat, pendua atau amaran)."
    if outcome["failed"]:
        message += " Gagal: " + "; ".join(f"baris {b}: {e}" for b, e in outcome["failed"])
    message += f" Salinan sandaran sebelum import: {saved_backup.name}"
    session.flash("success" if outcome["saved"] else "warning", message)
    st.session_state.pop("csv_data", None)
    st.session_state["csv_warn_ok"] = False
    _bump("csv_uploader_n")


def render_csv_import(conn, user) -> None:
    st.markdown(
        '<div class="psm-h2">Import rekod daripada fail CSV</div>'
        '<p class="psm-muted">Lajur wajib: <b>TAJUK</b>, <b>KATEGORI</b> (Sistem Maklumat, IoT, Multimedia '
        'atau Penyelidikan), <b>ABSTRAK_BM</b>. Lajur pilihan: <b>TAHUN</b>, <b>ABSTRAK_BI</b>. '
        'Baris pertama mesti nama lajur. Rekod disemak dahulu dan hanya disimpan selepas anda '
        'menekan butang Import.</p>',
        unsafe_allow_html=True)
    message = st.session_state.pop("csv_message", None)
    if message:
        getattr(st, message[0])(message[1])
    st.download_button("Muat Turun Templat CSV", data=record_import.template_bytes(),
                       file_name="templat_arkib_psm.csv", mime="text/csv", key="btn_templat")
    upload = st.file_uploader("Pilih fail CSV", type=["csv"],
                              key=f"csv_upload_{st.session_state.get('csv_uploader_n', 0)}")
    if upload is None:
        st.session_state.pop("csv_data", None)
        return
    data = upload.getvalue()
    st.session_state["csv_data"] = data          # memory only, for the Import button
    result = record_import.parse_and_validate(conn, data)
    for error in result["errors"]:
        st.error(error)
    if not result["rows"]:
        return

    c = result["counts"]
    ui.stat_cards([
        ("Sedia diimport", c[record_import.STATUS_OK], "Lulus semua semakan"),
        ("Amaran", c[record_import.STATUS_WARN], "Tajuk hampir sama dengan rekod sedia ada"),
        ("Pendua", c[record_import.STATUS_DUP], "Sudah wujud, akan dilangkau"),
        ("Ralat", c[record_import.STATUS_ERROR], "Perlu dibetulkan dalam fail"),
    ])
    st.dataframe(
        [{"Baris": r["baris"], "Status": r["status"], "Tajuk": r["tajuk"], "Kategori": r["kategori"],
          "Tahun": r["tahun"] if r["tahun"] is not None else "", "Abstrak BM (aksara)": len(r["abstrak_bm"]),
          "Abstrak BI": "Ada" if r["abstrak_bi"] else "Tiada", "Catatan": r["catatan"]}
         for r in result["rows"]],
        hide_index=True, **ui.FULL_WIDTH)
    include_warn = False
    if c[record_import.STATUS_WARN]:
        include_warn = st.checkbox("Import juga rekod yang bertanda Amaran (tajuk hampir sama)",
                                   key="csv_warn_ok")
    n = c[record_import.STATUS_OK] + (c[record_import.STATUS_WARN] if include_warn else 0)
    st.caption("Satu salinan sandaran pangkalan data dibuat secara automatik sebelum import.")
    st.button(f"Import {n} Rekod", key="btn_import_csv", type="primary", disabled=n == 0,
              icon=":material/upload:", on_click=_do_csv_import)


# ===================================================================== OCR
@st.cache_data(ttl=600, show_spinner=False)
def _tesseract_status() -> dict:
    try:
        from ocr_tool import ocr_engine
    except ImportError as exc:
        return {"ok": False, "languages": [], "message": f"Pakej OCR belum dipasang ({exc}). "
                                                         "Jalankan: pip install -r requirements.txt"}
    return ocr_engine.configure_tesseract("")


def _bm_from_pages(pages) -> tuple:
    """Malay abstract text from the OCR pages, plus notes for the user."""
    from ocr_tool import text_utils
    parts, notes = [], []
    for p in pages:
        raw = p["text"]
        label = f"{p['file']} hlm. {p['page']}"
        if not raw.strip():
            notes.append(f"{label}: tiada teks dibaca.")
            continue
        split = text_utils.split_abstracts(raw)
        if split.bm:
            parts.append(text_utils.clean_ocr_text(split.bm))
            if split.bi:
                notes.append(f"{label}: abstrak Bahasa Inggeris juga dikesan tetapi tidak digunakan dalam fasa ini.")
        elif split.bi:
            notes.append(f"{label}: hanya abstrak Bahasa Inggeris dikesan, jadi halaman ini tidak digunakan.")
        else:
            language = text_utils.guess_language(raw)
            if language == "en":
                notes.append(f"{label}: teks kelihatan dalam Bahasa Inggeris, jadi halaman ini tidak digunakan.")
            else:
                parts.append(text_utils.clean_ocr_text(raw))
                if language == "unknown":
                    notes.append(f"{label}: bahasa tidak dapat dipastikan; teks dimasukkan, sila semak.")
    return text_utils.join_pages(parts) if parts else "", notes


def _ocr_to_form() -> None:
    text = (st.session_state.get("ocr_bm") or "").strip()
    if not text:
        st.session_state["ocr_message"] = ("warning", "Tiada teks untuk dimasukkan ke borang.")
        return
    st.session_state["a_bm"] = text
    st.session_state["tambah_kaedah"] = MODE_FORM
    session.flash("info", "Abstrak hasil OCR telah dimasukkan ke dalam borang. Semak dan betulkan teks, "
                          "lengkapkan tajuk, kategori dan tahun, kemudian tekan Simpan Rekod.")


def _ocr_clear() -> None:
    for key in ("ocr_pages", "ocr_bm", "ocr_notes"):
        st.session_state.pop(key, None)
    _bump("ocr_uploader_n")


def render_ocr(conn, user) -> None:
    st.markdown(
        '<div class="psm-h2">Muat naik PDF atau gambar halaman abstrak</div>'
        '<p class="psm-muted">Tesseract OCR membaca teks daripada gambar atau PDF laporan PSM. '
        'Hasil OCR mungkin mengandungi kesilapan, jadi semak dan betulkan teks sebelum menyimpan rekod.</p>',
        unsafe_allow_html=True)
    status = _tesseract_status()
    if not status.get("ok"):
        st.error(status.get("message") or "Tesseract OCR tidak dapat digunakan.")
        st.info("Pasang Tesseract OCR (dengan bahasa Malay) pada komputer ini. Lihat README_WEB.md, "
                "bahagian OCR. Anda masih boleh menggunakan Isi Borang atau Import CSV.")
        return
    languages = status.get("languages", [])
    lang_options = {"Bahasa Melayu + Inggeris": "msa+eng", "Bahasa Melayu sahaja": "msa"}
    if "msa" not in languages:
        st.warning("Pek bahasa Melayu (msa) Tesseract belum dipasang, jadi hanya bahasa Inggeris boleh "
                   "dibaca dengan tepat. Lihat README_WEB.md, bahagian OCR.")
        lang_options = {"Bahasa Inggeris sahaja": "eng"}

    message = st.session_state.pop("ocr_message", None)
    if message:
        getattr(st, message[0])(message[1])

    from ocr_tool import ocr_engine
    files = st.file_uploader("Pilih gambar (JPG, PNG, ...) atau PDF", type=ocr_engine.IMAGE_TYPES + ["pdf"],
                             accept_multiple_files=True,
                             key=f"ocr_upload_{st.session_state.get('ocr_uploader_n', 0)}")
    c1, c2, c3 = st.columns([1.4, 1.2, 1])
    lang_label = c1.selectbox("Bahasa teks", list(lang_options), key="ocr_lang")
    page_range = c2.text_input("Halaman PDF (pilihan)", key="ocr_pages_range", placeholder="cth. 3-4")
    rotate = c3.selectbox("Putar gambar", [0, 90, 180, 270], key="ocr_rotate",
                          format_func=lambda d: "Tidak" if d == 0 else f"{d}°")
    binarize = st.checkbox("Gambar pudar atau berbayang (tukar kepada hitam putih)", key="ocr_binarize")

    if st.button("Ekstrak Teks", key="btn_ocr", type="primary", icon=":material/document_scanner:",
                 disabled=not files):
        settings = ocr_engine.OcrSettings(lang=lang_options[lang_label], rotate=rotate,
                                          binarize=binarize, page_range=page_range or "")
        pages = []
        try:
            with st.spinner("Sedang membaca teks daripada fail..."):
                for f in files:
                    for p in ocr_engine.extract_pages(f.name, f.getvalue(), settings):
                        pages.append({"file": p.file_name, "page": p.page_no, "text": p.text,
                                      "source": p.source, "thumb": p.thumbnail_png})
        except (ocr_engine.OcrError, ValueError) as exc:
            st.error(str(exc))
            return
        bm, notes = _bm_from_pages(pages)
        st.session_state["ocr_pages"] = pages
        st.session_state["ocr_bm"] = bm
        st.session_state["ocr_notes"] = notes

    pages = st.session_state.get("ocr_pages")
    if not pages:
        return
    for n in st.session_state.get("ocr_notes", []):
        st.caption(n)
    with st.expander(f"Lihat halaman yang dibaca ({len(pages)})"):
        for p in pages:
            left, right = st.columns([1, 2])
            left.image(p["thumb"], caption=f"{p['file']} hlm. {p['page']}")
            right.text_area("Teks asal", p["text"], height=240, disabled=True,
                            key=f"ocr_raw_{p['file']}_{p['page']}")
    st.text_area("Abstrak Bahasa Melayu (hasil OCR, boleh disunting)", key="ocr_bm", height=280)
    words = len((st.session_state.get("ocr_bm") or "").split())
    st.caption(f"{words} perkataan")
    b1, b2, _ = st.columns([1.3, 1, 2.2])
    b1.button("Masukkan ke Borang", key="btn_ocr_form", type="primary", icon=":material/arrow_downward:",
              on_click=_ocr_to_form, **ui.FULL_WIDTH)
    b2.button("Buang Hasil OCR", key="btn_ocr_clear", on_click=_ocr_clear, **ui.FULL_WIDTH)
