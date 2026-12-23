"""Hybrid TF-IDF + Sentence-BERT similarity engine (PSM1 flowchart, four pairs).

For every historical record, four text pairs are compared:

    1. Tajuk cadangan  <-> Tajuk rekod      (TF-IDF fitted on titles)
    2. Objektif        <-> Abstrak BM       (TF-IDF fitted on abstracts)
    3. Skop            <-> Abstrak BM
    4. Konsep          <-> Abstrak BM

Each pair gets a TF-IDF cosine score AND a Sentence-BERT cosine score, both
limited to 0..1, then:

    S_pair      = 0.4 x TF-IDF + 0.6 x SBERT                 (method weights)
    S_kandungan = (S_objektif + S_skop + S_konsep) / 3
    S_akhir     = 0.4 x S_tajuk + 0.6 x S_kandungan          (field weights)

Records are sorted by S_akhir; equal scores put the selected category first;
the top five are returned. Weights are provisional (see config.py).

Before every analysis the archive is re-read. If any record was added, edited
or deleted (in the web system OR the standalone OCR tool) both TF-IDF models
are re-fitted and Sentence-BERT embeddings are updated only for new or edited
titles/abstracts (cache keyed by ID_REKOD_PSM). The proposal and the results
are returned to the caller and never stored.
"""
import hashlib
import json
import os
import threading
import time
from pathlib import Path

import numpy as np

from . import text as T
from .config import SimilarityConfig

CACHE_VERSION = 3
FIELDS = ("objektif", "skop", "konsep")


class ModelUnavailableError(RuntimeError):
    """Sentence-BERT could not be loaded (package missing, no download, ...)."""


class EmptyArchiveError(RuntimeError):
    """There are no historical records with a usable abstract."""


