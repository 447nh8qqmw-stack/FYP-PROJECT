"""psm_similarity - hybrid TF-IDF + Sentence-BERT similarity for the PSM archive.

    TF-IDF          proposed title    vs historical titles (TAJUK table)
    Sentence-BERT   objektif + skop + konsep  vs  ABSTRAK_BM
    Final score     0.40 x TF-IDF + 0.60 x SBERT  (provisional, see config.py)

Student proposals and results are handled in memory only. The only file this
package writes is the archive embedding cache in model_cache/, which contains
historical abstracts only.
"""
from .config import SimilarityConfig
from .engine import (EmptyArchiveError, ModelUnavailableError, SimilarityEngine,
                     SentenceBertEncoder)
from .text import validate_proposal

__all__ = ["SimilarityConfig", "SimilarityEngine", "SentenceBertEncoder",
           "EmptyArchiveError", "ModelUnavailableError", "validate_proposal"]
