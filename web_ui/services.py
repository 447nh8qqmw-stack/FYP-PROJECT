"""Logic for the web system that does NOT depend on Streamlit.

Everything here reuses the existing psm_database package (accounts.py,
security.py, records.py), so the web system, the standalone OCR tool and the
similarity engine all work on the same database.

Roles:
    Pelajar    registers with a matric number; similarity check (5-field form)
    Pensyarah  registers with a staff number; archive list + title search
    Pentadbir  created only with scripts/create_admin.py; manages the archive

Keeping this file free of Streamlit means it can be tested on its own
(tests/test_web_services.py) and reused if the interface is redesigned later.
Nothing typed for a similarity check or title search is ever stored here.
"""
import re
import sqlite3

from psm_database import accounts, records
from psm_database.config import get_db_path
from psm_database.security import (MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, hash_password,
                                   validate_password_strength)

REQUIRED_TABLES = ("AKAUN_PENGGUNA", "PELAJAR", "PENTADBIR", "PENSYARAH", "KATEGORI", "TAJUK", "REKOD_PSM")
ROLE_STUDENT = "Pelajar"
ROLE_LECTURER = "Pensyarah"
ROLE_ADMIN = "Pentadbir"
SELF_REGISTER_ROLES = (ROLE_STUDENT, ROLE_LECTURER)   # never Pentadbir

# The e-mail domain decides the account type at registration:
#   ...@alfateh.upnm.edu.my  -> Pelajar   (needs a matric number)
#   ...@upnm.edu.my          -> Pensyarah (needs a staff number)
# Any other e-mail cannot register. Domains must match exactly, so
# "alfateh.upnm.edu.my" is never mistaken for "upnm.edu.my".
# Pentadbir accounts never register here (scripts/create_admin.py).
STUDENT_EMAIL_DOMAINS = ("alfateh.upnm.edu.my",)
LECTURER_EMAIL_DOMAINS = ("upnm.edu.my",)
EMAIL_DOMAINS = {ROLE_STUDENT: STUDENT_EMAIL_DOMAINS, ROLE_LECTURER: LECTURER_EMAIL_DOMAINS}


def _email_domain(emel: str) -> str:
    return (emel or "").strip().lower().rsplit("@", 1)[-1]


def _email_domain_allowed(emel: str, peranan: str) -> bool:
    allowed = EMAIL_DOMAINS.get(peranan, ())
    return not allowed or _email_domain(emel) in allowed


def role_for_email(emel: str):
    """'Pelajar', 'Pensyarah' or None, from the e-mail domain (students first)."""
    domain = _email_domain(emel)
    for peranan in (ROLE_STUDENT, ROLE_LECTURER):
        if domain in EMAIL_DOMAINS.get(peranan, ()):
            return peranan
    return None


def domain_message() -> str:
    return ("Sila gunakan emel UPNM: " + " atau ".join("@" + d for d in STUDENT_EMAIL_DOMAINS)
            + " (pelajar), atau " + " atau ".join("@" + d for d in LECTURER_EMAIL_DOMAINS) + " (pensyarah).")


NAME_MIN, NAME_MAX = 3, 100
ID_MIN, ID_MAX = 3, 20            # matric number / staff number length
EMAIL_MAX = 254

# Letters (including accented letters), spaces and the symbols that appear in
# Malaysian names: @ (e.g. "Ali @ Ahmad"), apostrophe, full stop, hyphen and
# slash (e.g. "A/L", "A/P").
_NAME_RE = re.compile(r"^[^\W\d_]+(?:[ '.@/\-]+[^\W\d_]+)*\.?$")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/\-]*$")

ID_LABEL = {ROLE_STUDENT: "Nombor matrik", ROLE_LECTURER: "Nombor staf"}


