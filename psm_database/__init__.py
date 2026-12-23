"""psm_database - the six-table SQLite database shared by every part of the FYP.

Typical use (OCR tool now; TF-IDF, Sentence-BERT and the web app later):

    from psm_database import db_session, records
    with db_session() as conn:
        archive = records.fetch_archive(conn)
"""
from . import accounts, backup, config, integrity, records, security
from .connection import connect, db_session, init_database

__all__ = ["accounts", "backup", "config", "integrity", "records", "security",
           "connect", "db_session", "init_database"]
