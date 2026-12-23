"""Pentadbir pages: Pengurusan Arkib PSM (search, view, edit, delete) and
Tambah Rekod PSM.

All writes reuse psm_database/records.py (TAJUK + REKOD_PSM in one
transaction, duplicate checks, foreign keys). Every write callback checks
again, from the database, that the logged-in account is a Pentadbir.

Dataset protection:
  * one automatic backup per day before the first add/edit of the day;
  * a dedicated, verified backup before EVERY deletion (the deletion is
    cancelled if the backup fails).
The similarity engine notices every change automatically before the next
analysis (no "train" button needed).
"""
import streamlit as st

from psm_database import backup, db_session, records
from psm_database.config import get_backup_dir, get_db_path

from . import components as ui
from . import services, session
from .archive_browse import ALL

PAGE_SIZE = 20
ABSTRACT_MIN_CHARS = 50
ABSTRACT_MAX_CHARS = 20000
TITLE_MAX_CHARS = 300
ADD_KEYS = ("a_tajuk", "a_kategori", "a_tahun", "a_bm", "a_near_ok")
FILTER_KEYS = ("f_cari", "f_kategori", "f_tahun", "f_halaman")


class NotAuthorised(Exception):
    pass


def _admin(conn):
    user = services.load_account(conn, st.session_state.get("id_akaun"))
    if not user or user["peranan"] != services.ROLE_ADMIN:
        raise NotAuthorised()
    return user


def _set_action(mode, record_id=None) -> None:
    st.session_state["arkib_aksi"] = (mode, record_id) if mode else None
    st.session_state.pop("record_errors", None)
    st.session_state.pop("record_warnings", None)


def _check_record(conn, tajuk, bm, abstrak_bi, near_ok, exclude_id=None) -> bool:
    """Validate a record before saving. Stores messages and returns True if OK."""
    errors, warnings = [], []
    tajuk = " ".join((tajuk or "").split())
    bm = (bm or "").strip()
    if not tajuk:
        errors.append("Tajuk PSM wajib diisi.")
    elif len(tajuk) > TITLE_MAX_CHARS:
        errors.append(f"Tajuk PSM tidak boleh melebihi {TITLE_MAX_CHARS} aksara.")
    if not bm:
        errors.append("Abstrak Bahasa Melayu wajib diisi (fasa ini menggunakan abstrak Bahasa Melayu).")
    elif len(bm) < ABSTRACT_MIN_CHARS:
        errors.append(f"Abstrak Bahasa Melayu terlalu pendek (sekurang-kurangnya {ABSTRACT_MIN_CHARS} aksara).")
    elif len(bm) > ABSTRACT_MAX_CHARS:
        errors.append(f"Abstrak Bahasa Melayu tidak boleh melebihi {ABSTRACT_MAX_CHARS} aksara.")
    if not errors:
        dups = records.find_duplicates(conn, tajuk, bm, abstrak_bi, exclude_id=exclude_id)
        for d in dups["exact_title"]:
            errors.append(f"Tajuk ini sudah wujud dalam arkib (ID {d['id_rekod_psm']}: {d['tajuk']}).")
        for d in dups["same_abstract_bm"]:
            errors.append(f"Abstrak Bahasa Melayu ini sama dengan rekod ID {d['id_rekod_psm']}: {d['tajuk']}.")
        if dups["near_title"] and not near_ok:
            for d, ratio in dups["near_title"]:
                warnings.append(f"Tajuk hampir sama ({ratio:.0%}) dengan rekod ID {d['id_rekod_psm']}: {d['tajuk']}")
    st.session_state["record_errors"] = errors
    st.session_state["record_warnings"] = warnings
    return not errors and not warnings


def _year(value):
    return None if value in (None, "") else int(value)