# ------------------------------------------------------------- database
def database_status(db_path=None) -> dict:
    """Check that the database file exists and has every ERD table.

    Opens the file read-only, so it can never create an empty database by
    accident (which would hide your collected dataset).
    """
    path = db_path or get_db_path()
    status = {"path": str(path), "exists": path.exists(), "missing_tables": [], "ok": False,
              "needs_migration": False}
    if not status["exists"]:
        return status
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        account_sql = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' "
                                   "AND name='AKAUN_PENGGUNA'").fetchone()
    finally:
        conn.close()
    status["missing_tables"] = [t for t in REQUIRED_TABLES if t not in names]
    status["needs_migration"] = ("PENSYARAH" in status["missing_tables"]
                                 or (account_sql is not None and "'Pensyarah'" not in account_sql[0]))
    status["ok"] = not status["missing_tables"] and not status["needs_migration"]
    return status


# --------------------------------------------------------- registration
def validate_registration(nama, no_pengenalan, emel, kata_laluan, sahkan,
                          peranan: str = ROLE_STUDENT, check_domain: bool = True) -> list:
    """Return a list of error messages in Bahasa Melayu (empty list = valid).

    `no_pengenalan` is the matric number (Pelajar) or staff number (Pensyarah).
    Password strength rules come from security.validate_password_strength so
    the web form and scripts/create_admin.py follow the same policy.
    """
    errors = []
    label = ID_LABEL.get(peranan, "Nombor pengenalan")
    nama = " ".join((nama or "").split())
    no_pengenalan = (no_pengenalan or "").strip()
    emel = (emel or "").strip()

    if peranan not in SELF_REGISTER_ROLES:
        errors.append("Jenis akaun tidak sah.")
    if not nama:
        errors.append("Nama penuh wajib diisi.")
    elif not NAME_MIN <= len(nama) <= NAME_MAX:
        errors.append(f"Nama penuh mesti antara {NAME_MIN} hingga {NAME_MAX} aksara.")
    elif not _NAME_RE.match(nama):
        errors.append("Nama penuh hanya boleh mengandungi huruf, ruang dan simbol @ ' . / -")

    if not no_pengenalan:
        errors.append(f"{label} wajib diisi.")
    elif not ID_MIN <= len(no_pengenalan) <= ID_MAX:
        errors.append(f"{label} mesti antara {ID_MIN} hingga {ID_MAX} aksara.")
    elif not _ID_RE.match(no_pengenalan):
        errors.append(f"{label} hanya boleh mengandungi huruf, nombor, / dan -")

    if not emel:
        errors.append("Emel wajib diisi.")
    elif len(emel) > EMAIL_MAX or not accounts._EMAIL_RE.match(emel):
        errors.append("Format emel tidak sah. Contoh: nama@upnm.edu.my")
    elif check_domain and not _email_domain_allowed(emel, peranan):
        errors.append(f"{peranan} mesti mendaftar dengan emel " + " atau ".join(
            "@" + d for d in EMAIL_DOMAINS[peranan]) + ".")

    if not kata_laluan:
        errors.append("Kata laluan wajib diisi.")
    else:
        try:
            validate_password_strength(kata_laluan, emel)
        except ValueError as exc:
            errors.append(str(exc))
        if kata_laluan != (sahkan or ""):
            errors.append("Kata laluan dan pengesahan kata laluan tidak sepadan.")
    return errors


def register_account(conn, peranan, nama, no_pengenalan, emel, kata_laluan, sahkan) -> dict:
    """Create a Pelajar or Pensyarah account + its profile in one transaction.

    Pentadbir can never be created here (only with scripts/create_admin.py).
    Raises ValueError with a Malay message (or several, joined by newlines).
    """
    errors = validate_registration(nama, no_pengenalan, emel, kata_laluan, sahkan, peranan)
    if errors:
        raise ValueError("\n".join(errors))
    nama = " ".join(nama.split())
    if peranan == ROLE_LECTURER:
        return accounts.create_lecturer_account(conn, nama, emel.strip(), no_pengenalan.strip(), kata_laluan)
    return accounts.create_student_account(conn, nama, emel.strip(), no_pengenalan.strip(), kata_laluan)


