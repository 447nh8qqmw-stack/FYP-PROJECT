"""Example for the NEXT stages: load the archive for TF-IDF and Sentence-BERT.

It only reads the database (read-only connection) and needs scikit-learn
(pip install -r requirements-nlp.txt).  It does not use any student input.
Usage:  python scripts/load_dataset_example.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets Python find psm_database

import pandas as pd

from psm_database import db_session, records


def main() -> int:
    with db_session(readonly=True) as conn:
        archive = pd.DataFrame(records.fetch_archive(conn))
    if archive.empty:
        print("The archive is empty - collect some real records with the OCR tool first.")
        return 0
    print(archive[["id_rekod_psm", "tajuk", "kategori", "tahun"]].head(), "\n")

    # TF-IDF is fitted on the historical TITLES (TAJUK table) only.
    from sklearn.feature_extraction.text import TfidfVectorizer
    matrix = TfidfVectorizer().fit_transform(archive["tajuk"])
    print("TF-IDF title matrix:", matrix.shape)

    # Sentence-BERT will read these two columns (ABSTRAK_BM / ABSTRAK_BI).
    print("Abstracts available: BM =", archive["abstrak_bm"].notna().sum(),
          "| BI =", archive["abstrak_bi"].notna().sum())
    return 0


if __name__ == "__main__":
    sys.exit(main())
