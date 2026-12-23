"""Opening the database and creating it (safely) from schema.sql."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import OFFICIAL_CATEGORIES, SCHEMA_PATH, get_db_path


def connect(db_path=None, readonly: bool = False) -> sqlite3.Connection:
    """Open a connection with foreign keys ENABLED.

    SQLite ignores foreign keys unless PRAGMA foreign_keys=ON is issued on
    every single connection, so always open the database through this
    function (including from notebooks and the final web application).
    """
    path = Path(db_path) if db_path else get_db_path()
    if readonly:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if conn.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        conn.close()
        raise RuntimeError("SQLite foreign key enforcement could not be enabled.")
    return conn


@contextmanager
def db_session(db_path=None, readonly: bool = False):
    """`with db_session() as conn:` opens a connection and always closes it."""
    conn = connect(db_path, readonly=readonly)
    try:
        yield conn
    finally:
        conn.close()


def init_database(db_path=None) -> Path:
    """Create psm.db (if needed), the six tables and the four categories.

    Never drops, truncates or overwrites anything: it is safe to run on a
    database that already contains your collected dataset.
    """
    path = Path(db_path) if db_path else get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        with conn:
            conn.executemany(
                "INSERT OR IGNORE INTO KATEGORI "
                "(ID_KATEGORI, NAMA_KATEGORI, DESKRIPSI_KATEGORI) VALUES (?, ?, ?)",
                OFFICIAL_CATEGORIES,
            )
    finally:
        conn.close()
    return path
