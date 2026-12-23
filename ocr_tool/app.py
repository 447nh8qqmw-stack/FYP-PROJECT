"""Standalone OCR data-collection tool for the PSM archive.

NOT part of the final FYP web system. It only helps to collect real
historical PSM records into the same SQLite database as the web system (data/psm.db).

Run from the project root:   streamlit run ocr_tool/app.py
"""
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import pytesseract
import streamlit as st

from ocr_tool import ocr_engine, text_utils
from psm_database import accounts, backup, connect, integrity, records
from psm_database.config import TARGET_PER_CATEGORY, get_backup_dir, get_db_path, get_export_dir

st.set_page_config(page_title="PSM OCR Data Collection Tool", layout="wide")

DB_PATH = get_db_path()

ROLE_AUTO = "Auto (use ABSTRAK / ABSTRACT headings or detect language)"
ROLE_BM = "Malay abstract (Abstrak BM)"
ROLE_BI = "English abstract (Abstract BI)"
ROLE_SKIP = "Skip this page"
ROLES = [ROLE_AUTO, ROLE_BM, ROLE_BI, ROLE_SKIP]

LANG_MODES = {"Malay + English (msa+eng)": "msa+eng", "Malay only (msa)": "msa",
              "English only (eng)": "eng"}
PSM_MODES = {3: "3 - Automatic page layout (default)",
             4: "4 - One column of text, varying sizes",
             6: "6 - One uniform block of text"}

NAV_ADD = "1. Add record (OCR)"
NAV_BROWSE = "2. Browse, search and edit"
NAV_EXPORT = "3. Export CSV and backup"
NAV_CHECK = "4. Database check"

FORM_DEFAULTS = {"f_tajuk": "", "f_kategori": None, "f_tahun": None, "f_bm": "", "f_bi": "",
                 "f_verified": False, "f_one_ok": False, "f_near_ok": False}


# ----------------------------------------------------------------- helpers
@contextmanager
def db():
    """Short-lived connection (foreign keys ON) for each operation."""
    conn = connect(DB_PATH)
    try:
        yield conn
    finally:
        conn.close()


@st.cache_data(show_spinner=False)
def tesseract_status(custom_path: str) -> dict:
    return ocr_engine.configure_tesseract(custom_path)


def clear_ocr_state():
    for key in [k for k in st.session_state if k.startswith(("ocrtext_", "ocrrole_"))]:
        del st.session_state[key]
    st.session_state["ocr_pages"] = []


def reset_add_form():
    for key, value in FORM_DEFAULTS.items():
        st.session_state[key] = value


def show_duplicates(dups: dict) -> bool:
    """Show duplicate warnings; return True if a blocking duplicate exists."""
    for d in dups["exact_title"]:
        st.error(f"A record with the same title already exists: #{d['id_rekod_psm']} - {d['tajuk']}")
    for d in dups["same_abstract_bm"]:
        st.error(f"The Malay abstract is identical to record #{d['id_rekod_psm']} ({d['tajuk']}).")
    for d in dups["same_abstract_bi"]:
        st.error(f"The English abstract is identical to record #{d['id_rekod_psm']} ({d['tajuk']}).")
    return records.has_blocking_duplicates(dups)