# ------------------------------------------------------------- callbacks
def _save_new() -> None:
    v = {k: st.session_state.get(k) for k in ADD_KEYS}
    try:
        with db_session() as conn:
            admin = _admin(conn)
            if v["a_kategori"] is None:
                st.session_state["record_errors"] = ["Sila pilih kategori."]
                st.session_state["record_warnings"] = []
                return
            if not _check_record(conn, v["a_tajuk"], v["a_bm"], None, v["a_near_ok"]):
                return
            backup.auto_daily_backup(get_db_path(), get_backup_dir())
            new_id = records.add_record(conn, admin["id_pentadbir"], v["a_kategori"], v["a_tajuk"],
                                        abstrak_bm=v["a_bm"], abstrak_bi=None, tahun=_year(v["a_tahun"]))
    except NotAuthorised:
        session.logout("Akses tidak dibenarkan. Sila log masuk sebagai pentadbir.", "error")
        return
    except ValueError as exc:
        st.session_state["record_errors"] = [str(exc)]
        return
    st.session_state["a_tajuk"] = ""
    st.session_state["a_kategori"] = None
    st.session_state["a_tahun"] = None
    st.session_state["a_bm"] = ""
    st.session_state["a_near_ok"] = False
    session.flash("success", f"Rekod PSM berjaya disimpan (ID {new_id}). Analisis persamaan akan "
                             "menggunakan rekod ini secara automatik.")


def _save_edit(record_id) -> None:
    k = lambda name: f"e_{name}_{record_id}"
    try:
        with db_session() as conn:
            _admin(conn)
            current = records.get_record(conn, record_id)
            if current is None:
                _set_action(None)
                session.flash("warning", "Rekod tidak lagi wujud.")
                return
            tajuk, bm = st.session_state.get(k("tajuk")), st.session_state.get(k("bm"))
            kategori = st.session_state.get(k("kategori"))
            if not _check_record(conn, tajuk, bm, current["abstrak_bi"],
                                 st.session_state.get(k("near")), exclude_id=record_id):
                return
            backup.auto_daily_backup(get_db_path(), get_backup_dir())
            # The English abstract is kept exactly as it is (Malay-only phase).
            records.update_record(conn, record_id, kategori, tajuk, abstrak_bm=bm,
                                  abstrak_bi=current["abstrak_bi"], tahun=_year(st.session_state.get(k("tahun"))))
    except NotAuthorised:
        session.logout("Akses tidak dibenarkan. Sila log masuk sebagai pentadbir.", "error")
        return
    except ValueError as exc:
        st.session_state["record_errors"] = [str(exc)]
        return
    for name in ("tajuk", "kategori", "tahun", "bm", "near"):
        st.session_state.pop(k(name), None)
    _set_action("lihat", record_id)
    session.flash("success", "Perubahan rekod berjaya disimpan.")


def _delete(record_id) -> None:
    if not st.session_state.get(f"padam_ok_{record_id}"):
        st.session_state["record_errors"] = ["Sila tandakan kotak pengesahan sebelum memadam rekod."]
        return
    try:
        with db_session() as conn:
            _admin(conn)
            current = records.get_record(conn, record_id)
            if current is None:
                _set_action(None)
                return
            try:
                saved = backup.backup_database(get_db_path(), get_backup_dir(), label="sebelum_padam")
            except Exception as exc:
                st.session_state["record_errors"] = [
                    f"Rekod TIDAK dipadam kerana salinan sandaran gagal dibuat: {exc}"]
                return
            records.delete_record(conn, record_id)
    except NotAuthorised:
        session.logout("Akses tidak dibenarkan. Sila log masuk sebagai pentadbir.", "error")
        return
    _set_action(None)
    session.flash("success", f"Rekod \"{current['tajuk']}\" telah dipadam. Salinan sandaran sebelum "
                             f"pemadaman: {saved.name}")


def _reset_filters() -> None:
    st.session_state["f_cari"] = ""
    st.session_state["f_kategori"] = ALL
    st.session_state["f_tahun"] = ALL
    st.session_state["f_halaman"] = 1


# ---------------------------------------------------------------- parts
def _messages() -> None:
    errors = st.session_state.get("record_errors")
    warnings = st.session_state.get("record_warnings")
    if errors:
        st.error("\n".join(f"- {e}" for e in errors))
    if warnings:
        st.warning("Rekod belum disimpan kerana terdapat tajuk yang hampir sama:\n\n"
                   + "\n".join(f"- {w}" for w in warnings)
                   + "\n\nJika rekod ini memang berbeza, tandakan kotak \"Teruskan walaupun tajuk hampir "
                     "sama\" dan simpan sekali lagi.")


