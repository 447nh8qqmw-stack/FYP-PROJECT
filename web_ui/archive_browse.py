"""Read-only views of the PSM archive (nothing here can change the database).

render_archive_list()     Pelajar Halaman Utama: title, category, year, the
                          first words of the Malay abstract, the full
                          abstract on request; search by title or abstract.
render_lecturer_archive() Pensyarah page: the same list, plus "Cari Tajuk".
                          When a title is typed, a record is listed only if its
                          title or abstract has one of the typed words (TF-IDF)
                          or a word from the same group in
                          psm_similarity/sinonim.py (e.g. tempahan = reservasi).
                          Ordered by percentage (60% title + 40% abstract);
                          each card shows the words and where they appear.
                          Kategori and Tahun filters work with or without a title.
The typed title and the results stay in session memory only.
"""
import re

import streamlit as st

from psm_database import records

from . import components as ui

BRIEF_WORDS = 40
PAGE_SIZE = 10
ALL = "semua"     # value of the "Semua kategori" / "Semua tahun" choice


# ------------------------------------------------------------ small parts
def _brief(text, words: int = BRIEF_WORDS) -> str:
    parts = (text or "").split()
    if not parts:
        return "Abstrak Bahasa Melayu belum tersedia."
    return " ".join(parts[:words]) + (" …" if len(parts) > words else "")


def _filters_valid(prefix, categories, years) -> None:
    """Stored filter values must still exist (records may have been edited/deleted)."""
    if st.session_state.get(f"{prefix}_kat", ALL) not in [ALL] + list(categories):
        st.session_state[f"{prefix}_kat"] = ALL
    if st.session_state.get(f"{prefix}_tahun", ALL) not in [ALL] + years:
        st.session_state[f"{prefix}_tahun"] = ALL


def _reset(prefix: str) -> None:
    st.session_state[f"{prefix}_cari"] = ""
    st.session_state[f"{prefix}_kat"] = ALL
    st.session_state[f"{prefix}_tahun"] = ALL
    st.session_state[f"{prefix}_hal"] = 1


def _filter_row(prefix, categories, years, search_label, search_placeholder, with_search_button=False):
    """Search box + Kategori + Tahun + buttons. Returns (text, id_kategori or None, tahun or None)."""
    _filters_valid(prefix, categories, years)
    with st.container(key=f"{prefix}_filters"):
        widths = [3, 1.6, 1.1, 0.8, 1] if with_search_button else [3, 1.6, 1.2, 1]
        cols = st.columns(widths, vertical_alignment="bottom")
        text = cols[0].text_input(search_label, key=f"{prefix}_cari", placeholder=search_placeholder)
        kat = cols[1].selectbox("Kategori", [ALL] + list(categories), key=f"{prefix}_kat",
                                format_func=lambda i: "Semua kategori" if i == ALL else categories[i])
        tahun = cols[2].selectbox("Tahun", [ALL] + years, key=f"{prefix}_tahun",
                                  format_func=lambda y: "Semua tahun" if y == ALL else str(y))
        if with_search_button:
            with cols[3]:
                st.button("Cari", key=f"{prefix}_btn_cari", type="primary", **ui.FULL_WIDTH)
        with cols[-1]:
            st.button("Set Semula", key=f"{prefix}_reset", on_click=_reset, args=(prefix,), **ui.FULL_WIDTH)
    result = ((text or "").strip(), (None if kat == ALL else kat), (None if tahun == ALL else tahun))
    if st.session_state.get(f"{prefix}_last") != result:     # new search or filter: back to page 1
        st.session_state[f"{prefix}_last"] = result
        st.session_state[f"{prefix}_hal"] = 1
    return result