def apply_ocr_to_form():
    """Callback: copy the reviewed OCR text of the chosen pages into the form."""
    pages = st.session_state.get("ocr_pages", [])
    join_hyphens = st.session_state.get("opt_hyphen", True)
    clean_on = st.session_state.get("opt_clean", True)
    bm_parts, bi_parts, notes = [], [], []

    def tidy(text):
        return text_utils.clean_ocr_text(text, join_hyphens) if clean_on else text.strip()

    for i, page in enumerate(pages):
        role = st.session_state.get(f"ocrrole_{i}", ROLE_AUTO)
        raw = st.session_state.get(f"ocrtext_{i}", page["text"])
        label = f"{page['file']} p.{page['page']}"
        if role == ROLE_SKIP or not raw.strip():
            continue
        split = text_utils.split_abstracts(raw)
        if role == ROLE_BM:
            bm_parts.append(tidy(split.bm or raw))
        elif role == ROLE_BI:
            bi_parts.append(tidy(split.bi or raw))
        else:  # auto
            if split.bm or split.bi:
                if split.bm:
                    bm_parts.append(tidy(split.bm))
                if split.bi:
                    bi_parts.append(tidy(split.bi))
            else:
                language = text_utils.guess_language(raw)
                if language == "ms":
                    bm_parts.append(tidy(raw))
                elif language == "en":
                    bi_parts.append(tidy(raw))
                else:
                    notes.append(f"{label}: could not tell the language - choose Malay or English for this page.")
    if bm_parts:
        st.session_state["f_bm"] = text_utils.join_pages(bm_parts)
    if bi_parts:
        st.session_state["f_bi"] = text_utils.join_pages(bi_parts)
    summary = f"Form updated: Malay abstract {'filled' if bm_parts else 'unchanged'}, " \
              f"English abstract {'filled' if bi_parts else 'unchanged'}."
    st.session_state["apply_msg"] = (summary + (" " + " ".join(notes) if notes else ""))


# --------------------------------------------------- start-up safety checks
if not DB_PATH.exists():
    st.error(f"Database not found: {DB_PATH}\n\nRun  `python scripts/init_db.py`  first.")
    st.stop()

with db() as _conn:
    _schema_problems = integrity.verify_schema(_conn)
if _schema_problems:
    st.error("This database file does NOT match the ERD, so the tool will not write to it.")
    for _p in _schema_problems:
        st.write("- " + _p)
    if any("migrate_add_pensyarah" in _p for _p in _schema_problems):
        st.info("Close this tool and the web system, then run `python scripts/migrate_add_pensyarah.py` "
                "once. It backs up the database first and keeps all records.")
    else:
        st.info("Do not delete the file. Rename it, then run `python scripts/init_db.py` to create a correct one.")
    st.stop()

st.session_state.setdefault("ocr_pages", [])
st.session_state.setdefault("uploader_nonce", 0)
for _k, _v in FORM_DEFAULTS.items():
    st.session_state.setdefault(_k, _v)

if "auto_backup_msg" not in st.session_state:
    try:
        _made = backup.auto_daily_backup(DB_PATH, get_backup_dir())
        st.session_state["auto_backup_msg"] = (
            f"Daily automatic backup created: {_made.name}" if _made else "Daily backup: up to date")
    except Exception as exc:  # a failed backup must never stop the tool
        st.session_state["auto_backup_msg"] = f"Automatic backup failed: {exc}"

# ----------------------------------------------------------------- sidebar
with db() as conn:
    categories = records.list_categories(conn)
    category_counts = records.counts_by_category(conn)
    admins = accounts.list_admins(conn)

CAT_NAME = {c["id_kategori"]: c["nama"] for c in categories}
CAT_IDS = [c["id_kategori"] for c in categories]

st.sidebar.title("PSM data collection")
st.sidebar.caption("Standalone OCR tool for my own dataset collection. "
                   "It is NOT part of the final FYP system.")
nav = st.sidebar.radio("Menu", [NAV_ADD, NAV_BROWSE, NAV_EXPORT, NAV_CHECK], key="nav")

st.sidebar.subheader("Progress (target 10 each)")
total_saved = sum(c["jumlah"] for c in category_counts)
for c in category_counts:
    st.sidebar.caption(f"{c['nama']}: {c['jumlah']} / {TARGET_PER_CATEGORY}")
    st.sidebar.progress(min(c["jumlah"] / TARGET_PER_CATEGORY, 1.0))
st.sidebar.caption(f"Total: {total_saved} / {TARGET_PER_CATEGORY * len(categories)}")

