from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sentence_transformers import SentenceTransformer, util

from psm_database import db_session, records


def load_records():
    with db_session(readonly=True) as conn:
        return records.fetch_archive(conn)


def check_similarity(query_title: str, query_abstract: str, top_k: int = 3):
    archive = load_records()
    if not archive:
        print("Database is empty.")
        return

    # 1. TF-IDF similarity on titles (TAJUK)
    titles = [r["tajuk"] for r in archive]
    vectorizer = TfidfVectorizer(lowercase=True)
    tfidf_matrix = vectorizer.fit_transform(titles + [query_title])
    title_scores = cosine_similarity(tfidf_matrix[-1:], tfidf_matrix[:-1])[0]

    # 2. Sentence-BERT similarity on abstracts (supports both Malay and English)
    model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    abstracts = [
        ((r.get("abstrak_bm") or "") + " " + (r.get("abstrak_bi") or "")).strip()
        for r in archive
    ]

    query_emb = model.encode(query_abstract, convert_to_tensor=True)
    archive_embs = model.encode(abstracts, convert_to_tensor=True)
    abstract_scores = util.cos_sim(query_emb, archive_embs)[0].cpu().tolist()

    # 3. Combine scores (35% title + 65% abstract) and rank
    results = []
    for i, rec in enumerate(archive):
        t_sim = float(title_scores[i])
        a_sim = float(abstract_scores[i]) if abstracts[i] else 0.0
        combined = 0.35 * t_sim + 0.65 * a_sim
        results.append((combined, t_sim, a_sim, rec))

    results.sort(key=lambda x: x[0], reverse=True)

    print(f"\nQuery Title: {query_title}")
    print("-" * 60)
    for combined, t_sim, a_sim, rec in results[:top_k]:
        print(
            f"[{combined * 100:5.1f}%] {rec['tajuk']} "
            f"({rec['kategori']}, {rec['tahun'] or 'N/A'})"
        )
        print(f"         Title TF-IDF: {t_sim * 100:.1f}% | Abstract SBERT: {a_sim * 100:.1f}%")


if __name__ == "__main__":
    sample_title = "Sistem Pemantauan Kelembapan Tanah IoT Untuk Tanaman"
    sample_abstract = (
        "Projek ini membangunkan sistem berasaskan IoT untuk mengesan suhu dan "
        "kelembapan tanaman secara masa nyata serta memberi amaran kepada pengguna."
    )
    check_similarity(sample_title, sample_abstract)