def _page_slice(prefix, items):
    pages = max(1, (len(items) + PAGE_SIZE - 1) // PAGE_SIZE)
    page_no = 1
    if pages > 1:
        if not 1 <= int(st.session_state.get(f"{prefix}_hal") or 1) <= pages:
            st.session_state[f"{prefix}_hal"] = 1
        page_no = st.number_input(f"Halaman (1 hingga {pages})", min_value=1, max_value=pages, step=1,
                                  key=f"{prefix}_hal")
    start = (page_no - 1) * PAGE_SIZE
    return items[start:start + PAGE_SIZE]


def _shown_as(word: str, *texts) -> str:
    """The word as it is written in the title/abstract (e.g. "QR", "NFC")."""
    for text in texts:
        found = re.search(rf"(?<![^\W_]){re.escape(word)}(?![^\W_])", text or "", re.IGNORECASE)
        if found:
            return found.group(0)
    return word


def _highlight(sentence: str, words) -> str:
    """HTML-escaped sentence with every occurrence of the matched words marked."""
    safe = ui.esc(sentence)
    for word in sorted(set(words), key=len, reverse=True):
        safe = re.sub(rf"(?<![^\W_])({re.escape(ui.esc(word))})(?![^\W_])(?![^<]*</mark>)",
                      r"<mark>\1</mark>", safe, flags=re.IGNORECASE)
    return safe


def _explanation_html(h) -> str:
    """Which words matched, and whether they are in the title and/or the abstract."""
    items, sentences = [], {}
    for m in h["padanan_perkataan"]:
        word = _shown_as(m["kata"], h["tajuk"], m["ayat"])
        places = []
        if m["dalam_tajuk"]:
            places.append("dalam <b>tajuk</b>")
        if m["dalam_abstrak"]:
            places.append(f'<b>{m.get("kali_abstrak") or 1} kali dalam abstrak</b>')
        place = " dan ".join(places)
        typed = "" if m["jenis"] == "sama" else \
            f' <span class="psm-src-how" style="display:inline">(seerti dengan "{ui.esc(m["kata_anda"])}")</span>'
        items.append(f'<li><b>{ui.esc(word)}</b>{typed} disebut {place}.</li>')
        if m["ayat"]:
            sentences.setdefault(m["ayat"], []).append(m["kata"])
    quotes = [f'<div class="psm-why"><span class="psm-excerpt">“{_highlight(text, words)}”</span></div>'
              for text, words in sentences.items()]
    return (f'<div class="psm-src"><div class="psm-src-title">Padanan ditemui</div>'
            f'<ul class="psm-match-list">{"".join(items)}</ul>'
            + (f'<div class="psm-src-title" style="margin-top:6px">Dalam abstrak</div>{"".join(quotes)}' if quotes else "")
            + '</div>')


def _calculation_html(h) -> str:
    """Where the percentage comes from: title part + abstract part, each TF-IDF + SBERT."""
    wt, ws = h["pemberat_kaedah"]
    wtit, wabs = h["pemberat_medan"]
    t, a = h["pasangan_tajuk"], h["pasangan_abstrak"]

    def row(name, p, weight):
        return (f'<tr><td>{name}</td><td>{p["tfidf"]:.1%}</td><td>{p["sbert"]:.1%}</td>'
                f'<td><b>{p["hibrid"]:.1%}</b></td><td>× {weight:.0%} = <b>{weight * p["hibrid"]:.1%}</b></td></tr>')

    nearest = (f'<div class="psm-src-how" style="margin-top:8px">Ayat abstrak yang paling hampir maksudnya '
               f'(digunakan oleh Sentence-BERT): “{ui.esc(a["ayat"])}”</div>') if a.get("ayat") else ""
    return (
        f'<table class="psm-calc"><tr><th>Bahagian</th><th>TF-IDF (perkataan)</th>'
        f'<th>Sentence-BERT (maksud)</th><th>Gabungan</th><th>Sumbangan</th></tr>'
        + row("Tajuk", t, wtit) + row("Abstrak", a, wabs)
        + f'<tr class="psm-calc-total"><td colspan="4">Peratus persamaan</td><td><b>{h["skor"]:.1%}</b></td></tr>'
        f'</table>'
        f'<div class="psm-src-how" style="margin-top:8px">Gabungan = {wt:.0%} TF-IDF + {ws:.0%} Sentence-BERT. '
        f'TF-IDF menilai kata kunci yang ditaip: makin kerap ia disebut dan makin jarang ia dalam arkib, '
        f'makin tinggi nilainya, manakala abstrak yang panjang memberi nilai lebih rendah kepada setiap sebutan. '
        f'Sentence-BERT menilai maksud keseluruhan: perkataan yang sama dalam konteks berbeza '
        f'memberi nilai berbeza.</div>' + nearest)


def _record_card(prefix, r, percent=None, rank=None, weights=None) -> None:
    year = r["tahun"] if r["tahun"] is not None else "Tahun tidak diketahui"
    with st.container(key=f"{prefix}_item_{r['id_rekod_psm']}"):
        if percent is None:
            st.markdown(
                f'<div class="psm-match-name">{ui.esc(r["tajuk"])}</div>'
                f'<div class="psm-match-meta"><span class="psm-chip">{ui.esc(r["kategori"])}</span>'
                f'<span>{ui.esc(year)}</span></div>', unsafe_allow_html=True)
        else:
            st.markdown(
                f'<div class="psm-match-head"><div class="psm-rank">{rank}</div>'
                f'<div class="psm-match-title"><div class="psm-match-name">{ui.esc(r["tajuk"])}</div>'
                f'<div class="psm-match-meta"><span class="psm-chip">{ui.esc(r["kategori"])}</span>'
                f'<span>{ui.esc(year)}</span></div></div>'
                f'<div class="psm-score"><div class="psm-score-val">{percent:.1f}%</div>'
                f'<div class="psm-score-lbl">Peratus persamaan</div></div></div>'
                f'<div class="psm-bar-track psm-bar-big"><div class="psm-bar-fill" '
                f'style="width:{percent:.1f}%"></div></div>', unsafe_allow_html=True)
        if "padanan_perkataan" in r:
            st.markdown(_explanation_html(r), unsafe_allow_html=True)
            if "pasangan_abstrak" in r:
                with st.expander("Bagaimana peratus ini dikira?"):
                    st.markdown(_calculation_html(r), unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="psm-brief">{ui.esc(_brief(r["abstrak_bm"]))}</div>', unsafe_allow_html=True)
        with st.expander("Baca Abstrak Penuh"):
            st.markdown(
                f'<div class="psm-abs-label">Abstrak Bahasa Melayu</div>'
                f'<div class="psm-abs-text">{ui.esc(r["abstrak_bm"] or "Abstrak Bahasa Melayu belum tersedia.")}</div>'
                f'<div class="psm-abs-label">Abstrak Bahasa Inggeris</div>'
                f'<div class="psm-abs-text">{ui.esc(r["abstrak_bi"] or "Abstrak Bahasa Inggeris belum tersedia.")}</div>',
                unsafe_allow_html=True)


def _count_line(shown, total) -> None:
    st.markdown(f'<div class="psm-muted">Memaparkan <b>{shown}</b> daripada <b>{total}</b> rekod PSM.</div>',
                unsafe_allow_html=True)


# ------------------------------------------------------- Pelajar view
def render_archive_list(conn, prefix: str = "pl") -> None:
    categories = {c["id_kategori"]: c["nama"] for c in records.list_categories(conn)}
    years = records.list_years(conn)
    total = records.count_records(conn)
    query, kat, tahun = _filter_row(prefix, categories, years, "Carian", "Cari tajuk atau abstrak")
    rows = records.search_records(conn, query, kat, tahun)
    _count_line(len(rows), total)
    if not rows:
        st.info("Tiada rekod sepadan dengan carian." if total else "Tiada rekod PSM dalam arkib.")
        return
    for r in _page_slice(prefix, rows):
        _record_card(prefix, r)


# ----------------------------------------------------- Pensyarah view
def validate_title(title: str) -> list:
    """Light check only: this search lists titles that contain the typed
    words, so random text simply finds nothing. One word ("banjir") and
    lower-case acronyms ("nfc", "qr") are allowed."""
    if len(title) > 250:
        return ["Tajuk tidak boleh melebihi 250 aksara."]
    if not re.search(r"[^\W\d_]{2,}", title):
        return ["Sila taip sekurang-kurangnya satu perkataan."]
    return []


def _title_ranking(conn, title, kat, tahun):
    """Every archive title compared with `title` (TF-IDF + Sentence-BERT)."""
    from psm_similarity import EmptyArchiveError, ModelUnavailableError

    from .similarity import get_engine   # same engine and SBERT model as the students' check

    try:
        with st.spinner("Sedang membandingkan tajuk (TF-IDF dan Sentence-BERT)..."):
            return get_engine().search_titles(conn, title, None, kat, tahun), None
    except EmptyArchiveError:
        return {"padanan": [], "kata_kunci": [title], "bilangan_dibandingkan": 0,
                "pemberat_kaedah": (0.3, 0.7), "pemberat_medan": (0.6, 0.4)}, None
    except ModelUnavailableError as exc:
        return None, f"Carian tidak dapat dijalankan. {exc}"
    except ImportError:
        return None, "Carian tidak dapat dijalankan kerana pakej NLP belum dipasang (pip install -r requirements-nlp.txt)."
    except Exception as exc:  # report the real problem; never show made-up scores
        return None, f"Carian tidak dapat dijalankan kerana ralat: {exc}"


def render_lecturer_archive(conn, prefix: str = "ps") -> None:
    categories = {c["id_kategori"]: c["nama"] for c in records.list_categories(conn)}
    years = records.list_years(conn)
    total = records.count_records(conn)
    title, kat, tahun = _filter_row(prefix, categories, years, "Cari Tajuk",
                                    "Taip tajuk, cth. Sistem Tempahan Bilik Mesyuarat",
                                    with_search_button=True)
    title = " ".join(title.split())

    if not title:            # no title: plain archive list (filters only)
        rows = records.search_records(conn, "", kat, tahun)
        _count_line(len(rows), total)
        if not rows:
            st.info("Tiada rekod sepadan dengan tapisan." if total else "Tiada rekod PSM dalam arkib.")
            return
        for r in _page_slice(prefix, rows):
            _record_card(prefix, r)
        return

    errors = validate_title(title)
    if errors:
        for e in errors:
            st.error(e)
        return
    result, error = _title_ranking(conn, title, kat, tahun)
    if error:
        st.error(error)
        return
    if not result.get("kata_kunci"):
        umum = ", ".join(result.get("kata_umum") or []) or "perkataan umum"
        st.info(f'Tajuk "{title}" hanya mengandungi perkataan umum ({umum}). Sila tambah perkataan yang '
                f'lebih khusus, contohnya: tempahan, banjir, parkir, kenaikan pangkat.')
        return
    hits = result["padanan"]
    st.markdown(
        f'<div class="psm-muted"><b>{len(hits)}</b> daripada {result["bilangan_dibandingkan"]} rekod menyebut '
        f'perkataan yang sama atau seerti dengan "<b>{ui.esc(title)}</b>" dalam tajuk atau abstrak. '
        f'Peratus persamaan dikira daripada tajuk ({result["pemberat_medan"][0]:.0%}) dan abstrak '
        f'({result["pemberat_medan"][1]:.0%}).</div>',
        unsafe_allow_html=True)
    if not hits:
        st.info(f'Tiada rekod PSM yang menyebut perkataan yang sama atau seerti dengan "{title}" '
                f'dalam tajuk atau abstrak.')
        return
    for h in _page_slice(prefix, hits):
        _record_card(prefix, h, percent=h["skor"] * 100, rank=h["kedudukan"])
    ui.note("Peratus menunjukkan persamaan tajuk berdasarkan analisis teks sahaja. "
            "Ia bukan peratus plagiarisme.")
