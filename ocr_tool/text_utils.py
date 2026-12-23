"""Text clean-up helpers for OCR output (no OCR or database code here)."""
import re
from dataclasses import dataclass, field

_HEADING = re.compile(r"^[ \t]*(?P<h>abstrak|abstract)[ \t]*[:.\-\u2013\u2014]?[ \t]*$",
                      re.IGNORECASE | re.MULTILINE)
# Headings that normally come right after the abstracts in a PSM report.
_STOP = re.compile(
    r"^[ \t]*(penghargaan|acknowledg(?:e)?ments?|kandungan|table\s+of\s+contents|contents|"
    r"senarai\b.*|list\s+of\s+(?:tables|figures|abbreviations)|isi\s+kandungan|"
    r"bab\s*\d.*|chapter\s*\d.*|pendahuluan|introduction)[ \t]*$",
    re.IGNORECASE | re.MULTILINE)

_MS_WORDS = {"yang", "dan", "untuk", "dengan", "ini", "adalah", "pada", "dalam", "kepada",
             "akan", "oleh", "dari", "juga", "atau", "telah", "boleh", "bagi", "serta", "itu",
             "sebagai", "tidak", "secara", "kajian", "projek", "pengguna"}
_EN_WORDS = {"the", "and", "of", "to", "is", "for", "with", "this", "in", "that", "are", "be",
             "by", "on", "as", "an", "it", "from", "which", "can", "will", "was", "were"}


def word_count(text) -> int:
    return len(re.findall(r"\w+", text or ""))


def clean_ocr_text(text: str, join_hyphenation: bool = True) -> str:
    """Turn raw OCR output into tidy paragraphs.

    * removes form-feed / soft-hyphen / non-breaking-space characters;
    * joins lines that belong to the same paragraph;
    * (optional) joins words split by a hyphen at the end of a line;
    * keeps blank-line paragraph breaks.
    """
    if not text:
        return ""
    text = (text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n\n")
            .replace("\u00ad", "").replace("\u00a0", " ").replace("\u200b", ""))
    paragraphs = []
    for block in re.split(r"\n\s*\n", text):
        merged = ""
        for line in (ln.strip() for ln in block.split("\n")):
            if not line:
                continue
            if not merged:
                merged = line
            elif (join_hyphenation and merged.endswith("-") and len(merged) > 1
                  and merged[-2].isalpha() and line[0].islower()):
                merged = merged[:-1] + line
            else:
                merged += " " + line
        merged = re.sub(r"[ \t]{2,}", " ", merged).strip()
        if not merged:
            continue
        # OCR sometimes breaks a paragraph in the middle of a sentence: rejoin it.
        if (paragraphs and merged[0].islower()
                and not re.search(r"[.!?:;)\"\u201d]$", paragraphs[-1])):
            paragraphs[-1] += " " + merged
        else:
            paragraphs.append(merged)
    return "\n\n".join(paragraphs)


def join_pages(texts) -> str:
    """Join the text of consecutive pages.  If a page ends in the middle of a
    sentence the next page continues the same paragraph."""
    result = ""
    for text in (t.strip() for t in texts if t and t.strip()):
        if not result:
            result = text
        elif re.search(r"[.!?:;)\"\u201d]$", result):
            result += "\n\n" + text
        else:
            result += " " + text
    return result


@dataclass
class SplitResult:
    bm: str = ""
    bi: str = ""
    notes: list = field(default_factory=list)


def split_abstracts(text: str) -> SplitResult:
    """Split text containing 'ABSTRAK' and/or 'ABSTRACT' headings into the
    Malay (BM) and English (BI) abstracts.  A heuristic: always verify."""
    result = SplitResult()
    if not text:
        return result
    headings = list(_HEADING.finditer(text))
    if not headings:
        result.notes.append("Tiada tajuk 'ABSTRAK' atau 'ABSTRACT' dijumpai.")
        return result
    stops = [m.start() for m in _STOP.finditer(text)]
    for i, m in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        later_stops = [s for s in stops if m.end() <= s < end]
        if later_stops:
            end = min(later_stops)
        body = text[m.end():end].strip()
        if not body:
            continue
        if m.group("h").lower() == "abstrak":
            if result.bm:
                result.notes.append("Lebih daripada satu 'ABSTRAK' dijumpai; yang pertama digunakan.")
            else:
                result.bm = body
        else:
            if result.bi:
                result.notes.append("More than one 'ABSTRACT' found; the first was used.")
            else:
                result.bi = body
    return result


def guess_language(text: str) -> str:
    """Return 'ms', 'en' or 'unknown' from common function words."""
    tokens = re.findall(r"[a-z]+", (text or "").lower())
    ms = sum(1 for t in tokens if t in _MS_WORDS)
    en = sum(1 for t in tokens if t in _EN_WORDS)
    if max(ms, en) < 3 or abs(ms - en) < 2:
        return "unknown"
    return "ms" if ms > en else "en"


def parse_page_range(spec: str, total: int) -> list:
    """'1-3, 7' -> [1, 2, 3, 7] (1-based, limited to 1..total).  Empty = all pages."""
    spec = (spec or "").strip()
    if not spec:
        return list(range(1, total + 1))
    pages = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*(?:-\s*(\d+))?", part)
        if not m:
            raise ValueError(f"Julat halaman tidak sah: '{part}'. Contoh: 1-3, 7")
        start = int(m.group(1))
        stop = int(m.group(2)) if m.group(2) else start
        if stop < start:
            raise ValueError(f"Julat halaman tidak sah: '{part}'.")
        for p in range(start, stop + 1):
            if 1 <= p <= total and p not in pages:
                pages.append(p)
    if not pages:
        raise ValueError(f"Tiada halaman sah dalam julat (fail ini ada {total} halaman).")
    return pages
