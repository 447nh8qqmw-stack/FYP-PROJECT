"""Paths used by the project.

The database lives in  <project root>/data/psm.db  by default.
Set the environment variable PSM_DB_PATH to use a different file
(the automated tests do this so they never touch your real dataset).
"""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_PATH = DATA_DIR / "psm.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

# The four official JSK project categories.  IDs are fixed so that they are
# always 1-4 in this order.  The descriptions are short working descriptions
# that you can edit later in DB Browser for SQLite.
OFFICIAL_CATEGORIES = [
    (1, "Sistem Maklumat",
     "Projek pembangunan sistem maklumat, aplikasi web atau mudah alih dan "
     "pangkalan data untuk menyokong pengurusan maklumat dan proses kerja."),
    (2, "IoT",
     "Projek yang menggunakan peranti, penderia dan rangkaian terhubung "
     "(Internet of Things) untuk mengumpul, menghantar atau memproses data."),
    (3, "Multimedia",
     "Projek berasaskan kandungan multimedia seperti grafik, animasi, video, "
     "audio, realiti maya atau tambahan, dan permainan."),
    (4, "Penyelidikan",
     "Projek berorientasikan penyelidikan seperti analisis data, kaedah "
     "pembelajaran mesin, pemprosesan bahasa dan penilaian prestasi algoritma."),
]

# Supervisor's recommended initial dataset: 10 records per category.
TARGET_PER_CATEGORY = 10


def get_db_path() -> Path:
    """Return the database path (environment override first)."""
    override = os.environ.get("PSM_DB_PATH")
    return Path(override).expanduser().resolve() if override else DEFAULT_DB_PATH


def get_backup_dir() -> Path:
    """Backups sit next to the database file, in a 'backups' folder."""
    return get_db_path().parent / "backups"


def get_export_dir() -> Path:
    return get_db_path().parent / "exports"