st.sidebar.subheader("Administrator for new records")
admin_id = None
if not admins:
    st.sidebar.error("No administrator account yet. Run `python scripts/create_admin.py`, "
                     "then reload this page. Saving is disabled until then.")
else:
    admin_labels = {a["id_pentadbir"]: f"{a['nama']} ({a['no_staf']})" for a in admins}
    if len(admins) == 1:
        admin_id = admins[0]["id_pentadbir"]
        st.sidebar.write(admin_labels[admin_id])
    else:
        admin_id = st.sidebar.selectbox("Administrator", list(admin_labels), format_func=admin_labels.get,
                                        key="acting_admin")

with st.sidebar.expander("Tesseract OCR"):
    custom_tess = st.text_input("Full path to tesseract.exe (only if not found automatically)",
                                key="tess_path")
    if st.button("Re-check Tesseract", key="btn_recheck"):
        tesseract_status.clear()
tess = tesseract_status(custom_tess)
if tess["ok"]:
    pytesseract.pytesseract.tesseract_cmd = tess["path"]
    st.sidebar.caption(f"Tesseract {tess['version']} - languages: {', '.join(tess['languages'])}")
else:
    st.sidebar.error(tess["message"])
st.sidebar.caption(st.session_state["auto_backup_msg"])

# ============================================================ 1. ADD RECORD
if nav == NAV_ADD:
    if st.session_state.pop("_reset_form", False):
        reset_add_form()
    st.header("Add a historical PSM record")
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))

    # ---- Step 1: OCR
    st.subheader("Step 1 - Extract text from photographs or PDFs (optional)")
    st.caption("You can also skip this step and type everything in Step 2.")
    files = st.file_uploader(
        "Upload photographs or PDF pages of the abstracts (Malay and English)",
        type=ocr_engine.IMAGE_TYPES + ["pdf"], accept_multiple_files=True,
        key=f"uploader_{st.session_state['uploader_nonce']}")

    c1, c2, c3 = st.columns(3)
    lang_label = c1.selectbox("Language in the pictures", list(LANG_MODES), key="opt_lang")
    psm = c2.selectbox("Page layout mode", list(PSM_MODES), format_func=PSM_MODES.get, key="opt_psm")
    rotate = c3.selectbox("Rotate pictures clockwise", [0, 90, 180, 270], key="opt_rotate")
    c1, c2, c3 = st.columns(3)
    grayscale = c1.checkbox("Grayscale + auto-contrast", value=True, key="opt_gray")
    sharpen = c2.checkbox("Sharpen", value=False, key="opt_sharp")
    binarize = c3.checkbox("Black and white (for faint photos)", value=False, key="opt_bin")
    c1, c2, c3 = st.columns(3)
    page_range = c1.text_input("PDF pages to read (e.g. 1-3, 7; empty = all)", key="opt_pages")
    pdf_dpi = c2.slider("PDF render resolution (dpi)", 200, 400, 300, 50, key="opt_dpi")
    use_pdf_text = c3.checkbox("Use the PDF's own text if it has any", value=True, key="opt_pdftext")

    if st.button("Run OCR", type="primary", disabled=not files or not tess["ok"], key="btn_ocr"):
        settings = ocr_engine.OcrSettings(
            lang=LANG_MODES[lang_label], psm=int(psm), grayscale=grayscale, sharpen=sharpen,
            binarize=binarize, rotate=int(rotate), pdf_dpi=int(pdf_dpi),
            use_pdf_text=use_pdf_text, page_range=page_range)
        try:
            ocr_engine.check_languages(settings.lang, tess["languages"])
            collected = []
            with st.spinner("Reading the pages with Tesseract... this can take a while for large photos."):
                for f in files:
                    collected += ocr_engine.extract_pages(f.name, f.getvalue(), settings)
        except (ocr_engine.OcrError, ValueError) as exc:
            st.error(str(exc))
        else:
            clear_ocr_state()
            st.session_state["ocr_pages"] = [
                {"file": p.file_name, "page": p.page_no, "text": p.text, "source": p.source,
                 "thumb": p.thumbnail_png} for p in collected]
            for i, p in enumerate(collected):
                st.session_state[f"ocrtext_{i}"] = p.text
            st.rerun()

    pages = st.session_state["ocr_pages"]
    if pages:
        st.markdown(f"**{len(pages)} page(s) read.** Check the text, say what each page is, "
                    "then copy it into the form.")
        for i, page in enumerate(pages):
            with st.expander(f"{page['file']} - page {page['page']} ({page['source']})",
                             expanded=len(pages) <= 4):
                left, right = st.columns([1, 2])
                left.image(page["thumb"])
                right.selectbox("Use this page as", ROLES, key=f"ocrrole_{i}")
                right.text_area("Extracted text (you can correct it here)", key=f"ocrtext_{i}",
                                height=260)
        c1, c2 = st.columns(2)
        c1.checkbox("Tidy line breaks (join lines of the same paragraph)", value=True, key="opt_clean")
        c2.checkbox("Join words split by a hyphen at the end of a line", value=True, key="opt_hyphen")
        st.button("Copy selected text into the form below", on_click=apply_ocr_to_form,
                  key="btn_apply")
        st.caption("This replaces the abstract text currently in the form for the language(s) filled.")
        if "apply_msg" in st.session_state:
            st.info(st.session_state.pop("apply_msg"))

    # ---- Step 2: verify and save
    st.subheader("Step 2 - Verify against the printed report and save")
    st.text_input("Tajuk projek (type it exactly as printed)", key="f_tajuk")
    c1, c2 = st.columns([2, 1])
    c1.selectbox("Kategori", CAT_IDS, index=None, format_func=CAT_NAME.get,
                 placeholder="Choose one of the four categories", key="f_kategori")
    c2.number_input("Tahun (leave empty if not shown)", min_value=1900, max_value=2100, step=1,
                    value=None, format="%d", key="f_tahun")
    st.text_area("Abstrak (Bahasa Malaysia)", height=220, key="f_bm")
    st.caption(f"{text_utils.word_count(st.session_state['f_bm'])} words")
    st.text_area("Abstract (English)", height=220, key="f_bi")
    st.caption(f"{text_utils.word_count(st.session_state['f_bi'])} words")

    title = st.session_state["f_tajuk"].strip()
    bm, bi = st.session_state["f_bm"].strip(), st.session_state["f_bi"].strip()
    blocking, near = False, []
    if title or bm or bi:
        with db() as conn:
            dups = records.find_duplicates(conn, title, bm, bi)
        blocking = show_duplicates(dups)
        near = dups["near_title"]
        for d, ratio in near:
            st.warning(f"Very similar title to #{d['id_rekod_psm']}: {d['tajuk']} ({ratio:.0%} match)")
        if near and not blocking:
            st.checkbox("These are different projects - save anyway", key="f_near_ok")

    st.checkbox("I have checked every field above against the printed report", key="f_verified")
    only_one = not (bm and bi)
    if only_one:
        st.checkbox("This report really has only one abstract - allow saving with one language",
                    key="f_one_ok")

    problems = []
    if not title:
        problems.append("enter the title")
    if st.session_state["f_kategori"] is None:
        problems.append("choose a category")
    if not (bm or bi):
        problems.append("enter at least one abstract")
    elif only_one and not st.session_state["f_one_ok"]:
        problems.append("enter both abstracts (or tick the one-abstract box)")
    if blocking:
        problems.append("remove the duplicate")
    if near and not st.session_state["f_near_ok"]:
        problems.append("confirm that the similar title is a different project")
    if not st.session_state["f_verified"]:
        problems.append("tick the verification box")
    if admin_id is None:
        problems.append("create an administrator account")
    if problems:
        st.caption("Before saving: " + "; ".join(problems) + ".")

    if st.button("Save verified record", type="primary", disabled=bool(problems), key="btn_save"):
        try:
            with db() as conn:
                new_id = records.add_record(
                    conn, admin_id, st.session_state["f_kategori"], title, bm, bi,
                    st.session_state["f_tahun"])
        except records.DuplicateRecordError:
            st.error("A duplicate was detected, nothing was saved.")
        except (ValueError, sqlite3.Error) as exc:
            st.error(f"Not saved: {exc}")
        else:
            st.session_state["flash"] = f"Saved record #{new_id}: {title}"
            st.session_state["_reset_form"] = True
            st.session_state["uploader_nonce"] += 1
            clear_ocr_state()
            st.rerun()

