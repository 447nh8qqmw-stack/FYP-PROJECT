"""Shared interface pieces: CSS, header, user bar, footer, cards and images.

Images you can add yourself (any of .png .jpg .jpeg .webp .svg):
    assets/logo.<ext>         university logo, shown in the header and on the
                              Log Masuk / Daftar card
    assets/background.<ext>   photo behind the Log Masuk / Daftar form
Until they exist, a neutral "PSM" mark and a soft-blue background are shown.
"""
import base64
import html
import io
from datetime import date
from pathlib import Path

import streamlit as st

from psm_database.config import PROJECT_ROOT

from . import session
from .styles import BASE_CSS, auth_background_css

ASSETS_DIR = PROJECT_ROOT / "assets"
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".svg")
SYSTEM_NAME = "Sistem Analisis Persamaan Tajuk PSM"
SYSTEM_SUB = "Jabatan Sains Komputer · Universiti Pertahanan Nasional Malaysia"
DISCLAIMER = ("Skor persamaan menunjukkan tahap persamaan tajuk dan kandungan projek berdasarkan "
              "analisis teks. Skor ini bukan peratus plagiarisme dan tidak menentukan kelulusan "
              "cadangan PSM.")

# (page id, label, icon) for each role.  None = not logged in.
NAV_ITEMS = {
    None: [("utama", "Utama", ":material/home:"),
           ("log_masuk", "Log Masuk", None),
           ("daftar", "Daftar", None)],
    "Pelajar": [("pelajar_utama", "Halaman Utama", ":material/home:"),
                ("semakan", "Semakan Persamaan", None)],
    "Pensyarah": [("pensyarah_utama", "Arkib PSM", ":material/home:")],
    "Pentadbir": [("admin_utama", "Halaman Utama", ":material/home:"),
                  ("arkib", "Pengurusan Arkib PSM", None),
                  ("tambah", "Tambah Rekod PSM", None),
                  ("semakan", "Semakan Persamaan", None)],
}


def _full_width_kwargs() -> dict:
    """Full-width buttons on old and new Streamlit versions.

    Newer Streamlit uses width="stretch"; older versions use
    use_container_width=True (which newer versions are removing).
    """
    import inspect
    try:
        if "width" in inspect.signature(st.button).parameters:
            return {"width": "stretch"}
    except (TypeError, ValueError):
        pass
    return {"use_container_width": True}


FULL_WIDTH = _full_width_kwargs()


def esc(value) -> str:
    """HTML-escape anything that comes from the database or the user."""
    return html.escape("" if value is None else str(value))


# ----------------------------------------------------------------- images
def find_asset(stem: str):
    for ext in IMAGE_EXTENSIONS:
        path = ASSETS_DIR / f"{stem}{ext}"
        if path.is_file():
            return path
    return None


@st.cache_data(show_spinner=False, max_entries=8)
def _image_data_uri(path_str: str, modified: float, max_size: int, as_jpeg: bool) -> str:
    """Read an image once (re-read when the file changes) as a data URI.

    Large photos are scaled down so every page load stays fast.
    """
    path = Path(path_str)
    if path.suffix.lower() == ".svg":
        return "data:image/svg+xml;base64," + base64.b64encode(path.read_bytes()).decode()
    try:
        from PIL import Image
        with Image.open(path) as img:
            img.thumbnail((max_size, max_size))
            buffer = io.BytesIO()
            if as_jpeg:
                img.convert("RGB").save(buffer, "JPEG", quality=82)
                mime = "image/jpeg"
            else:
                img.save(buffer, "PNG")
                mime = "image/png"
        data = buffer.getvalue()
    except Exception:  # unreadable by Pillow: send the file as it is
        data = path.read_bytes()
        mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def logo_uri():
    path = find_asset("logo")
    return _image_data_uri(str(path), path.stat().st_mtime, 400, False) if path else None


def background_uri():
    path = find_asset("background")
    return _image_data_uri(str(path), path.stat().st_mtime, 1920, True) if path else None


def logo_html(css_class="psm-logo") -> str:
    uri = logo_uri()
    if uri:
        return f'<img class="{css_class}" src="{uri}" alt="Logo universiti">'
    return '<div class="psm-logo-ph" title="Letakkan logo di assets/logo.png">PSM</div>'


# -------------------------------------------------------------------- CSS
def inject_css(auth_page: bool = False) -> None:
    css = BASE_CSS
    if auth_page:
        css += auth_background_css(background_uri())
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