def register_by_email(conn, nama, no_pengenalan, emel, kata_laluan, sahkan) -> tuple:
    """Registration page: the account type comes from the e-mail domain.
    Returns (result, peranan). Raises ValueError with Malay message(s)."""
    peranan = role_for_email(emel)
    if peranan is None:
        errors = validate_registration(nama, no_pengenalan, emel, kata_laluan, sahkan,
                                       ROLE_STUDENT, check_domain=False)
        errors = [e.replace("Nombor matrik", "Nombor matrik / nombor staf") for e in errors]
        if (emel or "").strip() and not any(e.startswith("Format emel") for e in errors):
            errors.insert(0, domain_message())
        raise ValueError("\n".join(errors))
    return register_account(conn, peranan, nama, no_pengenalan, emel, kata_laluan, sahkan), peranan


def register_student(conn, nama, no_matrik, emel, kata_laluan, sahkan) -> dict:
    """Kept for the existing tests and scripts: register a Pelajar."""
    return register_account(conn, ROLE_STUDENT, nama, no_matrik, emel, kata_laluan, sahkan)


# ---------------------------------------------------------------- login
def _emails_for_id(conn, no_pengenalan) -> list:
    """E-mails of accounts whose matric number OR lecturer staff number matches."""
    key = (no_pengenalan or "").strip().upper()
    rows = conn.execute(
        "SELECT a.EMEL FROM PELAJAR p JOIN AKAUN_PENGGUNA a ON a.ID_AKAUN = p.ID_AKAUN "
        "WHERE upper(trim(p.NO_MATRIK)) = ? "
        "UNION SELECT a.EMEL FROM PENSYARAH s JOIN AKAUN_PENGGUNA a ON a.ID_AKAUN = s.ID_AKAUN "
        "WHERE upper(trim(s.NO_STAF)) = ?",
        (key, key),
    ).fetchall()
    return [r[0] for r in rows]


def authenticate(conn, pengenalan, kata_laluan):
    """Log in with an e-mail, a student matric number or a lecturer staff number.

    Returns the account dict for valid credentials, otherwise None. The role
    comes from the database (AKAUN_PENGGUNA.PERANAN) and must match the
    profile table. Nothing typed on the login page can choose the role.
    """
    pengenalan = (pengenalan or "").strip()
    if not pengenalan or not kata_laluan or len(kata_laluan) > MAX_PASSWORD_LENGTH:
        return None
    # Unknown numbers still go through a (dummy) password check, so they take
    # as long to reject as a wrong password.
    emails = [pengenalan] if "@" in pengenalan else (_emails_for_id(conn, pengenalan) or [""])
    for emel in emails:
        user = accounts.verify_login(conn, emel, kata_laluan)
        if user is not None:
            return load_account(conn, user["id_akaun"])
    return None


def find_account(conn, pengenalan):
    """Find an account by e-mail, matric number or lecturer staff number (no
    password check). Returns {"id_akaun", "nama", "emel", "peranan"} or None."""
    pengenalan = (pengenalan or "").strip()
    if not pengenalan:
        return None
    if "@" in pengenalan:
        emel = pengenalan.lower()
    else:
        emails = _emails_for_id(conn, pengenalan)
        if len(emails) != 1:
            return None
        emel = emails[0]
    row = conn.execute("SELECT ID_AKAUN, NAMA_PENGGUNA, EMEL, PERANAN FROM AKAUN_PENGGUNA "
                       "WHERE EMEL = ?", (emel,)).fetchone()
    if row is None:
        return None
    return {"id_akaun": row[0], "nama": row[1], "emel": row[2], "peranan": row[3]}