# ----------------------------------------------------------------- encoder
class SentenceBertEncoder:
    """Wraps the pretrained sentence-transformers model (loaded on first use)."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise ModelUnavailableError(
                    "Pakej sentence-transformers belum dipasang. Jalankan: "
                    "pip install -r requirements-nlp.txt") from exc
            try:
                self._model = SentenceTransformer(self.model_name, device="cpu")
            except Exception as exc:  # network, disk, corrupted download...
                raise ModelUnavailableError(
                    f"Model Sentence-BERT '{self.model_name}' tidak dapat dimuatkan: {exc}") from exc
            return self._model

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def encode(self, texts) -> np.ndarray:
        model = self._load()
        vectors = model.encode(list(texts), batch_size=16, convert_to_numpy=True,
                               normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)


def _unit(v: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(v))
    return v / norm if norm > 0 else v


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _clip(x) -> float:
    return float(min(1.0, max(0.0, float(x))))


def _count_phrase(tokens: list, phrase: str) -> int:
    """How many times a word (or a multi-word phrase) occurs in a token list."""
    words = phrase.split()
    n = len(words)
    return sum(1 for i in range(len(tokens) - n + 1) if tokens[i:i + n] == words) if n else 0


def _title_for_sbert(title: str) -> str:
    # Archive titles are often in CAPITALS; the model reads lower case better.
    # Both sides are lower-cased so they are treated the same way.
    return " ".join(str(title or "").split()).lower()


# ------------------------------------------------------------ TF-IDF index
class TfidfIndex:
    """A TF-IDF vectorizer fitted on one corpus (titles OR abstracts)."""

    def __init__(self, ngram_max: int, sublinear: bool):
        self.ngram_max, self.sublinear = ngram_max, sublinear
        self.vectorizer, self.matrix, self.idf_oov, self.size = None, None, 1.0, 0

    def fit(self, texts) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.preprocessing import normalize as l2_normalize

        self.size = len(texts)
        if not texts:
            self.vectorizer, self.matrix = None, None
            return
        self.vectorizer = TfidfVectorizer(
            tokenizer=T.title_tokens, preprocessor=None, lowercase=False, token_pattern=None,
            ngram_range=(1, self.ngram_max), sublinear_tf=self.sublinear, norm=None, smooth_idf=True)
        try:
            raw = self.vectorizer.fit_transform(texts)
        except ValueError:  # every text empty after stop-word removal
            self.vectorizer, self.matrix = None, None
            return
        self.matrix = l2_normalize(raw)
        # IDF that a term never seen in the corpus would get (document frequency 0)
        self.idf_oov = float(np.log((1 + len(texts)) / 1) + 1)

    def weights(self, text: str) -> dict:
        """TF-IDF weights of one text; terms unseen in the corpus get the
        highest IDF (document frequency 0) instead of being dropped."""
        if self.vectorizer is None:
            return {}
        vocab, idf = self.vectorizer.vocabulary_, self.vectorizer.idf_
        counts = {}
        for term in self.vectorizer.build_analyzer()(text):
            counts[term] = counts.get(term, 0) + 1
        return {t: ((1 + np.log(c)) if self.sublinear else c) * (idf[vocab[t]] if t in vocab else self.idf_oov)
                for t, c in counts.items()}

    def pair_score(self, a: str, b: str) -> float:
        """TF-IDF cosine similarity of two texts outside the corpus."""
        wa, wb = self.weights(a), self.weights(b)
        na = np.sqrt(sum(v * v for v in wa.values()))
        nb = np.sqrt(sum(v * v for v in wb.values()))
        if not na or not nb:
            return 0.0
        return float(sum(v * wb.get(t, 0.0) for t, v in wa.items()) / (na * nb))

    def scores(self, query: str) -> np.ndarray:
        """Cosine similarity of `query` with every fitted text (0..1).

        The query is transformed with the SAME fitted vectorizer. Query terms
        that never appear in the corpus still count towards the query length,
        so a query is not judged only by the few words the corpus knows.
        """
        if self.vectorizer is None:
            return np.zeros(self.size)
        q = self.vectorizer.transform([query])
        known_sq = float(q.multiply(q).sum())
        vocab = self.vectorizer.vocabulary_
        counts = {}
        for term in self.vectorizer.build_analyzer()(query):
            if term not in vocab:
                counts[term] = counts.get(term, 0) + 1
        oov_sq = sum(((1 + np.log(c)) if self.sublinear else c) ** 2 * self.idf_oov ** 2
                     for c in counts.values())
        norm = np.sqrt(known_sq + oov_sq)
        if norm == 0:
            return np.zeros(self.size)
        return np.clip((self.matrix @ q.T).toarray().ravel() / norm, 0.0, 1.0)


# ------------------------------------------------------------------ engine
class SimilarityEngine:
    def __init__(self, config: SimilarityConfig = None, encoder=None):
        self.config = config or SimilarityConfig()
        self.encoder = encoder or SentenceBertEncoder(self.config.model_name)
        self._lock = threading.RLock()
        self._fingerprint = None
        self._records = []        # every archive record (title TF-IDF rows)
        self._eligible = []       # records with an abstract (abstract TF-IDF rows)
        self._title_index = TfidfIndex(self.config.tfidf_ngram_max, self.config.tfidf_sublinear_tf)
        self._content_index = TfidfIndex(self.config.tfidf_ngram_max, self.config.tfidf_sublinear_tf)
        self._emb = {}            # id_rekod_psm -> cached embeddings
        self.last_refresh = {}

    # ----------------------------------------------------------- archive
    def _content_text(self, rec) -> str:
        """Historical content (Malay abstract in this phase)."""
        parts = [rec.get("abstrak_bm") or ""]
        if self.config.use_english_abstract:
            parts.append(rec.get("abstrak_bi") or "")
        return "\n\n".join(p.strip() for p in parts if p and p.strip())

    @staticmethod
    def load_archive(conn) -> list:
        rows = conn.execute(
            "SELECT r.ID_REKOD_PSM, t.TAJUK, r.ID_KATEGORI, k.NAMA_KATEGORI, r.TAHUN, "
            "       r.ABSTRAK_BM, r.ABSTRAK_BI "
            "FROM REKOD_PSM r JOIN TAJUK t ON t.ID_TAJUK = r.ID_TAJUK "
            "JOIN KATEGORI k ON k.ID_KATEGORI = r.ID_KATEGORI "
            "ORDER BY r.ID_REKOD_PSM"
        ).fetchall()
        return [{"id_rekod_psm": r[0], "tajuk": r[1], "id_kategori": r[2], "kategori": r[3],
                 "tahun": r[4], "abstrak_bm": r[5], "abstrak_bi": r[6]} for r in rows]

    def _fingerprint_of(self, archive) -> str:
        h = hashlib.sha256()
        c = self.config
        h.update(f"{c.model_name}|{c.use_english_abstract}|{c.chunk_max_words}|{c.excerpt_max_words}|"
                 f"{c.excerpt_min_words}".encode())
        for r in archive:
            h.update(json.dumps([r["id_rekod_psm"], r["tajuk"], r["id_kategori"], r["kategori"],
                                 r["tahun"], self._content_text(r)], ensure_ascii=False).encode())
        return h.hexdigest()

    # ------------------------------------------------------------ refresh
    def refresh(self, conn, force: bool = False) -> dict:
        """Bring both TF-IDF models and the embeddings in line with the database.
        Cheap when nothing changed (one query + one hash)."""
        with self._lock:
            archive = self.load_archive(conn)
            fingerprint = self._fingerprint_of(archive)
            if not force and fingerprint == self._fingerprint:
                return {"changed": False, "records": len(self._records), "encoded": 0, "encoded_titles": 0}
            started = time.time()
            eligible = [r for r in archive if self._content_text(r)]
            self._title_index.fit([r["tajuk"] for r in archive])
            self._content_index.fit([self._content_text(r) for r in eligible])
            encoded, encoded_titles = self._update_embeddings(eligible)
            self._records, self._eligible = archive, eligible
            self._fingerprint = fingerprint
            self.last_refresh = {"changed": True, "records": len(archive), "eligible": len(eligible),
                                 "encoded": encoded, "encoded_titles": encoded_titles,
                                 "seconds": round(time.time() - started, 2)}
            return self.last_refresh

    # --------------------------------------------------- embedding cache
    def _cache_path(self) -> Path:
        slug = "".join(ch if ch.isalnum() else "_" for ch in self.config.model_name)[-80:]
        return Path(self.config.cache_dir) / f"sbert_arkib_{slug}.npz"

    def _cache_settings(self) -> dict:
        return {"version": CACHE_VERSION, "model": self.config.model_name,
                "chunk_max_words": self.config.chunk_max_words,
                "excerpt_max_words": self.config.excerpt_max_words,
                "excerpt_min_words": self.config.excerpt_min_words}

    def _read_cache(self) -> dict:
        path = self._cache_path()
        if not path.exists():
            return {}
        try:
            with np.load(path, allow_pickle=False) as data:
                meta = json.loads(str(data["meta"]))
                chunk_m, sent_m, title_m = data["chunk"], data["sent"], data["title"]
            if any(meta.get(k) != v for k, v in self._cache_settings().items()):
                return {}
            out = {}
            for e in meta["entries"]:
                chunk_emb = chunk_m[e["c0"]:e["c1"]]
                out[int(e["id"])] = {
                    "hash": e["hash"], "title_hash": e["title_hash"],
                    "chunks": e["chunks"], "chunk_emb": chunk_emb, "doc_emb": _unit(chunk_emb.mean(axis=0)),
                    "sentences": e["sentences"], "sent_emb": sent_m[e["s0"]:e["s1"]],
                    "title_emb": title_m[e["t"]],
                }
            return out
        except Exception:
            return {}  # unreadable or old cache: rebuild it

    def _write_cache(self) -> None:
        path = self._cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        entries, chunks, sents, titles = [], [], [], []
        c_off = s_off = 0
        for rid in sorted(self._emb):
            e = self._emb[rid]
            nc, ns = len(e["chunk_emb"]), len(e["sent_emb"])
            entries.append({"id": rid, "hash": e["hash"], "title_hash": e["title_hash"],
                            "chunks": e["chunks"], "sentences": e["sentences"],
                            "c0": c_off, "c1": c_off + nc, "s0": s_off, "s1": s_off + ns,
                            "t": len(titles)})
            chunks.append(e["chunk_emb"])
            sents.append(e["sent_emb"])
            titles.append(e["title_emb"])
            c_off += nc
            s_off += ns
        stack = lambda blocks: (np.vstack(blocks).astype(np.float32) if blocks
                                else np.zeros((0, 1), np.float32))
        meta = dict(self._cache_settings(), entries=entries)
        tmp = path.with_name(path.stem + ".tmp.npz")
        np.savez(tmp, chunk=stack(chunks), sent=stack(sents),
                 title=stack([t[None, :] for t in titles]),
                 meta=np.array(json.dumps(meta, ensure_ascii=False)))
        os.replace(tmp, path)

    def _update_embeddings(self, eligible):
        """Reuse cached embeddings; encode only new or changed titles/abstracts."""
        if not self._emb:
            self._emb = self._read_cache()
        jobs = []  # (rid, kind, payload)
        new_emb = {}
        for r in eligible:
            rid = r["id_rekod_psm"]
            content = self._content_text(r)
            title = _title_for_sbert(r["tajuk"])
            old = self._emb.get(rid)
            entry = dict(old) if old else {}
            if not old or old["hash"] != _sha(content):
                entry.update(hash=_sha(content),
                             chunks=T.chunk_text(content, self.config.chunk_max_words),
                             sentences=T.excerpt_sentences(content, self.config.excerpt_max_words,
                                                           self.config.excerpt_min_words))
                jobs.append((rid, "content"))
            if not old or old["title_hash"] != _sha(title):
                entry.update(title_hash=_sha(title), title_text=title)
                jobs.append((rid, "title"))
            new_emb[rid] = entry

        texts, plan = [], []
        for rid, kind in jobs:
            e = new_emb[rid]
            if kind == "content":
                plan.append((rid, "chunk", len(texts), len(texts) + len(e["chunks"])))
                texts.extend(e["chunks"])
                plan.append((rid, "sent", len(texts), len(texts) + len(e["sentences"])))
                texts.extend(e["sentences"])
            else:
                plan.append((rid, "title", len(texts), len(texts) + 1))
                texts.append(e["title_text"])
        if texts:
            vectors = self.encoder.encode(texts)
            for rid, part, a, b in plan:
                e = new_emb[rid]
                if part == "chunk":
                    e["chunk_emb"] = vectors[a:b]
                    e["doc_emb"] = _unit(vectors[a:b].mean(axis=0))
                elif part == "sent":
                    e["sent_emb"] = vectors[a:b]
                else:
                    e["title_emb"] = vectors[a]
        for e in new_emb.values():
            e.pop("title_text", None)

        removed = set(self._emb) - set(new_emb)
        self._emb = new_emb
        if jobs or removed:
            self._write_cache()
        return (sum(1 for _, k in jobs if k == "content"), sum(1 for _, k in jobs if k == "title"))

    # ----------------------------------------------------------- scoring
    def _pair(self, tfidf, sbert) -> dict:
        tfidf, sbert = _clip(tfidf), _clip(sbert)
        return {"tfidf": tfidf, "sbert": sbert,
                "hibrid": self.config.weight_tfidf * tfidf + self.config.weight_sbert * sbert}

    def _encode_proposal(self, proposal):
        """One encoder call: the title plus every chunk of objektif, skop, konsep."""
        title = _title_for_sbert(proposal["tajuk"])
        texts, spans = [title], {}
        for f in FIELDS:
            chunks = T.chunk_text(proposal.get(f) or "", self.config.chunk_max_words) or [""]
            spans[f] = (len(texts), len(texts) + len(chunks))
            texts.extend(chunks)
        vectors = self.encoder.encode(texts)
        return vectors[0], {f: _unit(vectors[a:b].mean(axis=0)) for f, (a, b) in spans.items()}

    def title_similarity(self, title_a: str, title_b: str) -> dict:
        """TF-IDF and SBERT similarity of two titles (for checking / the thesis),
        using the TF-IDF model fitted on the archive titles."""
        with self._lock:
            tfidf = self._title_index.pair_score(title_a, title_b)
            ea, eb = self.encoder.encode([_title_for_sbert(title_a), _title_for_sbert(title_b)])
            return self._pair(tfidf, float(ea @ eb))

    def _generic_words(self, field: str = "tajuk") -> set:
        """GENERIC_TITLE_WORDS plus any word found in too many archive titles
        (field="tajuk") or abstracts (field="abstrak"), e.g. "pengguna", "data"."""
        counts = {}
        for r in self._records:
            text = r["tajuk"] if field == "tajuk" else self._content_text(r)
            for w in set(T.title_tokens(text)):
                counts[w] = counts.get(w, 0) + 1
        n = max(1, len(self._records))
        common = {w for w, c in counts.items() if c / n >= self.config.search_generic_ratio and n >= 5}
        return set(T.GENERIC_TITLE_WORDS) | common

    def search_titles(self, conn, title: str, top_k=None, id_kategori=None, tahun=None) -> dict:
        """Pensyarah "Cari Tajuk".

        A record is RELATED (and returned) only if its TITLE or ABSTRACT contains
          * one of the typed key words (exact word, as TF-IDF sees it), or
          * a word from the same group in sinonim.py (e.g. tempahan = reservasi).
        Generic words never count on their own: "sistem", "aplikasi", ... and
        words found in too many titles / abstracts ("pengguna", "data", ...).
        Listed records are ordered by their percentage (title AND abstract):
            S_tajuk   = w_tfidf x TF-IDF(key words, title)    + w_sbert x SBERT(typed, title)
            S_abstrak = w_tfidf x TF-IDF(key words, abstract) + w_sbert x SBERT(typed, closest abstract sentence)
            S         = w_title x S_tajuk + w_abstract x S_abstrak      (weights: config.py search_weight_*)
        TF-IDF (the words) uses the typed key words only - generic words are left out.
        SBERT (the meaning) uses the whole typed title.
        Kategori and tahun are filters. Nothing is stored.
        """
        from .sinonim import SINONIM

        started = time.time()
        cfg = self.config
        wt, ws = cfg.search_weight_tfidf, cfg.search_weight_sbert
        with self._lock:
            self.refresh(conn)
            candidates = [r for r in self._eligible if r["id_rekod_psm"] in self._emb]
            if id_kategori is not None:
                candidates = [r for r in candidates if r["id_kategori"] == id_kategori]
            if tahun is not None:
                candidates = [r for r in candidates if r["tahun"] == tahun]
            generic = self._generic_words()
            query_keys = [w for w in dict.fromkeys(T.title_tokens(title)) if w not in generic]
            query_text = f' {" ".join(T.title_tokens(title))} '
            # synonym groups that the typed title belongs to -> {group word: typed word}
            related_words = {}
            for group in SINONIM:
                typed = sorted((w for w in group if f" {w} " in query_text), key=lambda w: (-len(w), w))
                if typed:
                    for other in group:
                        if other not in typed and other not in generic and \
                                not any(f" {other} " in f" {t} " for t in typed):
                            related_words.setdefault(other, typed[0])
            base = {"padanan": [], "bilangan_dibandingkan": len(candidates), "bilangan_berkaitan": 0,
                    "kata_kunci": query_keys, "kata_umum": [w for w in T.title_tokens(title) if w in generic],
                    "kata_seerti": sorted(related_words), "pemberat_kaedah": (wt, ws),
                    "pemberat_medan": (cfg.search_weight_title, cfg.search_weight_abstract)}
            if not candidates or not query_keys:
                base["masa_saat"] = round(time.time() - started, 2)
                return base

            all_index = {r["id_rekod_psm"]: i for i, r in enumerate(self._records)}
            elig_index = {r["id_rekod_psm"]: i for i, r in enumerate(self._eligible)}
            # TF-IDF uses the key words only, so a generic word such as "sistem"
            # does not add points to every title that also says "sistem".
            key_text = " ".join(w for w in T.title_tokens(title) if w not in generic)
            title_tfidf = self._title_index.scores(key_text)
            abstract_tfidf = self._content_index.scores(key_text)
            q = self.encoder.encode([_title_for_sbert(title)])[0]
            hits = []
            generic_abstract = self._generic_words("abstrak")
            for r in candidates:
                rid = r["id_rekod_psm"]
                title_tokens = T.title_tokens(r["tajuk"])
                abstract_tokens = T.title_tokens(self._content_text(r))
                title_text = f' {" ".join(title_tokens)} '
                abstract_text = f' {" ".join(abstract_tokens)} '
                matches = []
                wanted = [(w, w, "sama") for w in query_keys] + \
                         [(other, typed, "seerti") for other, typed in related_words.items()]
                for kata, kata_anda, jenis in wanted:
                    if any(kata != m["kata"] and kata in m["kata"].split() or m["kata"] in kata.split()
                           for m in matches):
                        continue      # "kod qr" when "qr" already matched (or the other way round)
                    in_title = f" {kata} " in title_text
                    in_abstract = f" {kata} " in abstract_text and (in_title or kata not in generic_abstract)
                    if not (in_title or in_abstract):
                        continue
                    sentence = next((x for x in self._emb[rid]["sentences"]
                                     if f" {kata} " in f' {" ".join(T.title_tokens(x))} '), None) if in_abstract else None
                    matches.append({"kata": kata, "kata_anda": kata_anda, "jenis": jenis,
                                    "dalam_tajuk": in_title, "dalam_abstrak": in_abstract, "ayat": sentence,
                                    "kali_tajuk": _count_phrase(title_tokens, kata) if in_title else 0,
                                    "kali_abstrak": _count_phrase(abstract_tokens, kata) if in_abstract else 0})
                if not matches:
                    continue          # not related: not shown
                e = self._emb[rid]
                tajuk = {"tfidf": _clip(title_tfidf[all_index[rid]]), "sbert": _clip(e["title_emb"] @ q)}
                tajuk["hibrid"] = wt * tajuk["tfidf"] + ws * tajuk["sbert"]
                sent_scores = e["sent_emb"] @ q
                best = int(np.argmax(sent_scores))
                abstrak = {"tfidf": _clip(abstract_tfidf[elig_index[rid]]),
                           "sbert": _clip(float(sent_scores[best])), "ayat": e["sentences"][best]}
                abstrak["hibrid"] = wt * abstrak["tfidf"] + ws * abstrak["sbert"]
                skor = cfg.search_weight_title * tajuk["hibrid"] + cfg.search_weight_abstract * abstrak["hibrid"]
                hits.append({
                    "id_rekod_psm": rid, "tajuk": r["tajuk"], "id_kategori": r["id_kategori"],
                    "kategori": r["kategori"], "tahun": r["tahun"],
                    "abstrak_bm": r["abstrak_bm"], "abstrak_bi": r["abstrak_bi"],
                    "skor": skor, "pasangan_tajuk": tajuk, "pasangan_abstrak": abstrak,
                    "pemberat_kaedah": (wt, ws),
                    "pemberat_medan": (cfg.search_weight_title, cfg.search_weight_abstract),
                    "perkataan_sama": [m["kata"] for m in matches if m["jenis"] == "sama"],
                    "perkataan_seerti": [{"kata_anda": m["kata_anda"], "kata_tajuk": m["kata"]}
                                         for m in matches if m["jenis"] == "seerti"],
                    "padanan_perkataan": matches,
                    "dalam_tajuk": any(m["dalam_tajuk"] for m in matches),
                    "berkaitan": True,
                })
            hits.sort(key=lambda h: (-round(h["skor"], cfg.tie_decimals), h["id_rekod_psm"]))
            top = hits if top_k is None else hits[: max(1, int(top_k))]
            for rank, h in enumerate(top, start=1):
                h["kedudukan"] = rank
            base.update(padanan=top, bilangan_berkaitan=len(hits), masa_saat=round(time.time() - started, 2))
            return base

    def analyse(self, conn, proposal: dict) -> dict:
        """Return the top matches for one proposal (nothing is written to the DB)."""
        started = time.time()
        cfg = self.config
        with self._lock:
            refresh = self.refresh(conn)
            id_kategori = proposal.get("id_kategori")
            candidates = [r for r in self._eligible if r["id_rekod_psm"] in self._emb]
            if cfg.same_category_only:
                candidates = [r for r in candidates if r["id_kategori"] == id_kategori]
            if not candidates:
                raise EmptyArchiveError("Tiada rekod PSM tersedia untuk analisis persamaan.")

            all_index = {r["id_rekod_psm"]: i for i, r in enumerate(self._records)}
            elig_index = {r["id_rekod_psm"]: i for i, r in enumerate(self._eligible)}
            title_tfidf = self._title_index.scores(proposal["tajuk"])
            content_tfidf = {f: self._content_index.scores(proposal.get(f) or "") for f in FIELDS}
            q_title, q_fields = self._encode_proposal(proposal)
            # Whole proposal content (objektif + skop + konsep together), used
            # only to pick the explanation sentence shown to the user.
            q_content = _unit(np.mean([q_fields[f] for f in FIELDS], axis=0))

            matches = []
            for r in candidates:
                rid = r["id_rekod_psm"]
                e = self._emb[rid]
                tajuk = self._pair(title_tfidf[all_index[rid]], e["title_emb"] @ q_title)
                medan = {f: self._pair(content_tfidf[f][elig_index[rid]], e["doc_emb"] @ q_fields[f])
                         for f in FIELDS}
                kandungan = sum(medan[f]["hibrid"] for f in FIELDS) / len(FIELDS)
                akhir = cfg.weight_title * tajuk["hibrid"] + cfg.weight_content * kandungan

                # Explanation: the abstract sentence closest in meaning to the
                # whole proposal content (objektif, skop and konsep together).
                s_idx = int(np.argmax(e["sent_emb"] @ q_content))
                matches.append({
                    "id_rekod_psm": rid, "tajuk": r["tajuk"],
                    "id_kategori": r["id_kategori"], "kategori": r["kategori"], "tahun": r["tahun"],
                    "abstrak_bm": r["abstrak_bm"], "abstrak_bi": r["abstrak_bi"],
                    "skor_akhir": akhir, "skor_tajuk": tajuk["hibrid"], "skor_kandungan": kandungan,
                    "pasangan_tajuk": tajuk, "pasangan_medan": medan,
                    "kategori_sama": r["id_kategori"] == id_kategori,
                    "istilah_sepadan": T.shared_terms(proposal["tajuk"], r["tajuk"]),
                    "ayat_hampir": e["sentences"][s_idx],
                })
            d = cfg.tie_decimals
            matches.sort(key=lambda m: (-round(m["skor_akhir"], d), not m["kategori_sama"],
                                        -m["skor_kandungan"], m["id_rekod_psm"]))
            top = matches[: cfg.top_k]
            for rank, m in enumerate(top, start=1):
                m["kedudukan"] = rank

            return {
                "padanan": top,
                "bilangan_dibandingkan": len(candidates),
                "bilangan_arkib": len(self._records),
                "tanpa_abstrak": len(self._records) - len(self._eligible),
                "pemberat_kaedah": (cfg.weight_tfidf, cfg.weight_sbert),
                "pemberat_medan": (cfg.weight_title, cfg.weight_content),
                "model": cfg.model_name,
                "semua_kategori": not cfg.same_category_only,
                "dikemas_kini": refresh.get("changed", False),
                "masa_saat": round(time.time() - started, 2),
            }
