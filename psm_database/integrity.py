"""Checks that the database really matches the ERD and is internally consistent."""
from .config import OFFICIAL_CATEGORIES

# (column name, declared type, is primary key)
EXPECTED_SCHEMA = {
    "AKAUN_PENGGUNA": {
        "columns": [("ID_AKAUN", "INTEGER", True), ("NAMA_PENGGUNA", "TEXT", False),
                    ("EMEL", "TEXT", False), ("HASH_KATA_LALUAN", "TEXT", False),
                    ("PERANAN", "TEXT", False)],
        "foreign_keys": [],
        "unique": [("EMEL",)],
    },
    "PELAJAR": {
        "columns": [("ID_PELAJAR", "INTEGER", True), ("ID_AKAUN", "INTEGER", False),
                    ("NO_MATRIK", "TEXT", False)],
        "foreign_keys": [("ID_AKAUN", "AKAUN_PENGGUNA", "ID_AKAUN")],
        "unique": [("ID_AKAUN",), ("NO_MATRIK",)],
    },
    "PENTADBIR": {
        "columns": [("ID_PENTADBIR", "INTEGER", True), ("ID_AKAUN", "INTEGER", False),
                    ("NO_STAF", "TEXT", False)],
        "foreign_keys": [("ID_AKAUN", "AKAUN_PENGGUNA", "ID_AKAUN")],
        "unique": [("ID_AKAUN",), ("NO_STAF",)],
    },
    "PENSYARAH": {
        "columns": [("ID_PENSYARAH", "INTEGER", True), ("ID_AKAUN", "INTEGER", False),
                    ("NO_STAF", "TEXT", False)],
        "foreign_keys": [("ID_AKAUN", "AKAUN_PENGGUNA", "ID_AKAUN")],
        "unique": [("ID_AKAUN",), ("NO_STAF",)],
    },
    "KATEGORI": {
        "columns": [("ID_KATEGORI", "INTEGER", True), ("NAMA_KATEGORI", "TEXT", False),
                    ("DESKRIPSI_KATEGORI", "TEXT", False)],
        "foreign_keys": [],
        "unique": [],
    },
    "TAJUK": {
        "columns": [("ID_TAJUK", "INTEGER", True), ("TAJUK", "TEXT", False)],
        "foreign_keys": [],
        "unique": [],
    },
    "REKOD_PSM": {
        "columns": [("ID_REKOD_PSM", "INTEGER", True), ("ID_PENTADBIR", "INTEGER", False),
                    ("ID_KATEGORI", "INTEGER", False), ("ID_TAJUK", "INTEGER", False),
                    ("ABSTRAK_BM", "TEXT", False), ("ABSTRAK_BI", "TEXT", False),
                    ("TAHUN", "INTEGER", False)],
        "foreign_keys": [("ID_PENTADBIR", "PENTADBIR", "ID_PENTADBIR"),
                         ("ID_KATEGORI", "KATEGORI", "ID_KATEGORI"),
                         ("ID_TAJUK", "TAJUK", "ID_TAJUK")],
        "unique": [("ID_TAJUK",)],
    },
}


