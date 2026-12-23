"""Log Masuk, Pendaftaran (Pelajar / Pensyarah) and Lupa Kata Laluan pages.

* Registration creates PELAJAR or PENSYARAH accounts only, decided by the
  e-mail domain (@alfateh.upnm.edu.my = Pelajar, @upnm.edu.my = Pensyarah;
  see services.py). Pentadbir accounts are created with
  python scripts/create_admin.py  (unchanged).
* Log masuk accepts an e-mail, a student matric number or a lecturer staff
  number. The role is read from the database after the password is checked.
* Passwords are hashed by psm_database/security.py (PBKDF2-SHA256).
"""
import streamlit as st

from psm_database import db_session

from . import components as ui
from . import services, session

REG_FIELDS = ("reg_nama", "reg_id", "reg_emel", "reg_kl", "reg_sahkan")
RESET_FIELDS = ("rs_id", "rs_emel", "rs_nama", "rs_kl", "rs_sahkan")


def _card_head(title: str, subtitle: str) -> None:
    uri = ui.logo_uri()
    logo = f'<img src="{uri}" alt="Logo universiti">' if uri else ""
    st.markdown(
        f'<div class="psm-auth-head">{logo}<div class="psm-auth-system">{ui.esc(ui.SYSTEM_NAME)}</div>'
        f'<div class="psm-auth-title">{ui.esc(title)}</div>'
        f'<div class="psm-auth-sub">{ui.esc(subtitle)}</div></div>',
        unsafe_allow_html=True,
    )


# ------------------------------------------------------------- callbacks
def _do_login() -> None:
    """Runs when Log Masuk is pressed (before the page is redrawn)."""
    st.session_state.pop("login_error", None)
    pengenalan = (st.session_state.get("login_emel") or "").strip()
    kata_laluan = st.session_state.get("login_kl") or ""
    st.session_state["login_kl"] = ""          # never keep the password in the form
    if not pengenalan or not kata_laluan:
        st.session_state["login_error"] = "Sila masukkan emel / nombor matrik / nombor staf, dan kata laluan."
        return
    try:
        with db_session() as conn:
            user = services.authenticate(conn, pengenalan, kata_laluan)
    except Exception:
        st.session_state["login_error"] = "Pangkalan data tidak dapat dicapai. Sila cuba sebentar lagi."
        return
    if user is None:
        st.session_state["login_error"] = "Emel / nombor matrik / nombor staf atau kata laluan tidak sah."
        return
    session.login(user)
    session.flash("success", f"Log masuk berjaya. Selamat datang, {user['nama']}.")


def _do_register() -> None:
    st.session_state.pop("reg_errors", None)
    values = {k: st.session_state.get(k) or "" for k in REG_FIELDS}
    st.session_state["reg_kl"] = ""
    st.session_state["reg_sahkan"] = ""
    try:
        with db_session() as conn:
            _, peranan = services.register_by_email(conn, values["reg_nama"], values["reg_id"],
                                                    values["reg_emel"], values["reg_kl"], values["reg_sahkan"])
    except ValueError as exc:
        st.session_state["reg_errors"] = str(exc).split("\n")
        return
    except Exception:
        st.session_state["reg_errors"] = [
            "Pendaftaran tidak dapat disimpan kerana ralat pangkalan data. Sila cuba lagi."]
        return
    for key in REG_FIELDS:
        st.session_state.pop(key, None)
    st.session_state["page"] = "log_masuk"
    st.session_state["login_emel"] = values["reg_id"].strip().upper()   # matric / staff number
    session.flash("success", f"Akaun {peranan} berjaya didaftarkan. Sila log masuk menggunakan "
                             f"{services.ID_LABEL[peranan].lower()} atau emel, dan kata laluan anda.")


def _do_reset() -> None:
    st.session_state.pop("reset_errors", None)
    v = {k: st.session_state.get(k) or "" for k in RESET_FIELDS}
    st.session_state["rs_kl"] = ""
    st.session_state["rs_sahkan"] = ""
    try:
        with db_session() as conn:
            services.reset_own_password(conn, v["rs_id"], v["rs_emel"], v["rs_nama"],
                                        v["rs_kl"], v["rs_sahkan"])
    except ValueError as exc:
        st.session_state["reset_errors"] = str(exc).split("\n")
        return
    except Exception:
        st.session_state["reset_errors"] = ["Kata laluan tidak dapat ditukar kerana ralat pangkalan data."]
        return
    for key in RESET_FIELDS:
        st.session_state.pop(key, None)
    st.session_state["page"] = "log_masuk"
    st.session_state["login_emel"] = v["rs_id"].strip().upper()
    st.session_state.pop("login_error", None)
    session.flash("success", "Kata laluan berjaya ditukar. Sila log masuk menggunakan kata laluan baharu.")


def _show_errors(key: str, heading: str = "") -> None:
    errors = st.session_state.get(key)
    if errors:
        body = "\n".join(f"- {e}" for e in errors) if len(errors) > 1 else errors[0]
        st.error(f"{heading}\n\n{body}" if heading else body)


