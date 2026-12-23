"""Historical PSM archive records (TAJUK + REKOD_PSM, with KATEGORI/PENTADBIR).

A record is always written as a TAJUK row plus a REKOD_PSM row inside ONE
transaction, so the 1:1 relationship TAJUK <-> REKOD_PSM and every foreign
key stay valid even if something fails half way.
"""
import csv
import io
import re
import sqlite3
import unicodedata
from difflib import SequenceMatcher

NEAR_TITLE_THRESHOLD = 0.88
MIN_YEAR, MAX_YEAR = 1900, 2100

CSV_CONTENT_COLUMNS = ["TAJUK", "KATEGORI", "TAHUN", "ABSTRAK_BM", "ABSTRAK_BI"]
CSV_ID_COLUMNS = ["ID_REKOD_PSM", "ID_TAJUK", "ID_KATEGORI", "ID_PENTADBIR"]

_SELECT_RECORD = """
SELECT r.ID_REKOD_PSM AS id_rekod_psm, r.ID_TAJUK AS id_tajuk, t.TAJUK AS tajuk,
       r.ID_KATEGORI AS id_kategori, k.NAMA_KATEGORI AS kategori,
       r.TAHUN AS tahun, r.ABSTRAK_BM AS abstrak_bm, r.ABSTRAK_BI AS abstrak_bi,
       r.ID_PENTADBIR AS id_pentadbir, a.NAMA_PENGGUNA AS admin_nama,
       p.NO_STAF AS no_staf
FROM REKOD_PSM r
JOIN TAJUK t      ON t.ID_TAJUK = r.ID_TAJUK
JOIN KATEGORI k   ON k.ID_KATEGORI = r.ID_KATEGORI
JOIN PENTADBIR p  ON p.ID_PENTADBIR = r.ID_PENTADBIR
JOIN AKAUN_PENGGUNA a ON a.ID_AKAUN = p.ID_AKAUN
"""


class DuplicateRecordError(ValueError):
    """Raised when a record would duplicate an existing one."""

    def __init__(self, message, details):
        super().__init__(message)
        self.details = details


