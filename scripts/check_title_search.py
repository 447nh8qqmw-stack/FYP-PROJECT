"""Check the Pensyarah "Cari Tajuk" from the terminal.

    python scripts/check_title_search.py "sistem tempahan"

Shows the key words of your title, the related words taken from
psm_similarity/sinonim.py, and for every listed archive title the words that
matched and its percentage (TF-IDF + Sentence-BERT, title <-> title).
Nothing is written to the database; the typed title is not stored.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psm_database import connect
from psm_database.config import get_db_path
from psm_similarity import ModelUnavailableError, SimilarityEngine


def main() -> int:
    if len(sys.argv) < 2:
        print('Usage: python scripts/check_title_search.py "tajuk anda"')
        return 1
    title = " ".join(sys.argv[1:])
    engine = SimilarityEngine()
    conn = connect(get_db_path(), readonly=True)
    try:
        result = engine.search_titles(conn, title)
    except ModelUnavailableError as exc:
        print(f"Sentence-BERT could not be loaded: {exc}")
        return 1
    finally:
        conn.close()
    print(f"Title         : {title}")
    print(f"Key words     : {', '.join(result['kata_kunci']) or '(none)'}")
    print(f"Generic words : {', '.join(result['kata_umum']) or '(none)'}  (never enough on their own)")
    print(f"Related words : {', '.join(result['kata_seerti']) or '(none)'}  (from psm_similarity/sinonim.py)\n")
    for h in result["padanan"]:
        t = h["pasangan_tajuk"]
        why = ", ".join(h["perkataan_sama"] + [f"{p['kata_anda']}->{p['kata_tajuk']}" for p in h["perkataan_seerti"]])
        print(f"{h['kedudukan']:>2}. {h['skor']*100:5.1f}%  (TF-IDF {t['tfidf']:.2f}, SBERT {t['sbert']:.2f})  "
              f"{h['tajuk'][:65]}  <- {why}")
    print(f"\n{len(result['padanan'])} of {result['bilangan_dibandingkan']} titles listed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
