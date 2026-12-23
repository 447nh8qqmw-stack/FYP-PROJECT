"""Read-only views of the PSM archive (nothing here can change the database).

render_archive_list()     Pelajar Halaman Utama: title, category, year, the
                          first words of the Malay abstract, the full
                          abstract on request; search by title or abstract.
render_lecturer_archive() Pensyarah page: the same list, plus "Cari Tajuk".
                          When a title is typed, it is compared with EVERY
                          record's title and abstract using TF-IDF and
                          Sentence-BERT (weights: config.py, search_weight_*),
                          the list is sorted by the percentage, and each card
                          shows where the percentage comes from.
                          Kategori and Tahun filters work with or without a title.
The typed title and the results stay in session memory only.
"""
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


def _explanation_html(h, weights) -> str:
    """Where the percentage comes from: the four parts add up to the total."""
    (w_tfidf, w_sbert), (w_title, w_abs) = weights
    t, a = h["pasangan_tajuk"], h["pasangan_abstrak"]
    words_t = ", ".join(ui.esc(w) for w in h["istilah_tajuk"]) or "tiada"
    words_a = ", ".join(ui.esc(w) for w in h["istilah_abstrak"]) or "tiada"
    parts = [
        (w_title * w_sbert * t["sbert"], "Makna tajuk hampir sama", "Sentence-BERT, tajuk anda ↔ tajuk rekod"),
        (w_title * w_tfidf * t["tfidf"], f"Perkataan sama dalam tajuk: <b>{words_t}</b>", "TF-IDF"),
        (w_abs * w_sbert * a["sbert"], "Makna hampir dengan satu ayat dalam abstrak",
         "Sentence-BERT, tajuk anda ↔ ayat abstrak paling hampir"),
        (w_abs * w_tfidf * a["tfidf"], f"Perkataan anda yang ada dalam abstrak: <b>{words_a}</b>", "TF-IDF"),
    ]
    parts.sort(key=lambda p: -p[0])
    total = sum(p[0] for p in parts) or 1.0
    rows = "".join(
        f'<div class="psm-src-row"><div class="psm-src-text">{label}'
        f'<span class="psm-src-how">{how}</span></div>'
        f'<div class="psm-src-bar"><div style="width:{value / total * 100:.0f}%"></div></div>'
        f'<div class="psm-src-val">+{value * 100:.1f}%</div></div>'
        for value, label, how in parts)
    return (f'<div class="psm-src"><div class="psm-src-title">Dari mana peratus ini datang?</div>{rows}'
            f'<div class="psm-why"><b>Ayat abstrak yang paling hampir dengan tajuk anda:</b> '
            f'<span class="psm-excerpt">“{ui.esc(h["ayat_hampir"])}”</span></div></div>')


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
        if weights is not None and "pasangan_tajuk" in r:
            st.markdown(_explanation_html(r, weights), unsafe_allow_html=True)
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
    from psm_similarity.text import _LETTER_WORD_RE, _looks_meaningless

    if len(title) > 250:
        return ["Tajuk tidak boleh melebihi 250 aksara."]
    if len(_LETTER_WORD_RE.findall(title)) < 2 or len(title) < 8:
        return ["Tajuk terlalu ringkas. Sila tulis sekurang-kurangnya 2 perkataan."]
    reason = _looks_meaningless(title)
    return [f"Tajuk kelihatan tidak bermakna ({reason})."] if reason else []


def _title_ranking(conn, title, kat, tahun):
    """Every archive title compared with `title` (TF-IDF + Sentence-BERT)."""
    from psm_similarity import EmptyArchiveError, ModelUnavailableError

    from .similarity import get_engine   # same engine and SBERT model as the students' check

    try:
        with st.spinner("Sedang membandingkan tajuk dengan arkib (TF-IDF dan Sentence-BERT)..."):
            return get_engine().search_titles(conn, title, None, kat, tahun), None
    except EmptyArchiveError:
        return {"padanan": []}, None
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
    hits = result["padanan"]
    if not hits:
        st.info("Tiada rekod sepadan dengan tapisan.")
        return
    weights = (result["pemberat_kaedah"], result["pemberat_medan"])
    (w_tfidf, w_sbert), (w_title, w_abs) = weights
    st.markdown(
        f'<div class="psm-muted">Semua <b>{len(hits)}</b> rekod disusun mengikut persamaan dengan '
        f'"<b>{ui.esc(title)}</b>". Tajuk anda dibandingkan dengan tajuk ({w_title:.0%}) dan abstrak '
        f'({w_abs:.0%}) setiap rekod; setiap perbandingan = {w_tfidf:.0%} TF-IDF (perkataan yang sama) + '
        f'{w_sbert:.0%} Sentence-BERT (makna yang sama, termasuk Bahasa Melayu dan Bahasa Inggeris). '
        f'Kategori dan tahun ialah tapisan.</div>',
        unsafe_allow_html=True)
    for h in _page_slice(prefix, hits):
        _record_card(prefix, h, percent=h["skor"] * 100, rank=h["kedudukan"], weights=weights)
    ui.note("Peratus menunjukkan persamaan tajuk berdasarkan analisis teks sahaja. "
            "Ia bukan peratus plagiarisme.")