# ================================================== 2. BROWSE / SEARCH / EDIT
elif nav == NAV_BROWSE:
    st.header("Browse, search and edit saved records")
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))
    c1, c2, c3 = st.columns([3, 2, 1])
    query = c1.text_input("Search title and abstracts (all words must match)", key="s_query")
    cat_filter = c2.selectbox("Category", [None] + CAT_IDS, key="s_cat",
                              format_func=lambda i: "All categories" if i is None else CAT_NAME[i])
    with db() as conn:
        years = records.list_years(conn)
    year_filter = c3.selectbox("Year", [None] + years, key="s_year",
                               format_func=lambda y: "All" if y is None else str(y))
    with db() as conn:
        found = records.search_records(conn, query, cat_filter, year_filter)
    st.caption(f"{len(found)} record(s) shown, {total_saved} saved in total.")

    if not found:
        st.info("No records match. Add records on page 1." if total_saved == 0
                else "No records match this search.")
    else:
        st.dataframe(pd.DataFrame([{
            "ID": r["id_rekod_psm"], "Tajuk": r["tajuk"], "Kategori": r["kategori"],
            "Tahun": r["tahun"], "BM words": text_utils.word_count(r["abstrak_bm"]),
            "BI words": text_utils.word_count(r["abstrak_bi"])} for r in found]),
            hide_index=True)
        by_id = {r["id_rekod_psm"]: r for r in found}
        rid = st.selectbox("Open a record to view or edit", list(by_id), key="e_pick",
                           format_func=lambda i: f"#{i} - {by_id[i]['tajuk'][:90]}")
        rec = by_id[rid]
        st.subheader(f"Record #{rid}")
        st.caption(f"Saved under administrator {rec['admin_nama']} ({rec['no_staf']}).  "
                   "Deleting records is not possible in this tool, to protect your dataset.")
        k = f"e_{rid}_"
        st.text_input("Tajuk projek", value=rec["tajuk"], key=k + "tajuk")
        c1, c2 = st.columns([2, 1])
        c1.selectbox("Kategori", CAT_IDS, index=CAT_IDS.index(rec["id_kategori"]),
                     format_func=CAT_NAME.get, key=k + "kat")
        c2.number_input("Tahun (empty = unknown)", min_value=1900, max_value=2100, step=1,
                        value=rec["tahun"], format="%d", key=k + "tahun")
        st.text_area("Abstrak (Bahasa Malaysia)", value=rec["abstrak_bm"] or "", height=220, key=k + "bm")
        st.text_area("Abstract (English)", value=rec["abstrak_bi"] or "", height=220, key=k + "bi")

        new_title = st.session_state[k + "tajuk"].strip()
        new_bm, new_bi = st.session_state[k + "bm"].strip(), st.session_state[k + "bi"].strip()
        with db() as conn:
            dups = records.find_duplicates(conn, new_title, new_bm, new_bi, exclude_id=rid)
        blocking = show_duplicates(dups)
        for d, ratio in dups["near_title"]:
            st.warning(f"Very similar title to #{d['id_rekod_psm']}: {d['tajuk']} ({ratio:.0%} match)")
        st.checkbox("I have checked these changes against the printed report", key=k + "ok")
        edit_problems = []
        if not new_title:
            edit_problems.append("the title cannot be empty")
        if not (new_bm or new_bi):
            edit_problems.append("keep at least one abstract")
        if blocking:
            edit_problems.append("remove the duplicate")
        if not st.session_state[k + "ok"]:
            edit_problems.append("tick the verification box")
        if edit_problems:
            st.caption("Before saving: " + "; ".join(edit_problems) + ".")
        if st.button("Save changes", type="primary", disabled=bool(edit_problems), key="btn_update"):
            try:
                with db() as conn:
                    records.update_record(conn, rid, st.session_state[k + "kat"], new_title,
                                          new_bm, new_bi, st.session_state[k + "tahun"])
            except (ValueError, LookupError, sqlite3.Error) as exc:
                st.error(f"Not saved: {exc}")
            else:
                st.success(f"Record #{rid} updated.")

