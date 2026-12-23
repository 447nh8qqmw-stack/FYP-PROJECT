"""Accounts and profiles (AKAUN_PENGGUNA + PELAJAR / PENTADBIR / PENSYARAH).

Rules enforced here (and by triggers in schema.sql):
  * one account has exactly ONE profile (Pelajar XOR Pentadbir XOR Pensyarah);
    the account row and its profile row are always created together in one
    transaction;
  * a student registration can only ever create a 'Pelajar' account, and a
    lecturer registration only a 'Pensyarah' account;
  * Pentadbir accounts are created only by create_admin_account(), which is
    called by scripts/create_admin.py and never by the registration code;
  * passwords are stored as salted PBKDF2 hashes.
"""
import re
import sqlite3

from .security import hash_password, validate_password_strength, verify_password

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_dummy_hash = None


def _get_dummy_hash() -> str:
    """Hash of a throwaway password, so that unknown e-mails take as long to
    reject as wrong passwords do (created on first use)."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("dummy-password-for-timing-only")
    return _dummy_hash


def _required(value, label: str) -> str:
    text = (value or "").strip()
    if not text:
        raise ValueError(f"{label} tidak boleh kosong.")
    return text


def _clean_email(emel: str) -> str:
    emel = _required(emel, "Emel").lower()
    if not _EMAIL_RE.match(emel):
        raise ValueError("Format emel tidak sah.")
    return emel


def _create_account(conn, nama, emel, password, peranan, profile_sql, profile_value):
    nama = _required(nama, "Nama pengguna")
    emel = _clean_email(emel)
    validate_password_strength(password, emel)
    password_hash = hash_password(password)
    try:
        with conn:  # one transaction: account + profile, or nothing
            cur = conn.execute(
                "INSERT INTO AKAUN_PENGGUNA (NAMA_PENGGUNA, EMEL, HASH_KATA_LALUAN, PERANAN) "
                "VALUES (?, ?, ?, ?)",
                (nama, emel, password_hash, peranan),
            )
            id_akaun = cur.lastrowid
            cur = conn.execute(profile_sql, (id_akaun, profile_value))
            return id_akaun, cur.lastrowid
    except sqlite3.IntegrityError as exc:
        message = str(exc)
        if "EMEL" in message:
            raise ValueError("Emel ini sudah didaftarkan.") from exc
        if "NO_MATRIK" in message:
            raise ValueError("No. matrik ini sudah didaftarkan.") from exc
        if "NO_STAF" in message:
            raise ValueError("No. staf ini sudah didaftarkan.") from exc
        raise


def create_student_account(conn, nama, emel, no_matrik, password) -> dict:
    """Register a student. The role is fixed to 'Pelajar' - it is NOT a parameter."""
    no_matrik = _required(no_matrik, "No. matrik").upper()
    id_akaun, id_pelajar = _create_account(
        conn, nama, emel, password, "Pelajar",
        "INSERT INTO PELAJAR (ID_AKAUN, NO_MATRIK) VALUES (?, ?)", no_matrik)
    return {"id_akaun": id_akaun, "id_pelajar": id_pelajar}


def create_lecturer_account(conn, nama, emel, no_staf, password) -> dict:
    """Register a lecturer. The role is fixed to 'Pensyarah' - it is NOT a parameter."""
    no_staf = _required(no_staf, "No. staf").upper()
    id_akaun, id_pensyarah = _create_account(
        conn, nama, emel, password, "Pensyarah",
        "INSERT INTO PENSYARAH (ID_AKAUN, NO_STAF) VALUES (?, ?)", no_staf)
    return {"id_akaun": id_akaun, "id_pensyarah": id_pensyarah}


def create_admin_account(conn, nama, emel, no_staf, password) -> dict:
    """Create an administrator.  Only call this from trusted code such as
    scripts/create_admin.py - never from a public registration form."""
    no_staf = _required(no_staf, "No. staf").upper()
    id_akaun, id_pentadbir = _create_account(
        conn, nama, emel, password, "Pentadbir",
        "INSERT INTO PENTADBIR (ID_AKAUN, NO_STAF) VALUES (?, ?)", no_staf)
    return {"id_akaun": id_akaun, "id_pentadbir": id_pentadbir}


def verify_login(conn, emel, password):
    """Return a dict describing the account if the credentials are right, else None."""
    row = conn.execute(
        "SELECT a.ID_AKAUN, a.NAMA_PENGGUNA, a.EMEL, a.HASH_KATA_LALUAN, a.PERANAN, "
        "       p.ID_PELAJAR, t.ID_PENTADBIR, s.ID_PENSYARAH "
        "FROM AKAUN_PENGGUNA a "
        "LEFT JOIN PELAJAR p ON p.ID_AKAUN = a.ID_AKAUN "
        "LEFT JOIN PENTADBIR t ON t.ID_AKAUN = a.ID_AKAUN "
        "LEFT JOIN PENSYARAH s ON s.ID_AKAUN = a.ID_AKAUN "
        "WHERE a.EMEL = ?",
        ((emel or "").strip().lower(),),
    ).fetchone()
    if row is None:
        verify_password(password or "", _get_dummy_hash())
        return None
    if not verify_password(password or "", row["HASH_KATA_LALUAN"]):
        return None
    return {
        "id_akaun": row["ID_AKAUN"],
        "nama": row["NAMA_PENGGUNA"],
        "emel": row["EMEL"],
        "peranan": row["PERANAN"],
        "id_pelajar": row["ID_PELAJAR"],
        "id_pentadbir": row["ID_PENTADBIR"],
        "id_pensyarah": row["ID_PENSYARAH"],
    }


def list_admins(conn) -> list:
    rows = conn.execute(
        "SELECT t.ID_PENTADBIR, t.NO_STAF, a.NAMA_PENGGUNA, a.EMEL "
        "FROM PENTADBIR t JOIN AKAUN_PENGGUNA a ON a.ID_AKAUN = t.ID_AKAUN "
        "ORDER BY t.ID_PENTADBIR"
    ).fetchall()
    return [
        {"id_pentadbir": r["ID_PENTADBIR"], "no_staf": r["NO_STAF"],
         "nama": r["NAMA_PENGGUNA"], "emel": r["EMEL"]}
        for r in rows
    ]
