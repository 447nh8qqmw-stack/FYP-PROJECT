"""Settings for the similarity analysis.

All values are experimental starting points that must be evaluated with real
PSM records before they are finalised (Chapter 4/5 of the thesis). Change them
here only - nothing else in the code needs to change, and ordinary users never
see these settings.
"""
import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


@dataclass(frozen=True)
class SimilarityConfig:
    """Method (PSM1 flowchart): four text pairs per historical record

        1. Tajuk cadangan  <-> Tajuk rekod
        2. Objektif        <-> Abstrak BM
        3. Skop            <-> Abstrak BM
        4. Konsep          <-> Abstrak BM

    Each pair:   S_pair     = weight_tfidf x TF-IDF + weight_sbert x SBERT   (method weights)
    Content:     S_kandungan = mean(S_objektif, S_skop, S_konsep)
    Overall:     S_akhir    = weight_title x S_tajuk + weight_content x S_kandungan (field weights)
    """
    # Method weights (applied to every pair)
    weight_tfidf: float = 0.40
    weight_sbert: float = 0.60

    # Field weights
    weight_title: float = 0.40
    weight_content: float = 0.60

    # ---- Pensyarah "Cari Tajuk" (only a title is typed) ----------------
    # The typed title is compared with each record's TITLE and ABSTRACT:
    #   S_tajuk   = search_weight_tfidf x TF-IDF + search_weight_sbert x SBERT   (title <-> title)
    #   S_abstrak = search_weight_tfidf x TF-IDF + search_weight_sbert x SBERT   (title <-> abstract;
    #               SBERT uses the abstract sentence closest to the typed title)
    #   S_akhir   = search_weight_title x S_tajuk + search_weight_abstract x S_abstrak
    # A short title shares few exact words with other titles and almost none
    # with a long abstract, so meaning (SBERT) gets more weight here than in
    # the five-field student check. Provisional: evaluate before finalising.
    search_weight_tfidf: float = 0.30
    search_weight_sbert: float = 0.70
    search_weight_title: float = 0.60
    search_weight_abstract: float = 0.40

    top_k: int = 5

    # False = compare with ALL categories (cross-category similarity is kept);
    # the selected category is only used to order records with equal scores.
    same_category_only: bool = False

    # Phase 1 uses Malay abstracts only. Set True later, when English
    # abstracts are collected, to also use ABSTRAK_BI (each record counted once).
    use_english_abstract: bool = False

    # Pretrained model (not trained or fine-tuned here). PSM_SBERT_MODEL can
    # point to another model name or to a local folder containing the model.
    model_name: str = os.environ.get("PSM_SBERT_MODEL", DEFAULT_MODEL)

    # Long texts are split into sentence groups of at most this many words, so
    # nothing is silently cut off by the model's 128-token limit.
    chunk_max_words: int = 80

    # Abstract sentences longer than this are split when looking for the single
    # sentence shown to the user as an explanation.
    excerpt_max_words: int = 50

    # TF-IDF settings (titles and abstracts use separate vectorizers).
    tfidf_ngram_max: int = 2          # unigrams + bigrams
    tfidf_sublinear_tf: bool = True

    # Cache of historical abstract embeddings only (never student input).
    cache_dir: Path = Path(os.environ.get("PSM_MODEL_CACHE", PROJECT_ROOT / "model_cache"))

    # Two records whose final scores are equal to this many decimals are
    # treated as a tie, and the one in the selected category is listed first.
    tie_decimals: int = 4

    def __post_init__(self):
        if abs(self.weight_tfidf + self.weight_sbert - 1.0) > 1e-9:
            raise ValueError("weight_tfidf + weight_sbert must equal 1.0")
        if abs(self.weight_title + self.weight_content - 1.0) > 1e-9:
            raise ValueError("weight_title + weight_content must equal 1.0")
        if abs(self.search_weight_tfidf + self.search_weight_sbert - 1.0) > 1e-9:
            raise ValueError("search_weight_tfidf + search_weight_sbert must equal 1.0")
        if abs(self.search_weight_title + self.search_weight_abstract - 1.0) > 1e-9:
            raise ValueError("search_weight_title + search_weight_abstract must equal 1.0")
