"""Sistem Analisis Persamaan Tajuk PSM - final web system (entry point).

Run from the project folder:
    streamlit run app.py
or double-click Run_Web_System.bat.

Uses the same database as the standalone OCR tool (data/psm.db, or the file
named in the PSM_DB_PATH environment variable).  OCR is NOT part of this app.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from web_ui import components


def _page_icon():
    """Browser-tab icon: the logo if assets/logo.* exists, else a book emoji."""
    path = components.find_asset("logo")
    if path and path.suffix.lower() != ".svg":
        try:
            from PIL import Image
            with Image.open(path) as img:
                img.thumbnail((64, 64))
                return img.copy()
        except Exception:
            pass
    return "📘"


st.set_page_config(
    page_title=components.SYSTEM_NAME,
    page_icon=_page_icon(),
    layout="wide",
    initial_sidebar_state="collapsed",
)

from psm_database import db_session
from web_ui import archive, authentication, pages, services, session, similarity

PAGE_RENDERERS = {
    "utama": pages.render_landing,
    "log_masuk": authentication.render_login,
    "daftar": authentication.render_register,
    "lupa": authentication.render_forgot,
    "pelajar_utama": pages.render_student_home,
    "pensyarah_utama": pages.render_lecturer_home,
    "admin_utama": pages.render_admin_home,
    "semakan": similarity.render_form,
    "hasil": similarity.render_results,
    "arkib": archive.render_archive,
    "tambah": archive.render_add,
}
AUTH_PAGES = ("log_masuk", "daftar", "lupa")


def show_database_problem(status: dict) -> None:
    components.inject_css()
    with st.container(key="psm_root"):
        components.render_header(None, None, show_nav=False)
        with st.container(key="psm_page"):
            components.page_heading("Ralat pangkalan data", "Pangkalan data tidak dapat digunakan")
            if not status["exists"]:
                st.error(f"Fail pangkalan data tidak dijumpai:\n\n{status['path']}")
                st.info("Pastikan fail psm.db berada dalam folder data, atau tetapkan PSM_DB_PATH. "
                        "Sistem ini tidak mencipta pangkalan data kosong secara automatik supaya "
                        "data sebenar anda tidak tersembunyi.")
            elif status.get("needs_migration"):
                st.error("Pangkalan data perlu dinaik taraf untuk peranan Pensyarah.")
                st.info("Tutup sistem ini dan alat OCR, kemudian jalankan sekali dalam terminal VS Code:\n\n"
                        "`python scripts\\migrate_add_pensyarah.py`\n\n"
                        "Skrip ini membuat salinan sandaran dahulu dan tidak memadam sebarang rekod.")
            else:
                st.error("Struktur pangkalan data tidak lengkap. Jadual yang tiada: "
                         + ", ".join(status["missing_tables"]))
        components.render_footer()


def main() -> None:
    session.init()
    status = services.database_status()
    if not status["ok"]:
        show_database_problem(status)
        return
    with db_session() as conn:
        user = session.current_user(conn)
        page = session.resolve_page(user)
        components.inject_css(auth_page=page in AUTH_PAGES)
        with st.container(key="psm_root"):
            components.render_header(user, page)
            if user:
                components.render_user_bar(user)
            PAGE_RENDERERS[page](conn, user)
            components.render_footer()


main()