# ----------------------------------------------------------------- header
def render_header(user, current_page, show_nav: bool = True) -> None:
    role = user["peranan"] if user else None
    with st.container(key="psm_header"):
        brand_col, nav_col = st.columns([4, 8], vertical_alignment="center")
        with brand_col:
            st.markdown(
                f'<div class="psm-brand">{logo_html()}<div class="psm-brand-divider"></div>'
                f'<div class="psm-brand-text"><span class="psm-brand-title">{esc(SYSTEM_NAME)}</span>'
                f'<span class="psm-brand-sub">{esc(SYSTEM_SUB)}</span></div></div>',
                unsafe_allow_html=True,
            )
        if not show_nav:
            return
        with nav_col, st.container(key="psm_nav"):
            items = NAV_ITEMS[role]
            columns = st.columns(len(items) + (1 if user else 0))
            active = "semakan" if current_page == "hasil" else current_page
            for col, (page_id, label, icon) in zip(columns, items):
                with col:
                    st.button(label, key=f"nav_{page_id}", icon=icon,
                              type="primary" if page_id == active else "secondary",
                              on_click=session.go, args=(page_id,))
            if user:
                with columns[-1]:
                    st.button("Log Keluar", key="nav_logout", icon=":material/logout:",
                              on_click=session.logout)


def render_user_bar(user) -> None:
    if user["peranan"] == "Pelajar":
        ident = f"No. Matrik: {esc(user.get('no_matrik'))}"
    elif user["peranan"] == "Pensyarah":
        ident = f"No. Staf: {esc(user.get('no_staf'))}"
    else:
        ident = f"No. Staf: {esc(user.get('no_staf'))}"
    st.markdown(
        f'<div class="psm-userbar"><span>Log masuk sebagai <b>{esc(user["nama"])}</b>'
        f'<span class="psm-role">{esc(user["peranan"])}</span></span><span>{ident}</span></div>',
        unsafe_allow_html=True,
    )


def render_footer() -> None:
    st.markdown(
        f'<div class="psm-footer"><span><b>{esc(SYSTEM_NAME)}</b></span>'
        f'<span>© {date.today().year} Jabatan Sains Komputer, '
        f'Universiti Pertahanan Nasional Malaysia</span></div>',
        unsafe_allow_html=True,
    )


# ------------------------------------------------------------ page parts
def page_heading(crumb: str, title: str, lead: str = "") -> None:
    lead_html = f'<p class="psm-lead">{esc(lead)}</p>' if lead else ""
    st.markdown(
        f'<div class="psm-crumb">{esc(crumb)}</div><div class="psm-h1">{esc(title)}</div>{lead_html}',
        unsafe_allow_html=True,
    )


def stat_cards(items) -> None:
    """items: list of (label, value, note)."""
    cards = "".join(
        f'<div class="psm-stat"><div class="psm-stat-label">{esc(label)}</div>'
        f'<div class="psm-stat-value">{esc(value)}</div>'
        f'<div class="psm-stat-note">{esc(note)}</div></div>'
        for label, value, note in items
    )
    st.markdown(f'<div class="psm-stats">{cards}</div>', unsafe_allow_html=True)


def category_bars(categories, total: int, title: str, subtitle: str = "") -> None:
    rows = []
    for c in categories:
        pct = (c["jumlah"] / total * 100) if total else 0
        rows.append(
            f'<div class="psm-bar-row"><div class="psm-bar-head"><span>{esc(c["nama"])}</span>'
            f'<span>{c["jumlah"]} rekod · {pct:.0f}%</span></div>'
            f'<div class="psm-bar-track"><div class="psm-bar-fill" style="width:{pct:.1f}%"></div></div></div>'
        )
    sub = f'<div class="psm-muted">{esc(subtitle)}</div>' if subtitle else ""
    st.markdown(f'<div class="psm-card"><div class="psm-h2">{esc(title)}</div>{sub}{"".join(rows)}</div>',
                unsafe_allow_html=True)


def note(text: str) -> None:
    st.markdown(f'<div class="psm-note">{esc(text)}</div>', unsafe_allow_html=True)


def show_flash() -> None:
    """Show a one-time message (e.g. after registration or logout)."""
    flash = session.pop_flash()
    if not flash:
        return
    kind, message = flash
    {"success": st.success, "info": st.info, "warning": st.warning, "error": st.error}.get(
        kind, st.info)(message)
