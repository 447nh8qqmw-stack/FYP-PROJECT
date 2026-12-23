"""Carian Tajuk (Pensyarah only): type a title and see the most similar
historical PSM titles with a similarity percentage.

Only the title is compared (title <-> title), using the same title pair as
the student analysis:  0.4 x TF-IDF + 0.6 x Sentence-BERT.
The search text and results live in session memory only and are cleared at
Log Keluar.
"""
import streamlit as st

from psm_database import records

from . import components as ui
from .similarity import get_engine   # same shared engine and SBERT model as the students' check

TOP_CHOICES = (5, 10, 20)
TEMP_KEYS = ("ts_query", "ts_results", "ts_errors", "ts_pending", "ts_error")


def _validate(title: str) -> list:
    from psm_similarity.text import _LETTER_WORD_RE, _looks_meaningless

    title = " ".join((title or "").split())
    if not title:
        return ["Sila masukkan tajuk untuk dicari."]
    if len(title) > 250:
        return ["Tajuk tidak boleh melebihi 250 aksara."]
    if len(_LETTER_WORD_RE.findall(title)) < 2 or len(title) < 8:
        return ["Tajuk terlalu ringkas. Sila tulis sekurang-kurangnya 2 perkataan."]
    reason = _looks_meaningless(title)
    if reason:
        return [f"Tajuk kelihatan tidak bermakna ({reason})."]
    return []


def _request_search() -> None:
    title = " ".join((st.session_state.get("ts_tajuk") or "").split())
    errors = _validate(title)
    st.session_state.pop("ts_error", None)
    if errors:
        st.session_state["ts_errors"] = errors
        return
    st.session_state.pop("ts_errors", None)
    st.session_state["ts_query"] = {"tajuk": title, "id_kategori": st.session_state.get("ts_kat"),
                                    "top_k": st.session_state.get("ts_n") or 10}
    st.session_state["ts_pending"] = True


def _clear() -> None:
    for key in TEMP_KEYS:
        st.session_state.pop(key, None)
    st.session_state["ts_tajuk"] = ""
    st.session_state["ts_kat"] = None


def _run_search(conn) -> None:
    from psm_similarity import EmptyArchiveError, ModelUnavailableError

    q = st.session_state["ts_query"]
    engine = get_engine()
    result, error = None, None
    with st.spinner("Sedang mencari tajuk yang paling hampir..."):
        try:
            result = engine.search_titles(conn, q["tajuk"], q["top_k"], q["id_kategori"])
        except EmptyArchiveError:
            result = {"padanan": [], "bilangan_dibandingkan": 0}
        except ModelUnavailableError as exc:
            error = f"Carian tidak dapat dijalankan. {exc}"
        except ImportError:
            error = "Carian tidak dapat dijalankan kerana pakej NLP belum dipasang (pip install -r requirements-nlp.txt)."
        except Exception as exc:  # report the real problem; never show made-up scores
            error = f"Carian tidak dapat dijalankan kerana ralat: {exc}"
    st.session_state["ts_pending"] = False
    if error:
        st.session_state["ts_error"] = error
    else:
        st.session_state["ts_results"] = result
    st.rerun()


def _result_card(h) -> None:
    year = f'Tahun {ui.esc(h["tahun"])}' if h["tahun"] is not None else "Tahun tidak diketahui"
    pct = h["skor"] * 100
    st.markdown(
        f'<div class="psm-match-head"><div class="psm-rank">{h["kedudukan"]}</div>'
        f'<div class="psm-match-title"><div class="psm-match-name">{ui.esc(h["tajuk"])}</div>'
        f'<div class="psm-match-meta"><span class="psm-chip">{ui.esc(h["kategori"])}</span>'
        f'<span>{year}</span></div></div>'
        f'<div class="psm-score"><div class="psm-score-val">{pct:.1f}%</div>'
        f'<div class="psm-score-lbl">Persamaan tajuk</div></div></div>'
        f'<div class="psm-bar-track psm-bar-big"><div class="psm-bar-fill" style="width:{pct:.1f}%"></div></div>',
        unsafe_allow_html=True)
    with st.expander("Baca Abstrak Penuh"):
        st.markdown(
            f'<div class="psm-abs-label">Abstrak Bahasa Melayu</div>'
            f'<div class="psm-abs-text">{ui.esc(h["abstrak_bm"] or "Abstrak Bahasa Melayu belum tersedia.")}</div>'
            f'<div class="psm-abs-label">Abstrak Bahasa Inggeris</div>'
            f'<div class="psm-abs-text">{ui.esc(h["abstrak_bi"] or "Abstrak Bahasa Inggeris belum tersedia.")}</div>',
            unsafe_allow_html=True)


def render_title_search(conn, user) -> None:
    categories = {c["id_kategori"]: c["nama"] for c in records.list_categories(conn)}
    pending = bool(st.session_state.get("ts_pending"))
    with st.container(key="psm_page"):
        ui.show_flash()
        ui.page_heading("Pensyarah", "Carian Tajuk",
                        "Masukkan satu tajuk untuk melihat tajuk PSM terdahulu yang paling hampir. "
                        "Persamaan dikira daripada perkataan yang sama (TF-IDF) dan makna yang sama "
                        "(Sentence-BERT), termasuk antara Bahasa Melayu dan Bahasa Inggeris.")
        for e in st.session_state.get("ts_errors") or []:
            st.error(e)
        if st.session_state.get("ts_error"):
            st.error(st.session_state["ts_error"])

        with st.container(key="psm_form_card"):
            with st.form("title_search_form", border=False):
                st.text_input("Tajuk", key="ts_tajuk", max_chars=250,
                              placeholder="cth. Sistem Tempahan Bilik Mesyuarat")
                c1, c2 = st.columns([2, 1])
                c1.selectbox("Kategori", list(categories), key="ts_kat", index=None,
                             format_func=categories.get, placeholder="Semua kategori")
                c2.selectbox("Bilangan keputusan", TOP_CHOICES, index=1, key="ts_n")
                b1, b2, _ = st.columns([1, 1, 2.5])
                with b1:
                    st.form_submit_button("Cari", key="btn_cari_tajuk", type="primary", disabled=pending,
                                          on_click=_request_search, **ui.FULL_WIDTH)
                with b2:
                    st.form_submit_button("Kosongkan", key="btn_kosong_tajuk", disabled=pending,
                                          on_click=_clear, **ui.FULL_WIDTH)
        if pending:
            _run_search(conn)

        result = st.session_state.get("ts_results")
        q = st.session_state.get("ts_query")
        if not result or not q:
            return
        hits = result["padanan"]
        scope = categories.get(q["id_kategori"], "semua kategori")
        if not hits:
            st.info("Tiada rekod PSM tersedia untuk carian.")
            return
        st.markdown(
            f'<div class="psm-h2" style="margin-top:8px">{len(hits)} Tajuk Paling Hampir</div>'
            f'<div class="psm-muted">Untuk: <b>{ui.esc(q["tajuk"])}</b> · dibandingkan dengan '
            f'{result["bilangan_dibandingkan"]} rekod ({ui.esc(scope)}).</div>',
            unsafe_allow_html=True)
        for h in hits:
            with st.container(key=f"ts_hit_{h['kedudukan']}"):
                _result_card(h)
        ui.note("Peratus menunjukkan persamaan tajuk berdasarkan analisis teks sahaja. "
                "Ia bukan peratus plagiarisme.")
