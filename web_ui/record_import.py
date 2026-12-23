"""CSV import of historical PSM records (no Streamlit inside, so it can be tested).

Expected columns (header names are not case-sensitive):
    TAJUK, KATEGORI, ABSTRAK_BM          required
    TAHUN, ABSTRAK_BI                    optional
ID columns from the system's own CSV export (ID_REKOD_PSM, ID_TAJUK, ...) are
ignored, so an exported file can be re-imported (existing records are then
reported as duplicates and skipped).

Nothing is written until import_rows() is called with the rows that passed
validation. Each record is saved with records.add_record(), i.e. TAJUK +
REKOD_PSM in one transaction with all foreign keys checked.
"""
import csv
import io

from psm_database import records

REQUIRED = ("TAJUK", "KATEGORI", "ABSTRAK_BM")
OPTIONAL = ("TAHUN", "ABSTRAK_BI")
MAX_ROWS = 1000
MAX_BYTES = 5 * 1024 * 1024
TITLE_MAX = 300
ABSTRACT_MIN = 50
ABSTRACT_MAX = 20000

STATUS_OK = "Sedia diimport"
STATUS_WARN = "Amaran"
STATUS_ERROR = "Ralat"
STATUS_DUP = "Pendua"


def template_bytes() -> bytes:
    """Empty template (header row only) for Excel, UTF-8 with BOM."""
    return ("TAJUK,KATEGORI,TAHUN,ABSTRAK_BM,ABSTRAK_BI\r\n").encode("utf-8-sig")


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Fail tidak dapat dibaca. Simpan semula sebagai 'CSV UTF-8' dalam Excel.")


def _header(name) -> str:
    return "_".join(str(name or "").strip().upper().split())


def _category_lookup(conn) -> dict:
    lookup = {}
    for c in records.list_categories(conn):
        lookup[str(c["id_kategori"])] = c["id_kategori"]
        lookup[" ".join(c["nama"].casefold().split())] = c["id_kategori"]
    return lookup