# ===================================================== 3. EXPORT AND BACKUP
elif nav == NAV_EXPORT:
    st.header("Export CSV and database backup")
    st.subheader("CSV export")
    include_ids = st.checkbox("Include the ID columns", value=True, key="csv_ids")
    if st.button("Create CSV file", key="btn_csv", disabled=total_saved == 0):
        get_export_dir().mkdir(parents=True, exist_ok=True)
        out = get_export_dir() / f"psm_dataset_{datetime.now():%Y%m%d_%H%M%S}.csv"
        with db() as conn:
            n = records.export_records_csv(conn, out, include_ids)
        st.session_state["last_csv"] = str(out)
        st.success(f"{n} record(s) saved to {out}")
    if total_saved == 0:
        st.info("There are no records to export yet.")
    last_csv = st.session_state.get("last_csv")
    if last_csv and Path(last_csv).exists():
        st.download_button("Download " + Path(last_csv).name, Path(last_csv).read_bytes(),
                           file_name=Path(last_csv).name, mime="text/csv", key="dl_csv")
        st.caption("Open in Excel via Data > From Text/CSV, or double-click: the file is UTF-8 with BOM.")

    st.subheader("Database backup")
    st.caption(f"Backups are saved in {get_backup_dir()}. A daily automatic backup is also made "
               "when you open the tool and the database contains records.")
    if st.button("Create backup now", type="primary", key="btn_backup"):
        try:
            made = backup.backup_database(DB_PATH, get_backup_dir(), label="manual")
        except Exception as exc:
            st.error(f"Backup failed: {exc}")
        else:
            st.session_state["last_backup"] = str(made)
            st.success(f"Backup created and verified: {made.name}")
    last_backup = st.session_state.get("last_backup")
    if last_backup and Path(last_backup).exists():
        st.download_button("Download " + Path(last_backup).name, Path(last_backup).read_bytes(),
                           file_name=Path(last_backup).name, mime="application/octet-stream",
                           key="dl_backup")
    existing = backup.list_backups(get_backup_dir())
    if existing:
        st.dataframe(pd.DataFrame([{k_: v for k_, v in b.items() if k_ != "path"} for b in existing]),
                     hide_index=True)
    st.caption("To restore a backup: close this tool and run "
               "`python scripts/restore_backup.py` (it lists the backups and asks for confirmation).")

# ============================================================ 4. DATABASE CHECK
else:
    st.header("Database check")
    st.write(f"Database file: `{DB_PATH}`")
    with db() as conn:
        fk_on = conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        schema_problems = integrity.verify_schema(conn)
        data_problems = integrity.check_integrity(conn)
        counts = integrity.table_counts(conn)
    st.write(f"SQLite {sqlite3.sqlite_version} - foreign keys enforced: **{'yes' if fk_on else 'NO'}**")
    st.dataframe(pd.DataFrame({"Table": list(counts), "Rows": list(counts.values())}), hide_index=True)
    if not schema_problems:
        st.success("Schema matches the ERD (columns, primary keys, foreign keys, unique keys).")
    for p in schema_problems:
        st.error(p)
    if not data_problems:
        st.success("Integrity check passed (no foreign key violations, every account has one profile, "
                   "every title has one record).")
    for p in data_problems:
        st.error(p)