def list_user_tables(conn) -> list:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def verify_schema(conn) -> list:
    """Compare the database with the ERD.  Returns a list of problems (empty = OK)."""
    problems = []
    tables = set(list_user_tables(conn))
    expected = set(EXPECTED_SCHEMA)
    for name in sorted(expected - tables):
        hint = " (jalankan: python scripts/migrate_add_pensyarah.py)" if name == "PENSYARAH" else ""
        problems.append(f"Jadual hilang: {name}{hint}")
    for name in sorted(tables - expected):
        problems.append(f"Jadual tidak dijangka (bukan dalam ERD): {name}")
    if "AKAUN_PENGGUNA" in tables:
        sql = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='AKAUN_PENGGUNA'"
                           ).fetchone()[0] or ""
        if "'Pensyarah'" not in sql:
            problems.append("AKAUN_PENGGUNA: peranan 'Pensyarah' belum dibenarkan "
                            "(jalankan: python scripts/migrate_add_pensyarah.py)")

    for table, spec in EXPECTED_SCHEMA.items():
        if table not in tables:
            continue
        info = conn.execute(f"PRAGMA table_info({table})").fetchall()
        actual_cols = [(r["name"], (r["type"] or "").upper(), bool(r["pk"])) for r in info]
        if actual_cols != spec["columns"]:
            problems.append(f"{table}: lajur tidak sepadan dengan ERD. "
                            f"Dijangka {spec['columns']}, sebenar {actual_cols}")
        fks = sorted((r["from"], r["table"], r["to"]) for r in
                     conn.execute(f"PRAGMA foreign_key_list({table})").fetchall())
        if fks != sorted(spec["foreign_keys"]):
            problems.append(f"{table}: kunci asing tidak sepadan. Dijangka "
                            f"{sorted(spec['foreign_keys'])}, sebenar {fks}")
        uniques = set()
        for idx in conn.execute(f"PRAGMA index_list({table})").fetchall():
            if idx["unique"] and idx["origin"] == "u":
                cols = tuple(c["name"] for c in conn.execute(f"PRAGMA index_info({idx['name']})"))
                uniques.add(cols)
        if uniques != set(spec["unique"]):
            problems.append(f"{table}: kekangan UNIQUE tidak sepadan. Dijangka "
                            f"{sorted(spec['unique'])}, sebenar {sorted(uniques)}")

    if "KATEGORI" in tables:
        names = {r[0] for r in conn.execute("SELECT NAMA_KATEGORI FROM KATEGORI")}
        for _, official, _ in OFFICIAL_CATEGORIES:
            if official not in names:
                problems.append(f"Kategori rasmi hilang: {official}")
    return problems


def check_integrity(conn) -> list:
    """Data-level checks.  Returns a list of problems (empty = healthy)."""
    problems = []
    result = conn.execute("PRAGMA integrity_check").fetchall()
    if [r[0] for r in result] != ["ok"]:
        problems.append("PRAGMA integrity_check gagal: " + "; ".join(r[0] for r in result))
    for r in conn.execute("PRAGMA foreign_key_check").fetchall():
        problems.append(f"Pelanggaran kunci asing dalam {r[0]} (rowid {r[1]}) -> {r[2]}")

    q = conn.execute
    profiles = "((SELECT COUNT(*) FROM PELAJAR p WHERE p.ID_AKAUN=a.ID_AKAUN) + " \
               "(SELECT COUNT(*) FROM PENTADBIR t WHERE t.ID_AKAUN=a.ID_AKAUN) + " \
               "(SELECT COUNT(*) FROM PENSYARAH s WHERE s.ID_AKAUN=a.ID_AKAUN))"
    for (n,) in q(f"SELECT a.ID_AKAUN FROM AKAUN_PENGGUNA a WHERE {profiles} = 0").fetchall():
        problems.append(f"Akaun {n} tiada profil (mesti ada tepat satu).")
    for (n,) in q(f"SELECT a.ID_AKAUN FROM AKAUN_PENGGUNA a WHERE {profiles} > 1").fetchall():
        problems.append(f"Akaun {n} mempunyai lebih daripada satu profil (melanggar XOR).")
    for table, role in (("PELAJAR", "Pelajar"), ("PENTADBIR", "Pentadbir"), ("PENSYARAH", "Pensyarah")):
        for (n,) in q(f"SELECT a.ID_AKAUN FROM AKAUN_PENGGUNA a JOIN {table} x ON x.ID_AKAUN=a.ID_AKAUN "
                      f"WHERE a.PERANAN <> '{role}'").fetchall():
            problems.append(f"Akaun {n} mempunyai profil {role} tetapi peranan bukan {role}.")
    for (n, title) in q("SELECT t.ID_TAJUK, t.TAJUK FROM TAJUK t "
                        "WHERE NOT EXISTS (SELECT 1 FROM REKOD_PSM r WHERE r.ID_TAJUK=t.ID_TAJUK)").fetchall():
        problems.append(f"Tajuk {n} ('{title[:40]}') tiada rekod PSM (hubungan mesti 1:1).")
    return problems


def table_counts(conn) -> dict:
    """Row counts of the ERD tables that exist (works before and after the
    PENSYARAH upgrade, so backups of an older database can still be verified)."""
    existing = set(list_user_tables(conn))
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in EXPECTED_SCHEMA if t in existing}