def _record_header(rec) -> str:
    year = rec["tahun"] if rec["tahun"] is not None else "Tidak diketahui"
    return (f'<div class="psm-abs-title">{ui.esc(rec["tajuk"])}</div>'
            f'<div class="psm-match-meta"><span class="psm-chip">{ui.esc(rec["kategori"])}</span>'
            f'<span>Tahun: {ui.esc(year)}</span><span>ID rekod: {rec["id_rekod_psm"]}</span>'
            f'<span>Didaftarkan oleh: {ui.esc(rec["admin_nama"])}</span></div>')


def _panel_view(conn, rec) -> None:
    st.markdown(
        _record_header(rec)
        + f'<div class="psm-abs-label">Abstrak Bahasa Melayu</div>'
          f'<div class="psm-abs-text">{ui.esc(rec["abstrak_bm"] or "Abstrak Bahasa Melayu belum tersedia.")}</div>'
          f'<div class="psm-abs-label">Abstrak Bahasa Inggeris</div>'
          f'<div class="psm-abs-text">{ui.esc(rec["abstrak_bi"] or "Abstrak Bahasa Inggeris belum tersedia.")}</div>',
        unsafe_allow_html=True)
    c1, c2, _ = st.columns([1, 1, 3])
    c1.button("Sunting", key="panel_sunting", icon=":material/edit:", on_click=_set_action,
              args=("sunting", rec["id_rekod_psm"]), **ui.FULL_WIDTH)
    c2.button("Tutup", key="panel_tutup", on_click=_set_action, args=(None,), **ui.FULL_WIDTH)


def _panel_edit(conn, rec, categories) -> None:
    rid = rec["id_rekod_psm"]
    names = {c["id_kategori"]: c["nama"] for c in categories}
    ids = list(names)
    st.markdown(f'<div class="psm-h2">Sunting rekod ID {rid}</div>', unsafe_allow_html=True)
    _messages()
    with st.form(f"edit_form_{rid}", border=False):
        st.text_input("Tajuk PSM", value=rec["tajuk"], key=f"e_tajuk_{rid}", max_chars=TITLE_MAX_CHARS)
        c1, c2 = st.columns(2)
        with c1:
            st.selectbox("Kategori", ids, index=ids.index(rec["id_kategori"]), key=f"e_kategori_{rid}",
                         format_func=lambda i: names[i])
        with c2:
            st.number_input("Tahun", min_value=1900, max_value=2100, step=1, value=rec["tahun"],
                            key=f"e_tahun_{rid}", placeholder="Tidak diketahui")
        st.text_area("Abstrak Bahasa Melayu", value=rec["abstrak_bm"] or "", key=f"e_bm_{rid}",
                     height=260, max_chars=ABSTRACT_MAX_CHARS)
        st.checkbox("Teruskan walaupun tajuk hampir sama dengan rekod lain", key=f"e_near_{rid}")
        st.caption("Abstrak Bahasa Inggeris (jika ada) tidak diubah dalam fasa ini.")
        b1, b2, _ = st.columns([1.2, 1, 2.5])
        with b1:
            st.form_submit_button("Simpan Perubahan", key=f"btn_simpan_edit_{rid}", type="primary",
                                  on_click=_save_edit, args=(rid,), **ui.FULL_WIDTH)
        with b2:
            st.form_submit_button("Batal", key=f"btn_batal_edit_{rid}", on_click=_set_action,
                                  args=("lihat", rid), **ui.FULL_WIDTH)


def _panel_delete(conn, rec) -> None:
    rid = rec["id_rekod_psm"]
    st.markdown('<div class="psm-h2" style="color:#B42318">Padam rekod PSM</div>' + _record_header(rec),
                unsafe_allow_html=True)
    _messages()
    st.warning("Rekod ini akan dipadam secara kekal daripada arkib. Satu salinan sandaran pangkalan "
               "data akan dibuat secara automatik sebelum rekod dipadam.")
    st.checkbox("Saya faham dan ingin memadam rekod ini.", key=f"padam_ok_{rid}")
    c1, c2, _ = st.columns([1, 1, 3])
    c1.button("Padam Rekod", key="btn_padam_sah", icon=":material/delete:", on_click=_delete,
              args=(rid,), **ui.FULL_WIDTH)
    c2.button("Batal", key="btn_padam_batal", on_click=_set_action, args=(None,), **ui.FULL_WIDTH)