def set_password(conn, id_akaun, kata_laluan, sahkan) -> None:
    """Replace an account's password hash (same strength rules as registration).
    Only the HASH_KATA_LALUAN column changes; the role can never change."""
    row = conn.execute("SELECT EMEL FROM AKAUN_PENGGUNA WHERE ID_AKAUN = ?", (id_akaun,)).fetchone()
    if row is None:
        raise ValueError("Akaun tidak dijumpai.")
    if kata_laluan != (sahkan or ""):
        raise ValueError("Kata laluan dan pengesahan kata laluan tidak sepadan.")
    validate_password_strength(kata_laluan, row[0])
    with conn:
        conn.execute("UPDATE AKAUN_PENGGUNA SET HASH_KATA_LALUAN = ? WHERE ID_AKAUN = ?",
                     (hash_password(kata_laluan), id_akaun))


RESET_MISMATCH = ("Maklumat tidak sepadan dengan mana-mana akaun. Pastikan nombor matrik atau "
                  "nombor staf, emel dan nama penuh sama seperti semasa pendaftaran.")


def reset_own_password(conn, no_pengenalan, emel, nama, kata_laluan, sahkan) -> dict:
    """Self-service reset for Pelajar and Pensyarah (Lupa Kata Laluan page).

    The user proves who they are with the matric / staff number, e-mail AND
    full name exactly as registered (case and extra spaces ignored). The same
    message is shown whichever detail is wrong, so the page does not reveal
    which accounts exist. Pentadbir accounts cannot be reset here.

    Limitation (no e-mail server is available): anyone who knows all three
    details of a user could reset that user's password.
    """
    errors = []
    for value, label in ((no_pengenalan, "Nombor matrik / nombor staf"), (emel, "Emel"),
                         (nama, "Nama penuh")):
        if not (value or "").strip():
            errors.append(f"{label} wajib diisi.")
    if not kata_laluan:
        errors.append("Kata laluan baharu wajib diisi.")
    else:
        try:
            validate_password_strength(kata_laluan, emel or "")
        except ValueError as exc:
            errors.append(str(exc))
        if kata_laluan != (sahkan or ""):
            errors.append("Kata laluan dan pengesahan kata laluan tidak sepadan.")
    if errors:
        raise ValueError("\n".join(errors))
    same = lambda a, b: " ".join(str(a or "").split()).casefold() == " ".join(str(b or "").split()).casefold()
    key = no_pengenalan.strip().upper()
    rows = conn.execute(
        "SELECT a.ID_AKAUN, a.NAMA_PENGGUNA, a.EMEL FROM PELAJAR p "
        "JOIN AKAUN_PENGGUNA a ON a.ID_AKAUN = p.ID_AKAUN WHERE upper(trim(p.NO_MATRIK)) = ? "
        "UNION SELECT a.ID_AKAUN, a.NAMA_PENGGUNA, a.EMEL FROM PENSYARAH s "
        "JOIN AKAUN_PENGGUNA a ON a.ID_AKAUN = s.ID_AKAUN WHERE upper(trim(s.NO_STAF)) = ?",
        (key, key),
    ).fetchall()
    match = next((r for r in rows if same(r[2], emel) and same(r[1], nama)), None)
    if match is None:
        hash_password("dummy-password-for-timing-only")  # similar time as a real reset
        raise ValueError(RESET_MISMATCH)
    set_password(conn, match[0], kata_laluan, sahkan)
    return {"id_akaun": match[0]}


reset_student_password = reset_own_password   # older name, kept for existing code