# ---------------------------------------------------------------- helpers
def normalize_text(text) -> str:
    """Lower-case, strip punctuation and collapse spaces (for duplicate checks)."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).casefold()
    return re.sub(r"[\W_]+", " ", text).strip()


def _opt_text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _clean_year(tahun):
    if tahun is None or (isinstance(tahun, str) and not tahun.strip()):
        return None
    try:
        year = int(str(tahun).strip())
    except ValueError as exc:
        raise ValueError("Tahun mesti nombor bulat.") from exc
    if not MIN_YEAR <= year <= MAX_YEAR:
        raise ValueError(f"Tahun mesti antara {MIN_YEAR} dan {MAX_YEAR}.")
    return year


def _clean_title(tajuk) -> str:
    title = " ".join((tajuk or "").split())
    if not title:
        raise ValueError("Tajuk tidak boleh kosong.")
    return title


# ------------------------------------------------------------- categories
def list_categories(conn) -> list:
    rows = conn.execute(
        "SELECT ID_KATEGORI, NAMA_KATEGORI, DESKRIPSI_KATEGORI FROM KATEGORI ORDER BY ID_KATEGORI"
    ).fetchall()
    return [{"id_kategori": r[0], "nama": r[1], "deskripsi": r[2]} for r in rows]


def counts_by_category(conn) -> list:
    rows = conn.execute(
        "SELECT k.ID_KATEGORI, k.NAMA_KATEGORI, COUNT(r.ID_REKOD_PSM) "
        "FROM KATEGORI k LEFT JOIN REKOD_PSM r ON r.ID_KATEGORI = k.ID_KATEGORI "
        "GROUP BY k.ID_KATEGORI ORDER BY k.ID_KATEGORI"
    ).fetchall()
    return [{"id_kategori": r[0], "nama": r[1], "jumlah": r[2]} for r in rows]


def count_records(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM REKOD_PSM").fetchone()[0]


# ------------------------------------------------------------- duplicates
def find_duplicates(conn, tajuk, abstrak_bm=None, abstrak_bi=None, exclude_id=None) -> dict:
    """Look for records that duplicate the given title / abstracts.

    Returns {"exact_title": [...], "near_title": [(record, ratio)...],
             "same_abstract_bm": [...], "same_abstract_bi": [...]}.
    Exact matches (ignoring case, spacing and punctuation) are blocked by
    add_record/update_record.  Near matches are only warnings.
    """
    result = {"exact_title": [], "near_title": [], "same_abstract_bm": [], "same_abstract_bi": []}
    title_n = normalize_text(tajuk)
    bm_n = normalize_text(abstrak_bm)
    bi_n = normalize_text(abstrak_bi)
    rows = conn.execute(
        "SELECT r.ID_REKOD_PSM, t.TAJUK, r.ABSTRAK_BM, r.ABSTRAK_BI "
        "FROM REKOD_PSM r JOIN TAJUK t ON t.ID_TAJUK = r.ID_TAJUK"
    ).fetchall()
    for rid, existing_title, existing_bm, existing_bi in rows:
        if exclude_id is not None and rid == exclude_id:
            continue
        info = {"id_rekod_psm": rid, "tajuk": existing_title}
        existing_title_n = normalize_text(existing_title)
        if title_n:
            if existing_title_n == title_n:
                result["exact_title"].append(info)
            else:
                ratio = SequenceMatcher(None, title_n, existing_title_n).ratio()
                if ratio >= NEAR_TITLE_THRESHOLD:
                    result["near_title"].append((info, round(ratio, 3)))
        if len(bm_n) > 20 and normalize_text(existing_bm) == bm_n:
            result["same_abstract_bm"].append(info)
        if len(bi_n) > 20 and normalize_text(existing_bi) == bi_n:
            result["same_abstract_bi"].append(info)
    return result


def has_blocking_duplicates(dups: dict) -> bool:
    return bool(dups["exact_title"] or dups["same_abstract_bm"] or dups["same_abstract_bi"])


# ----------------------------------------------------------------- create
def add_record(conn, id_pentadbir, id_kategori, tajuk, abstrak_bm=None, abstrak_bi=None,
               tahun=None, check_duplicates=True) -> int:
    """Insert TAJUK + REKOD_PSM atomically and return ID_REKOD_PSM."""
    title = _clean_title(tajuk)
    bm, bi, year = _opt_text(abstrak_bm), _opt_text(abstrak_bi), _clean_year(tahun)
    if check_duplicates:
        dups = find_duplicates(conn, title, bm, bi)
        if has_blocking_duplicates(dups):
            raise DuplicateRecordError("Rekod pendua dikesan.", dups)
    with conn:  # single transaction
        cur = conn.execute("INSERT INTO TAJUK (TAJUK) VALUES (?)", (title,))
        id_tajuk = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO REKOD_PSM (ID_PENTADBIR, ID_KATEGORI, ID_TAJUK, ABSTRAK_BM, ABSTRAK_BI, TAHUN) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (id_pentadbir, id_kategori, id_tajuk, bm, bi, year),
        )
        return cur.lastrowid


# ------------------------------------------------------------------- read
def get_record(conn, id_rekod_psm):
    row = conn.execute(_SELECT_RECORD + " WHERE r.ID_REKOD_PSM = ?", (id_rekod_psm,)).fetchone()
    return dict(row) if row else None


def _like_escape(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_records(conn, query="", id_kategori=None, tahun=None, limit=2000) -> list:
    """Every word in `query` must appear in the title or in either abstract."""
    sql = _SELECT_RECORD + " WHERE 1=1"
    params = []
    for term in (query or "").split():
        like = f"%{_like_escape(term)}%"
        sql += (" AND (t.TAJUK LIKE ? ESCAPE '\\' OR COALESCE(r.ABSTRAK_BM,'') LIKE ? ESCAPE '\\'"
                " OR COALESCE(r.ABSTRAK_BI,'') LIKE ? ESCAPE '\\')")
        params += [like, like, like]
    if id_kategori is not None:
        sql += " AND r.ID_KATEGORI = ?"
        params.append(id_kategori)
    if tahun is not None:
        sql += " AND r.TAHUN = ?"
        params.append(tahun)
    sql += " ORDER BY r.ID_REKOD_PSM LIMIT ?"
    params.append(limit)
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def list_years(conn) -> list:
    return [r[0] for r in conn.execute(
        "SELECT DISTINCT TAHUN FROM REKOD_PSM WHERE TAHUN IS NOT NULL ORDER BY TAHUN")]


# ----------------------------------------------------------------- update
def update_record(conn, id_rekod_psm, id_kategori, tajuk, abstrak_bm=None, abstrak_bi=None,
                  tahun=None, check_duplicates=True) -> None:
    """Edit title (TAJUK table) and record fields (REKOD_PSM) atomically."""
    current = get_record(conn, id_rekod_psm)
    if current is None:
        raise LookupError(f"Rekod {id_rekod_psm} tidak dijumpai.")
    title = _clean_title(tajuk)
    bm, bi, year = _opt_text(abstrak_bm), _opt_text(abstrak_bi), _clean_year(tahun)
    if check_duplicates:
        dups = find_duplicates(conn, title, bm, bi, exclude_id=id_rekod_psm)
        if has_blocking_duplicates(dups):
            raise DuplicateRecordError("Rekod pendua dikesan.", dups)
    with conn:
        conn.execute("UPDATE TAJUK SET TAJUK = ? WHERE ID_TAJUK = ?", (title, current["id_tajuk"]))
        conn.execute(
            "UPDATE REKOD_PSM SET ID_KATEGORI = ?, ABSTRAK_BM = ?, ABSTRAK_BI = ?, TAHUN = ? "
            "WHERE ID_REKOD_PSM = ?",
            (id_kategori, bm, bi, year, id_rekod_psm),
        )


# ----------------------------------------------------------------- delete
def delete_record(conn, id_rekod_psm) -> None:
    """Delete a record; the TAJUK row is removed by a trigger (1:1 rule).

    The standalone OCR tool deliberately does NOT offer deletion.  This
    function exists for the final administrator module and for the tests.
    """
    with conn:
        cur = conn.execute("DELETE FROM REKOD_PSM WHERE ID_REKOD_PSM = ?", (id_rekod_psm,))
        if cur.rowcount == 0:
            raise LookupError(f"Rekod {id_rekod_psm} tidak dijumpai.")


# ------------------------------------------------ for TF-IDF / SBERT later
def fetch_archive(conn) -> list:
    """All archive records as dicts - the input for TF-IDF (tajuk) and
    Sentence-BERT (abstrak_bm / abstrak_bi) in the next development stages."""
    return [dict(r) for r in conn.execute(_SELECT_RECORD + " ORDER BY r.ID_REKOD_PSM").fetchall()]


# ------------------------------------------------------------------- CSV
def records_to_csv_bytes(conn, include_ids=True) -> bytes:
    """UTF-8 (with BOM, so Excel shows Malay text correctly) CSV of all records."""
    columns = (CSV_ID_COLUMNS if include_ids else []) + CSV_CONTENT_COLUMNS
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(columns)
    for r in fetch_archive(conn):
        values = {
            "ID_REKOD_PSM": r["id_rekod_psm"], "ID_TAJUK": r["id_tajuk"],
            "ID_KATEGORI": r["id_kategori"], "ID_PENTADBIR": r["id_pentadbir"],
            "TAJUK": r["tajuk"], "KATEGORI": r["kategori"],
            "TAHUN": "" if r["tahun"] is None else r["tahun"],
            "ABSTRAK_BM": r["abstrak_bm"] or "", "ABSTRAK_BI": r["abstrak_bi"] or "",
        }
        writer.writerow([values[c] for c in columns])
    return buffer.getvalue().encode("utf-8-sig")


def export_records_csv(conn, path, include_ids=True) -> int:
    """Write the CSV to `path`; return the number of records exported."""
    data = records_to_csv_bytes(conn, include_ids)
    with open(path, "wb") as handle:
        handle.write(data)
    return count_records(conn)