def parse_and_validate(conn, data: bytes) -> dict:
    """Read the CSV and check every row. Returns
    {"rows": [...], "errors": [file-level errors], "counts": {...}}.
    Each row: {"baris", "tajuk", "id_kategori", "kategori", "tahun",
               "abstrak_bm", "abstrak_bi", "status", "catatan"}.
    """
    result = {"rows": [], "errors": [], "counts": {}}
    if len(data) > MAX_BYTES:
        result["errors"].append("Saiz fail melebihi 5 MB.")
        return result
    try:
        text = _decode(data)
    except ValueError as exc:
        result["errors"].append(str(exc))
        return result
    # Excel in some regions saves with ";" instead of ","; decide from the header line.
    first_line = text.split("\n", 1)[0]
    delimiter = max((",", ";", "\t"), key=first_line.count)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    try:
        header = next(reader)
    except StopIteration:
        result["errors"].append("Fail CSV kosong.")
        return result
    columns = [_header(h) for h in header]
    missing = [c for c in REQUIRED if c not in columns]
    if missing:
        result["errors"].append("Lajur wajib tiada: " + ", ".join(missing)
                                + ". Lajur yang dijumpai: " + ", ".join(c for c in columns if c))
        return result

    categories = _category_lookup(conn)
    names = {c["id_kategori"]: c["nama"] for c in records.list_categories(conn)}
    seen_titles = {}
    for line_no, values in enumerate(reader, start=2):
        if not any(str(v).strip() for v in values):
            continue  # blank line
        if len(result["rows"]) >= MAX_ROWS:
            result["errors"].append(f"Hanya {MAX_ROWS} baris pertama dibaca.")
            break
        row = {c: (values[i].strip() if i < len(values) else "") for i, c in enumerate(columns) if c}
        notes, warn = [], []
        tajuk = " ".join(row.get("TAJUK", "").split())
        bm = row.get("ABSTRAK_BM", "").strip()
        bi = row.get("ABSTRAK_BI", "").strip()
        kat_raw = row.get("KATEGORI", "")
        id_kat = categories.get(" ".join(kat_raw.casefold().split()))
        tahun = None

        if not tajuk:
            notes.append("Tajuk kosong")
        elif len(tajuk) > TITLE_MAX:
            notes.append(f"Tajuk melebihi {TITLE_MAX} aksara")
        if id_kat is None:
            notes.append(f"Kategori tidak sah: '{kat_raw}'" if kat_raw else "Kategori kosong")
        year_raw = row.get("TAHUN", "")
        if year_raw:
            try:
                tahun = int(float(year_raw))
                if not 1900 <= tahun <= 2100:
                    notes.append("Tahun di luar julat 1900-2100")
            except ValueError:
                notes.append(f"Tahun tidak sah: '{year_raw}'")
        if not bm:
            notes.append("Abstrak BM kosong")
        elif len(bm) < ABSTRACT_MIN:
            notes.append(f"Abstrak BM kurang daripada {ABSTRACT_MIN} aksara")
        elif len(bm) > ABSTRACT_MAX:
            notes.append(f"Abstrak BM melebihi {ABSTRACT_MAX} aksara")

        status = STATUS_ERROR if notes else STATUS_OK
        if not notes:
            key = records.normalize_text(tajuk)
            if key in seen_titles:
                status = STATUS_DUP
                notes.append(f"Tajuk sama dengan baris {seen_titles[key]} dalam fail ini")
            else:
                seen_titles[key] = line_no
                dups = records.find_duplicates(conn, tajuk, bm, bi or None)
                if dups["exact_title"]:
                    status = STATUS_DUP
                    notes.append(f"Tajuk sudah wujud (ID {dups['exact_title'][0]['id_rekod_psm']})")
                elif dups["same_abstract_bm"] or dups["same_abstract_bi"]:
                    status = STATUS_DUP
                    d = (dups["same_abstract_bm"] or dups["same_abstract_bi"])[0]
                    notes.append(f"Abstrak sama dengan rekod ID {d['id_rekod_psm']}")
                elif dups["near_title"]:
                    status = STATUS_WARN
                    d, ratio = dups["near_title"][0]
                    warn.append(f"Tajuk hampir sama ({ratio:.0%}) dengan rekod ID {d['id_rekod_psm']}")
        result["rows"].append({
            "baris": line_no, "tajuk": tajuk, "id_kategori": id_kat,
            "kategori": names.get(id_kat, kat_raw), "tahun": tahun,
            "abstrak_bm": bm, "abstrak_bi": bi or None,
            "status": status, "catatan": "; ".join(notes + warn),
        })
    if not result["rows"] and not result["errors"]:
        result["errors"].append("Tiada baris data dalam fail CSV.")
    counts = {s: 0 for s in (STATUS_OK, STATUS_WARN, STATUS_DUP, STATUS_ERROR)}
    for r in result["rows"]:
        counts[r["status"]] += 1
    result["counts"] = counts
    return result


def import_rows(conn, id_pentadbir, rows, include_warnings: bool) -> dict:
    """Save the rows marked "Sedia diimport" (and "Amaran" if allowed)."""
    allowed = {STATUS_OK, STATUS_WARN} if include_warnings else {STATUS_OK}
    saved, failed = [], []
    for r in rows:
        if r["status"] not in allowed:
            continue
        try:
            new_id = records.add_record(conn, id_pentadbir, r["id_kategori"], r["tajuk"],
                                        abstrak_bm=r["abstrak_bm"], abstrak_bi=r["abstrak_bi"],
                                        tahun=r["tahun"])
            saved.append(new_id)
        except ValueError as exc:  # includes DuplicateRecordError
            failed.append((r["baris"], str(exc)))
    return {"saved": saved, "failed": failed}