# ----------------------------------------------------------------- pages
def render_login(conn, user=None) -> None:
    with st.container(key="auth_stage"):
        with st.container(key="auth_card"):
            _card_head("Log Masuk", "Gunakan emel, nombor matrik (pelajar) atau nombor staf (pensyarah).")
            ui.show_flash()
            if st.session_state.get("login_error"):
                st.error(st.session_state["login_error"])
            with st.form("login_form", border=False):
                st.text_input("Emel / Nombor Matrik / Nombor Staf", key="login_emel",
                              placeholder="nama@upnm.edu.my atau nombor matrik / staf",
                              max_chars=254, autocomplete="username")
                st.text_input("Kata Laluan", key="login_kl", type="password",
                              placeholder="Masukkan kata laluan", max_chars=128,
                              autocomplete="current-password")
                st.form_submit_button("Log Masuk", key="btn_login", type="primary",
                                      **ui.FULL_WIDTH, on_click=_do_login)
            st.button("Lupa kata laluan?", key="to_forgot", on_click=session.go, args=("lupa",))
            st.markdown('<hr class="psm-auth-divider"><div class="psm-auth-alt">Belum mempunyai akaun?</div>',
                        unsafe_allow_html=True)
            st.button("Daftar Akaun", key="to_register", **ui.FULL_WIDTH,
                      on_click=session.go, args=("daftar",))
            st.markdown('<div class="psm-auth-note">Akaun pentadbir hanya diwujudkan oleh pihak '
                        'pengurusan sistem.</div>', unsafe_allow_html=True)


def render_register(conn, user=None) -> None:
    with st.container(key="auth_stage"):
        with st.container(key="auth_card"):
            _card_head("Pendaftaran Akaun",
                       "Pelajar: gunakan emel @alfateh.upnm.edu.my dan nombor matrik. "
                       "Pensyarah: gunakan emel @upnm.edu.my dan nombor staf.")
            ui.show_flash()
            _show_errors("reg_errors", "Pendaftaran belum berjaya:")
            with st.form("register_form", border=False):
                st.text_input("Nama Penuh", key="reg_nama", max_chars=100, autocomplete="name",
                              placeholder="Nama penuh")
                st.text_input("Emel UPNM", key="reg_emel", max_chars=254, autocomplete="email",
                              placeholder="nama@alfateh.upnm.edu.my atau nama@upnm.edu.my")
                st.text_input("Nombor Matrik / Nombor Staf", key="reg_id", max_chars=20, autocomplete="off",
                              placeholder="Pelajar: nombor matrik · Pensyarah: nombor staf")
                st.text_input("Kata Laluan", key="reg_kl", type="password", max_chars=128,
                              placeholder=f"Sekurang-kurangnya {services.MIN_PASSWORD_LENGTH} aksara",
                              autocomplete="new-password")
                st.text_input("Sahkan Kata Laluan", key="reg_sahkan", type="password", max_chars=128,
                              placeholder="Taip semula kata laluan", autocomplete="new-password")
                st.form_submit_button("Daftar Akaun", key="btn_register", type="primary",
                                      **ui.FULL_WIDTH, on_click=_do_register)
            st.markdown('<hr class="psm-auth-divider"><div class="psm-auth-alt">Sudah mempunyai akaun?</div>',
                        unsafe_allow_html=True)
            st.button("Log Masuk", key="to_login", **ui.FULL_WIDTH, on_click=session.go, args=("log_masuk",))


def render_forgot(conn, user=None) -> None:
    with st.container(key="auth_stage"):
        with st.container(key="auth_card"):
            _card_head("Set Semula Kata Laluan",
                       "Untuk pelajar dan pensyarah. Masukkan maklumat seperti semasa pendaftaran "
                       "dan kata laluan baharu.")
            _show_errors("reset_errors")
            with st.form("reset_form", border=False):
                st.text_input("Nombor Matrik / Nombor Staf", key="rs_id", max_chars=20, autocomplete="username")
                st.text_input("Emel", key="rs_emel", max_chars=254, placeholder="Emel yang didaftarkan",
                              autocomplete="email")
                st.text_input("Nama Penuh", key="rs_nama", max_chars=100,
                              placeholder="Nama penuh seperti yang didaftarkan", autocomplete="name")
                st.text_input("Kata Laluan Baharu", key="rs_kl", type="password", max_chars=128,
                              placeholder=f"Sekurang-kurangnya {services.MIN_PASSWORD_LENGTH} aksara",
                              autocomplete="new-password")
                st.text_input("Sahkan Kata Laluan Baharu", key="rs_sahkan", type="password", max_chars=128,
                              autocomplete="new-password")
                st.form_submit_button("Set Semula Kata Laluan", key="btn_reset_pw", type="primary",
                                      **ui.FULL_WIDTH, on_click=_do_reset)
            st.markdown('<hr class="psm-auth-divider">', unsafe_allow_html=True)
            st.button("Kembali ke Log Masuk", key="forgot_to_login", **ui.FULL_WIDTH,
                      on_click=session.go, args=("log_masuk",))
            st.markdown('<div class="psm-auth-note">Pentadbir yang terlupa kata laluan, sila hubungi '
                        'pengurus sistem.</div>', unsafe_allow_html=True)
