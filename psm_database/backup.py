"""Safe database backups (uses SQLite's own online backup API)."""
import sqlite3
from datetime import datetime
from pathlib import Path

from .connection import connect
from .integrity import table_counts


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def verify_backup_file(path) -> dict:
    """Open a backup read-only, run integrity_check and return its row counts."""
    conn = connect(path, readonly=True)
    try:
        status = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if status != "ok":
            raise RuntimeError(f"Backup rosak: {status}")
        return table_counts(conn)
    finally:
        conn.close()


def backup_database(db_path, dest_dir, label="backup") -> Path:
    """Copy the live database to dest_dir/psm_<label>_<timestamp>.db and verify it."""
    db_path, dest_dir = Path(db_path), Path(dest_dir)
    if not db_path.exists():
        raise FileNotFoundError(f"Pangkalan data tidak dijumpai: {db_path}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    final = dest_dir / f"psm_{label}_{_stamp()}.db"
    counter = 1
    while final.exists():
        final = dest_dir / f"psm_{label}_{_stamp()}_{counter}.db"
        counter += 1
    temp = final.with_suffix(".tmp")
    source = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    target = sqlite3.connect(str(temp))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    try:
        verify_backup_file(temp)
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    temp.replace(final)
    return final


def auto_daily_backup(db_path, dest_dir, keep=30):
    """Make at most one automatic backup per day, and only if there is data.
    Returns the new backup path, or None if nothing was needed."""
    db_path, dest_dir = Path(db_path), Path(dest_dir)
    if not db_path.exists():
        return None
    today = datetime.now().strftime("%Y%m%d")
    if list(dest_dir.glob(f"psm_auto_{today}_*.db")):
        return None
    conn = connect(db_path, readonly=True)
    try:
        has_data = conn.execute("SELECT COUNT(*) FROM REKOD_PSM").fetchone()[0] > 0
    except sqlite3.DatabaseError:
        has_data = False
    finally:
        conn.close()
    if not has_data:
        return None
    path = backup_database(db_path, dest_dir, label="auto")
    # Keep only the newest `keep` automatic backups (manual backups are never pruned).
    autos = sorted(dest_dir.glob("psm_auto_*.db"))
    for old in autos[:-keep]:
        old.unlink(missing_ok=True)
    return path


def list_backups(dest_dir) -> list:
    dest_dir = Path(dest_dir)
    if not dest_dir.exists():
        return []
    items = []
    for f in sorted(dest_dir.glob("psm_*.db"), reverse=True):
        st = f.stat()
        items.append({"file": f.name, "path": f, "size_kb": round(st.st_size / 1024, 1),
                      "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")})
    return items


def restore_backup(backup_path, db_path, dest_dir) -> Path:
    """Replace the live database with a verified backup.
    A 'pre_restore' backup of the current database is made first."""
    backup_path, db_path = Path(backup_path), Path(db_path)
    verify_backup_file(backup_path)  # refuse corrupted backups
    safety = backup_database(db_path, dest_dir, label="pre_restore") if db_path.exists() else None
    source = sqlite3.connect(f"{backup_path.resolve().as_uri()}?mode=ro", uri=True)
    target = sqlite3.connect(str(db_path))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    return safety
