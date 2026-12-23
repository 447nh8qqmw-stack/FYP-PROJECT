"""Text helpers: title normalisation, stop words, chunking and input checks."""
import re
import unicodedata

# Function words only (Malay and English). Topic words such as "sistem",
# "aplikasi" or "pemantauan" are NOT removed: TF-IDF already gives very
# common words a low weight through IDF.
STOP_WORDS = frozenset("""
dan atau serta untuk bagi kepada daripada dari di ke pada dalam oleh dengan yang ini itu
sebagai secara iaitu adalah ialah akan telah boleh dapat tidak bukan juga lebih antara
melalui terhadap tersebut para setiap semua satu
the a an of for and or in on to with by from at as is are be this that using based via
""".split())

# Words found in most project titles. They still count in the percentage,
# but a title is never treated as "related" only because it shares one of them.
GENERIC_TITLE_WORDS = frozenset("""
sistem system aplikasi application app berasaskan based menggunakan using
pembangunan development membangunkan develop projek project
""".split())

_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_LETTER_WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)
# Sentence ends, or a blank line. A single line break (common in OCR text) is
# treated as a space, not as the end of a sentence.
_SENTENCE_RE = re.compile(r"(?<=[.!?;])\s+|\n\s*\n")
_VOWELS = set("aeiouy")


def normalize(text) -> str:
    """NFKC, lower case, collapse spaces (keeps letters, digits, punctuation)."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).casefold()
    return " ".join(text.split())


def title_tokens(text) -> list:
    """Words of a title used by TF-IDF (lower case, stop words removed)."""
    return [w for w in _WORD_RE.findall(normalize(text)) if len(w) > 1 and w not in STOP_WORDS]


def shared_terms(a, b) -> list:
    """Title words that appear in both titles (for the explanation shown to users)."""
    tb = set(title_tokens(b))
    seen, out = set(), []
    for w in title_tokens(a):
        if w in tb and w not in seen:
            seen.add(w)
            out.append(w)
    return out


def split_sentences(text) -> list:
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    parts = [p.strip() for p in _SENTENCE_RE.split(text)]
    return [" ".join(p.split()) for p in parts if p and p.strip()]


def excerpt_sentences(text, max_words: int = 50, min_words: int = 6) -> list:
    """Sentences for the explanation. Long ones are split into word windows;
    very short fragments (e.g. "Hal ini kerana.") are joined to the next sentence."""
    merged, carry = [], ""
    for sentence in split_sentences(text):
        sentence = f"{carry} {sentence}".strip() if carry else sentence
        if len(sentence.split()) < min_words:
            carry = sentence
            continue
        merged.append(sentence)
        carry = ""
    if carry:
        if merged:
            merged[-1] = f"{merged[-1]} {carry}"
        else:
            merged.append(carry)
    out = []
    for sentence in merged:
        words = sentence.split()
        for i in range(0, len(words), max_words):
            out.append(" ".join(words[i:i + max_words]))
    return out


def chunk_text(text, max_words: int = 80) -> list:
    """Group sentences into chunks of at most `max_words` words.

    A single sentence longer than max_words is split into word windows, so no
    part of a long abstract is ever dropped.
    """
    chunks, current, count = [], [], 0
    for sentence in split_sentences(text):
        words = sentence.split()
        if len(words) > max_words:
            if current:
                chunks.append(" ".join(current))
                current, count = [], 0
            for i in range(0, len(words), max_words):
                chunks.append(" ".join(words[i:i + max_words]))
            continue
        if count + len(words) > max_words and current:
            chunks.append(" ".join(current))
            current, count = [], 0
        current.extend(words)
        count += len(words)
    if current:
        chunks.append(" ".join(current))
    return chunks


# ------------------------------------------------------------------ input checks
FIELD_LABELS = {
    "tajuk": "Tajuk Cadangan PSM",
    "objektif": "Objektif Projek",
    "skop": "Skop Projek",
    "konsep": "Konsep Projek",
}
MIN_WORDS = {"tajuk": 3, "objektif": 5, "skop": 5, "konsep": 5}
MIN_CHARS = {"tajuk": 15, "objektif": 30, "skop": 30, "konsep": 30}
MAX_CHARS = {"tajuk": 250, "objektif": 3000, "skop": 3000, "konsep": 3000}


def _looks_meaningless(text) -> str:
    """Return a reason if the text clearly looks like random typing, else "".

    These are simple checks. They catch obvious cases such as "asdf qwer",
    "aaaaaa" or "test test test", but they cannot detect every meaningless text.
    """
    stripped = "".join(text.split())
    if not stripped:
        return "kosong"
    letters = sum(ch.isalpha() for ch in stripped)
    if letters / len(stripped) < 0.6:
        return "terlalu banyak nombor atau simbol"
    if re.search(r"(.)\1{4,}", stripped.casefold()):
        return "aksara yang sama berulang"
    raw_words = _LETTER_WORD_RE.findall(text)
    words = [w.casefold() for w in raw_words]
    if not words:
        return "tiada perkataan"
    if any(len(w) > 30 for w in words):
        return "perkataan terlalu panjang"
    # Acronyms written in capitals (IoT is mixed, NFC, QR, SBERT) are allowed.
    longer = [w.casefold() for w in raw_words
              if len(w) >= 3 and not w.isupper() and not (w[0].isupper() and w[-1].isupper())]
    if longer:
        no_vowel = sum(1 for w in longer if not set(w) & _VOWELS)
        consonant_run = sum(1 for w in longer if re.search(r"[^aeiouy\W\d_]{5,}", w))
        if (no_vowel + consonant_run) / len(longer) > 0.3:
            return "perkataan tidak dikenali"
    if len(words) >= 5 and len(set(words)) / len(words) < 0.4:
        return "perkataan yang sama berulang"
    return ""


def validate_proposal(proposal: dict, category_ids) -> list:
    """Check the five inputs. Returns a list of messages in Bahasa Melayu."""
    errors = []
    for field, label in FIELD_LABELS.items():
        text = " ".join(str(proposal.get(field) or "").split())
        if not text:
            errors.append(f"{label} wajib diisi.")
            continue
        if len(text) > MAX_CHARS[field]:
            errors.append(f"{label} tidak boleh melebihi {MAX_CHARS[field]} aksara.")
            continue
        n_words = len(_LETTER_WORD_RE.findall(text))
        if n_words < MIN_WORDS[field] or len(text) < MIN_CHARS[field]:
            errors.append(f"{label} terlalu ringkas. Sila tulis sekurang-kurangnya "
                          f"{MIN_WORDS[field]} perkataan ({MIN_CHARS[field]} aksara).")
            continue
        reason = _looks_meaningless(text)
        if reason:
            errors.append(f"{label} kelihatan tidak bermakna ({reason}). "
                          "Sila tulis dalam ayat yang jelas.")
    if proposal.get("id_kategori") not in set(category_ids):
        errors.append("Sila pilih Kategori Projek.")
    return errors
