"""Session state: who is logged in, which page is shown, one-time messages.

Only the account ID is kept in the session.  The account is reloaded from the
database on every page load (services.load_account), so the role always comes
from the database and a deleted account is logged out immediately.

Log Keluar clears the WHOLE session, so nothing a user typed (including the
similarity-check proposal and its results) survives logout.
"""
import streamlit as st

from . import services

PUBLIC_PAGES = ("utama", "log_masuk", "daftar", "lupa")
ROLE_PAGES = {
    services.ROLE_STUDENT: ("pelajar_utama", "semakan", "hasil"),
    services.ROLE_LECTURER: ("pensyarah_utama",),
    services.ROLE_ADMIN: ("admin_utama", "arkib", "tambah", "semakan", "hasil"),
}
HOME_PAGE = {None: "utama", services.ROLE_STUDENT: "pelajar_utama",
             services.ROLE_LECTURER: "pensyarah_utama", services.ROLE_ADMIN: "admin_utama"}



def init() -> None:
    st.session_state.setdefault("page", "utama")
    st.session_state.setdefault("id_akaun", None)


def go(page: str) -> None:
    """Button callback: change page (access is checked again in resolve_page)."""
    st.session_state["page"] = page
    for key in ("login_error", "reg_errors", "reset_errors", "proposal_errors", "analysis_error",
                "record_errors", "record_warnings"):
        st.session_state.pop(key, None)


def flash(kind: str, message: str) -> None:
    st.session_state["_flash"] = (kind, message)


def pop_flash():
    return st.session_state.pop("_flash", None)


def login(user: dict) -> None:
    for key in [k for k in st.session_state.keys() if k not in ("id_akaun", "page")]:
        del st.session_state[key]
    st.session_state["id_akaun"] = user["id_akaun"]
    st.session_state["page"] = HOME_PAGE[user["peranan"]]


def logout(message: str = "Anda telah log keluar daripada sistem.", kind: str = "success") -> None:
    st.session_state.clear()
    st.session_state["page"] = "log_masuk"
    st.session_state["id_akaun"] = None
    flash(kind, message)


def current_user(conn):
    """The logged-in account freshly read from the database, or None."""
    id_akaun = st.session_state.get("id_akaun")
    if not id_akaun:
        return None
    user = services.load_account(conn, id_akaun)
    if user is None:
        logout("Sesi anda telah tamat. Sila log masuk semula.", "warning")
    return user


def resolve_page(user) -> str:
    """Return the page to show, redirecting if the user may not open it.

    This is the access control for the whole app: a student can never reach a
    Pentadbir page, and nobody reaches a dashboard without logging in.
    """
    role = user["peranan"] if user else None
    allowed = ROLE_PAGES.get(role, PUBLIC_PAGES)
    page = st.session_state.get("page")
    if page not in allowed:
        page = HOME_PAGE.get(role, "utama")
        st.session_state["page"] = page
    return page