def _render_panel(conn, action, categories) -> None:
    mode, rid = action
    rec = records.get_record(conn, rid)
    with st.container(key="arkib_panel"):
        if mode == "lihat":
            _panel_view(conn, rec)
        elif mode == "sunting":
            _panel_edit(conn, rec, categories)
        elif mode == "padam":
            _panel_delete(conn, rec)


# ----------------------------------------------------------------- pages
def render_archive(conn, user) -> None:
    categories = records.list_categories(conn)
    cat_names = {c["id_kategori"]: c["nama"] for c in categories}
    years = records.list_years(conn)
    total = records.count_records(conn)

    with st.container(key="psm_page"):
        ui.show_flash()
        ui.page_heading("Pentadbir", "Pengurusan Arkib PSM",
                        "Cari, lihat, sunting dan padam rekod PSM terdahulu dalam pangkalan data.")

        # keep stored filter values valid (records may have been deleted/edited)
        if st.session_state.get("f_kategori", ALL) not in [ALL] + list(cat_names):
            st.session_state["f_kategori"] = ALL
        if st.session_state.get("f_tahun", ALL) not in [ALL] + years:
            st.session_state["f_tahun"] = ALL

        with st.container(key="arkib_filters"):
            c1, c2, c3, c4 = st.columns([3, 1.6, 1.2, 1], vertical_alignment="bottom")
            with c1:
                query = st.text_input("Carian", key="f_cari", placeholder="Cari tajuk atau abstrak")
            with c2:
                kat = st.selectbox("Kategori", [ALL] + list(cat_names), key="f_kategori",
                                   format_func=lambda i: "Semua kategori" if i == ALL else cat_names[i])
            with c3:
                tahun = st.selectbox("Tahun", [ALL] + years, key="f_tahun",
                                     format_func=lambda y: "Semua tahun" if y == ALL else str(y))
            with c4:
                st.button("Set Semula", key="btn_reset", on_click=_reset_filters, **ui.FULL_WIDTH)

        rows = records.search_records(conn, query or "", None if kat == ALL else kat,
                                      None if tahun == ALL else tahun)
        pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)

        t1, t2, t3 = st.columns([3, 1.3, 1.3], vertical_alignment="center")
        t1.markdown(f'<div class="psm-muted">Memaparkan <b>{len(rows)}</b> daripada <b>{total}</b> rekod PSM.</div>',
                    unsafe_allow_html=True)
        t2.button("Tambah Rekod PSM", key="btn_ke_tambah", type="primary", icon=":material/add:",
                  on_click=session.go, args=("tambah",), **ui.FULL_WIDTH)
        t3.download_button("Muat Turun CSV", data=records.records_to_csv_bytes(conn),
                           file_name="arkib_psm.csv", mime="text/csv", key="btn_csv", **ui.FULL_WIDTH)

        if not rows:
            st.info("Tiada rekod sepadan dengan carian." if total else "Tiada rekod PSM dalam arkib.")
            return

        page_no = 1
        if pages > 1:
            if not 1 <= int(st.session_state.get("f_halaman") or 1) <= pages:
                st.session_state["f_halaman"] = 1
            page_no = st.number_input(f"Halaman (1 hingga {pages})", min_value=1, max_value=pages,
                                      step=1, key="f_halaman")
        start = (page_no - 1) * PAGE_SIZE
        visible = rows[start:start + PAGE_SIZE]

        # The Lihat / Sunting / Padam panel opens directly under its row. If that
        # record is not in the current list (e.g. after a search), it opens here.
        action = st.session_state.get("arkib_aksi")
        if action and records.get_record(conn, action[1]) is None:
            st.session_state["arkib_aksi"] = action = None
        if action and action[1] not in {r["id_rekod_psm"] for r in visible}:
            _render_panel(conn, action, categories)

        with st.container(key="arkib_table"):
            with st.container(key="row_head"):
                h = st.columns([0.5, 5, 1.7, 0.8, 2.9])
                for col, label in zip(h, ["Bil.", "Tajuk PSM", "Kategori", "Tahun", "Tindakan"]):
                    col.markdown(f'<div class="psm-th">{label}</div>', unsafe_allow_html=True)
            for i, r in enumerate(visible, start=start + 1):
                rid = r["id_rekod_psm"]
                with st.container(key=f"row_{rid}"):
                    c = st.columns([0.5, 5, 1.7, 0.8, 2.9], vertical_alignment="center")
                    c[0].markdown(f'<div class="psm-td">{i}</div>', unsafe_allow_html=True)
                    c[1].markdown(f'<div class="psm-td psm-td-title">{ui.esc(r["tajuk"])}</div>',
                                  unsafe_allow_html=True)
                    c[2].markdown(f'<span class="psm-chip">{ui.esc(r["kategori"])}</span>', unsafe_allow_html=True)
                    c[3].markdown(f'<div class="psm-td">{ui.esc(r["tahun"] if r["tahun"] is not None else "-")}</div>',
                                  unsafe_allow_html=True)
                    with c[4]:
                        b1, b2, b3 = st.columns(3)
                        b1.button("Lihat", key=f"lihat_{rid}", on_click=_set_action, args=("lihat", rid))
                        b2.button("Sunting", key=f"sunting_{rid}", on_click=_set_action, args=("sunting", rid))
                        b3.button("Padam", key=f"padam_{rid}", on_click=_set_action, args=("padam", rid))
                if action and action[1] == rid:
                    _render_panel(conn, action, categories)


