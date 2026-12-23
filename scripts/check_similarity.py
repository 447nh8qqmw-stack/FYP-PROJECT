"""Check the similarity engine from the terminal (and download the SBERT model).

Run once after installing requirements-nlp.txt:
    python scripts/check_similarity.py

It loads the pretrained Sentence-BERT model (downloaded the first time,
about 470 MB), builds the archive embedding cache from data/psm.db and runs
ONE example proposal. Nothing is written to the database. The example
proposal below is typed here only for testing; it is not stored anywhere.

Optional: give your own title as an argument:
    python scripts/check_similarity.py "Sistem Pemantauan Parkir Pintar"
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psm_database import connect
from psm_database.config import get_db_path
from psm_similarity import ModelUnavailableError, SimilarityEngine


def main() -> int:
    path = get_db_path()
    if not path.exists():
        print(f"Database not found: {path}")
        return 1
    title = sys.argv[1] if len(sys.argv) > 1 else "Aplikasi Kad Perniagaan Digital Menggunakan NFC"
    proposal = {
        "tajuk": title, "id_kategori": 1,
        "objektif": "Membangunkan aplikasi yang membolehkan pengguna berkongsi maklumat dengan mudah.",
        "skop": "Pengguna sasaran ialah pelajar dan staf universiti.",
        "konsep": "Aplikasi mudah alih yang menyimpan dan memaparkan maklumat pengguna.",
    }
    engine = SimilarityEngine()
    print(f"Database : {path}")
    print(f"Model    : {engine.config.model_name}")
    print("Loading model and archive (the first run downloads the model)...")
    conn = connect(path, readonly=True)
    try:
        t0 = time.time()
        try:
            info = engine.refresh(conn)
        except ModelUnavailableError as exc:
            print(f"\nSentence-BERT could not be loaded:\n  {exc}")
            return 1
        print(f"Archive  : {info.get('records')} records, {info.get('eligible')} with a Malay abstract, "
              f"{info.get('encoded')} embedded now ({time.time() - t0:.1f} s)")
        result = engine.analyse(conn, proposal)
    finally:
        conn.close()
    print(f"\nProposal title: {title}\n")
    print(f"{'#':>2}  {'Overall':>7}  {'Title':>6}  {'Content':>7}  Category         Title")
    for m in result["padanan"]:
        print(f"{m['kedudukan']:>2}  {m['skor_akhir']*100:6.1f}%  {m['skor_tajuk']*100:5.1f}%  "
              f"{m['skor_kandungan']*100:6.1f}%  {m['kategori'][:15]:<15}  {m['tajuk'][:70]}")
    print(f"\nCompared with {result['bilangan_dibandingkan']} records in {result['masa_saat']} s.")

    # Title pairs with the same meaning but different words (Malay / English,
    # synonyms). TF-IDF cannot see these; Sentence-BERT should give a high score.
    print("\nTitle pairs (TF-IDF vs Sentence-BERT):")
    pairs = [
        ("APLIKASI PENGESANAN PERGERAKAN DARI VIDEO TERMAL MENGGUNAKAN TEKNIK ALIRAN OPTIK",
         "APLIKASI PENGESANAN PERUBAHAN EKPRESI MUKA MENGGUNAKAN TEKNIK OPTICAL FLOW"),
        ("Teknik aliran optik", "Optical flow technique"),
        ("Sistem reservasi bilik mesyuarat", "Sistem tempahan bilik mesyuarat"),
        ("Sistem reservasi bilik mesyuarat", "Permainan pendidikan realiti tambahan"),
    ]
    for a, b in pairs:
        p = engine.title_similarity(a, b)
        print(f"  TF-IDF {p['tfidf']*100:5.1f}%  SBERT {p['sbert']*100:5.1f}%  | {a[:45]} <-> {b[:45]}")
    print("\nSentence-BERT is working." if result["padanan"] else "No records to compare.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