def load_account(conn, id_akaun):
    """Reload a logged-in account from the database on every page load.

    If the account was deleted or its profile no longer matches its role, the
    caller logs the user out. The password hash is never returned.
    """
    if not id_akaun:
        return None
    row = conn.execute(
        "SELECT a.ID_AKAUN, a.NAMA_PENGGUNA, a.EMEL, a.PERANAN, "
        "       p.ID_PELAJAR, p.NO_MATRIK, t.ID_PENTADBIR, t.NO_STAF, "
        "       s.ID_PENSYARAH, s.NO_STAF AS NO_STAF_PENSYARAH "
        "FROM AKAUN_PENGGUNA a "
        "LEFT JOIN PELAJAR p ON p.ID_AKAUN = a.ID_AKAUN "
        "LEFT JOIN PENTADBIR t ON t.ID_AKAUN = a.ID_AKAUN "
        "LEFT JOIN PENSYARAH s ON s.ID_AKAUN = a.ID_AKAUN "
        "WHERE a.ID_AKAUN = ?",
        (id_akaun,),
    ).fetchone()
    if row is None:
        return None
    user = {
        "id_akaun": row["ID_AKAUN"], "nama": row["NAMA_PENGGUNA"], "emel": row["EMEL"],
        "peranan": row["PERANAN"], "id_pelajar": row["ID_PELAJAR"], "no_matrik": row["NO_MATRIK"],
        "id_pentadbir": row["ID_PENTADBIR"], "id_pensyarah": row["ID_PENSYARAH"],
        "no_staf": row["NO_STAF"] if row["ID_PENTADBIR"] is not None else row["NO_STAF_PENSYARAH"],
    }
    return user if _profile_matches_role(user) else None


def _profile_matches_role(user) -> bool:
    """Exactly one profile, and it must be the one that matches the role."""
    profiles = {ROLE_STUDENT: user.get("id_pelajar"), ROLE_ADMIN: user.get("id_pentadbir"),
                ROLE_LECTURER: user.get("id_pensyarah")}
    present = [role for role, value in profiles.items() if value is not None]
    return present == [user.get("peranan")]


# ----------------------------------------------------------- statistics
def archive_stats(conn) -> dict:
    """Live statistics for the dashboards (Malay abstracts only for now)."""
    total = records.count_records(conn)
    with_bm = conn.execute(
        "SELECT COUNT(*) FROM REKOD_PSM "
        "WHERE ABSTRAK_BM IS NOT NULL AND length(trim(ABSTRAK_BM)) > 0"
    ).fetchone()[0]
    categories = records.counts_by_category(conn)
    years = conn.execute(
        "SELECT MIN(TAHUN), MAX(TAHUN) FROM REKOD_PSM WHERE TAHUN IS NOT NULL"
    ).fetchone()
    return {
        "jumlah_rekod": total,
        "jumlah_kategori": len(categories),
        "abstrak_bm": with_bm,
        "tanpa_abstrak_bm": total - with_bm,
        "kategori": categories,
        "tahun_min": years[0],
        "tahun_max": years[1],
    }


def recent_titles(conn, limit=8) -> list:
    """Latest archive titles for the administrator dashboard preview."""
    rows = conn.execute(
        "SELECT r.ID_REKOD_PSM, t.TAJUK, k.NAMA_KATEGORI, r.TAHUN "
        "FROM REKOD_PSM r "
        "JOIN TAJUK t ON t.ID_TAJUK = r.ID_TAJUK "
        "JOIN KATEGORI k ON k.ID_KATEGORI = r.ID_KATEGORI "
        "ORDER BY r.ID_REKOD_PSM DESC LIMIT ?",
        (int(limit),),
    ).fetchall()
    return [{"id_rekod_psm": r[0], "tajuk": r[1], "kategori": r[2], "tahun": r[3]} for r in rows]


__all__ = [
    "REQUIRED_TABLES", "ROLE_STUDENT", "ROLE_LECTURER", "ROLE_ADMIN", "MIN_PASSWORD_LENGTH",
    "database_status", "validate_registration", "register_account", "register_by_email",
    "register_student", "role_for_email",
    "authenticate", "find_account", "set_password", "reset_own_password", "reset_student_password",
    "load_account", "archive_stats", "recent_titles",
]