def render_add(conn, user) -> None:
    from . import add_methods

    categories = records.list_categories(conn)
    names = {c["id_kategori"]: c["nama"] for c in categories}
    with st.container(key="psm_page"):
        ui.show_flash()
        ui.page_heading("Pentadbir", "Tambah Rekod PSM",
                        "Masukkan rekod PSM terdahulu yang sebenar. Rekod disimpan atas nama anda.")
        with st.container(key="tambah_kaedah_box"):
            mode = st.radio("Cara menambah rekod", add_methods.MODES, key="tambah_kaedah",
                            horizontal=True, label_visibility="collapsed")
        if mode == add_methods.MODE_OCR:
            with st.container(key="psm_form_card"):
                add_methods.render_ocr(conn, user)
            return
        if mode == add_methods.MODE_CSV:
            with st.container(key="psm_form_card"):
                add_methods.render_csv_import(conn, user)
            return

        _messages()
        with st.container(key="psm_form_card"):
            with st.form("add_form", border=False):
                st.text_input("Tajuk PSM", key="a_tajuk", max_chars=TITLE_MAX_CHARS,
                              placeholder="Tajuk projek seperti dalam laporan PSM")
                c1, c2 = st.columns(2)
                with c1:
                    st.selectbox("Kategori", list(names), key="a_kategori", index=None,
                                 format_func=lambda i: names[i], placeholder="Pilih kategori")
                with c2:
                    st.number_input("Tahun", min_value=1900, max_value=2100, step=1, value=None,
                                    key="a_tahun", placeholder="Kosongkan jika tidak diketahui")
                st.text_area("Abstrak Bahasa Melayu", key="a_bm", height=260, max_chars=ABSTRACT_MAX_CHARS,
                             placeholder="Salin abstrak Bahasa Melayu daripada laporan PSM.")
                st.checkbox("Teruskan walaupun tajuk hampir sama dengan rekod lain", key="a_near_ok")
                b1, b2, _ = st.columns([1.2, 1, 2.5])
                with b1:
                    st.form_submit_button("Simpan Rekod", key="btn_simpan_rekod", type="primary",
                                          on_click=_save_new, **ui.FULL_WIDTH)
                with b2:
                    st.form_submit_button("Batal", key="btn_batal_tambah", on_click=session.go,
                                          args=("arkib",), **ui.FULL_WIDTH)
