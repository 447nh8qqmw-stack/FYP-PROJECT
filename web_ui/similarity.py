"""Semakan Persamaan: the five-field form and the Hasil Analisis Persamaan page.

Used by BOTH Pelajar and Pentadbir (same form, same engine, same results).
The proposal and the results live only in st.session_state (memory of this
browser session). They are never written to the database, CSV files or logs,
and Log Keluar clears them.
"""
import streamlit as st

from psm_database import records

from . import components as ui
from . import services, session

W = {"tajuk": "w_tajuk", "id_kategori": "w_kategori", "objektif": "w_objektif",
     "skop": "w_skop", "konsep": "w_konsep"}
TEMP_KEYS = ("proposal", "results", "proposal_errors", "analysis_error", "analysis_pending")

PLACEHOLDERS = {
    "tajuk": "Masukkan tajuk cadangan projek anda.",
    "objektif": "Nyatakan objektif yang ingin dicapai melalui projek ini.",
    "skop": "Terangkan batasan, sasaran pengguna dan skop projek.",
    "konsep": "Terangkan konsep utama, teknologi atau pendekatan yang digunakan dalam projek.",
}


@st.cache_resource(show_spinner=False)
def get_engine():
    """One engine (and one loaded SBERT model) shared by all users of this app."""
    from psm_similarity import SimilarityEngine
    return SimilarityEngine()


# ------------------------------------------------------------- callbacks
def _request_analysis(category_ids) -> None:
    from psm_similarity import validate_proposal

    proposal = {name: st.session_state.get(key) for name, key in W.items()}
    for name in ("tajuk", "objektif", "skop", "konsep"):
        proposal[name] = " ".join(str(proposal[name] or "").split()) if name == "tajuk" \
            else str(proposal[name] or "").strip()
    errors = validate_proposal(proposal, category_ids)
    st.session_state.pop("analysis_error", None)
    if errors:
        st.session_state["proposal_errors"] = errors
        return
    st.session_state.pop("proposal_errors", None)
    st.session_state["proposal"] = proposal
    st.session_state["analysis_pending"] = True


def _clear_form() -> None:
    for key in W.values():
        st.session_state[key] = None if key == "w_kategori" else ""
    for key in TEMP_KEYS:
        st.session_state.pop(key, None)


def _edit_proposal() -> None:
    """Ubah Cadangan: back to the form with the same input."""
    st.session_state["page"] = "semakan"


def _new_check() -> None:
    """Semakan Baharu: forget the proposal and the results."""
    for key in TEMP_KEYS:
        st.session_state.pop(key, None)
    for key in W.values():
        st.session_state.pop(key, None)
    st.session_state["page"] = "semakan"


def _restore_inputs() -> None:
    """Refill the form from the remembered proposal (after Ubah Cadangan)."""
    proposal = st.session_state.get("proposal")
    if not proposal:
        return
    for name, key in W.items():
        if key not in st.session_state:
            st.session_state[key] = proposal.get(name)


# ------------------------------------------------------------------ form
def render_form(conn, user) -> None:
    categories = records.list_categories(conn)
    names = {c["id_kategori"]: c["nama"] for c in categories}
    stats = services.archive_stats(conn)
    _restore_inputs()
    pending = bool(st.session_state.get("analysis_pending"))

    with st.container(key="psm_page"):
        ui.show_flash()
        ui.page_heading("Semakan Persamaan", "Borang Cadangan PSM",
                        "Isi kelima-lima maklumat di bawah. Tajuk dibandingkan dengan tajuk PSM terdahulu, "
                        "manakala objektif, skop dan konsep dibandingkan dengan abstrak Bahasa Melayu, "
                        "menggunakan gabungan TF-IDF dan Sentence-BERT.")
        if stats["abstrak_bm"] == 0:
            st.info("Tiada rekod PSM tersedia untuk analisis persamaan.")
        errors = st.session_state.get("proposal_errors")
        if errors:
            st.error("Sila semak semula borang:\n\n" + "\n".join(f"- {e}" for e in errors))
        if st.session_state.get("analysis_error"):
            st.error(st.session_state["analysis_error"])

        with st.container(key="psm_form_card"):
            with st.form("proposal_form", border=False):
                st.text_input("Tajuk Cadangan PSM", key=W["tajuk"], max_chars=250,
                              placeholder=PLACEHOLDERS["tajuk"])
                st.selectbox("Kategori Projek", options=list(names), key=W["id_kategori"],
                             format_func=lambda i: names.get(i, str(i)), index=None,
                             placeholder="Pilih kategori projek",
                             help="Rekod daripada semua kategori tetap dibandingkan. Kategori digunakan "
                                  "untuk mendahulukan rekod dalam kategori yang sama jika skornya sama.")
                st.text_area("Objektif Projek", key=W["objektif"], height=110, max_chars=3000,
                             placeholder=PLACEHOLDERS["objektif"])
                st.text_area("Skop Projek", key=W["skop"], height=110, max_chars=3000,
                             placeholder=PLACEHOLDERS["skop"])
                st.text_area("Konsep Projek", key=W["konsep"], height=110, max_chars=3000,
                             placeholder=PLACEHOLDERS["konsep"])
                c1, c2, _ = st.columns([1.2, 1.2, 2])
                with c1:
                    st.form_submit_button("Semak Persamaan", key="btn_semak", type="primary",
                                          disabled=pending or stats["abstrak_bm"] == 0,
                                          on_click=_request_analysis, args=(list(names),), **ui.FULL_WIDTH)
                with c2:
                    st.form_submit_button("Kosongkan Borang", key="btn_kosong", disabled=pending,
                                          on_click=_clear_form, **ui.FULL_WIDTH)
            st.markdown('<div class="psm-muted" style="font-size:13px">Maklumat cadangan tidak disimpan '
                        'dalam pangkalan data dan dipadam apabila anda log keluar.</div>',
                        unsafe_allow_html=True)

        if pending:
            _run_analysis(conn)


def _run_analysis(conn) -> None:
    from psm_similarity import EmptyArchiveError, ModelUnavailableError

    proposal = st.session_state["proposal"]
    engine = get_engine()
    result, error = None, None
    with st.status("Sedang memproses maklumat projek...", expanded=True) as status:
        try:
            if not getattr(engine.encoder, "loaded", True):
                status.write("Memuatkan model Sentence-BERT. Kali pertama, model dimuat turun dan ini "
                             "mungkin mengambil masa beberapa minit.")
            status.write("Sedang menganalisis persamaan tajuk dan kandungan...")
            result = engine.analyse(conn, proposal)
            status.update(label="Analisis selesai.", state="complete")
        except EmptyArchiveError:
            result = {"padanan": [], "bilangan_dibandingkan": 0, "kosong": True}
            status.update(label="Tiada rekod untuk dianalisis.", state="complete")
        except ModelUnavailableError as exc:
            error = f"Analisis tidak dapat dijalankan. {exc}"
        except ImportError:
            error = ("Analisis tidak dapat dijalankan kerana pakej NLP belum dipasang. "
                     "Jalankan: pip install -r requirements-nlp.txt")
        except Exception as exc:  # report the real problem; never show made-up scores
            error = f"Analisis tidak dapat dijalankan kerana ralat: {exc}"
        if error:
            status.update(label="Analisis gagal.", state="error")
    st.session_state["analysis_pending"] = False
    if error:
        st.session_state["analysis_error"] = error
    else:
        st.session_state["results"] = result
        st.session_state["page"] = "hasil"
    st.rerun()


# --------------------------------------------------------------- results
def _pct(x) -> str:
    return f"{x * 100:.1f}%"


def _bar(width_fraction, extra_class="") -> str:
    return (f'<div class="psm-bar-track {extra_class}"><div class="psm-bar-fill" '
            f'style="width:{max(0.0, min(1.0, width_fraction)) * 100:.1f}%"></div></div>')


def _proposal_summary(proposal, category_name) -> None:
    rows = [("Tajuk", proposal["tajuk"]), ("Kategori", category_name),
            ("Objektif", proposal["objektif"]), ("Skop", proposal["skop"]), ("Konsep", proposal["konsep"])]
    body = "".join(f'<div class="psm-sum-row"><div class="psm-sum-label">{ui.esc(k)}</div>'
                   f'<div class="psm-sum-value">{ui.esc(v)}</div></div>' for k, v in rows)
    st.markdown(f'<div class="psm-card"><div class="psm-h2">Ringkasan cadangan anda</div>{body}</div>',
                unsafe_allow_html=True)


def _breakdown_html(m, result) -> str:
    """Score details for Pentadbir (testing and evaluation only)."""
    w_t, w_s = result["pemberat_kaedah"]
    f_t, f_c = result["pemberat_medan"]
    rows = [("Tajuk cadangan ↔ Tajuk rekod", m["pasangan_tajuk"])] + [
        (f"{label} ↔ Abstrak BM", m["pasangan_medan"][key])
        for key, label in (("objektif", "Objektif"), ("skop", "Skop"), ("konsep", "Konsep"))]
    body = "".join(
        f'<tr><td>{ui.esc(name)}</td><td>{_pct(p["tfidf"])}</td><td>{_pct(p["sbert"])}</td>'
        f'<td><b>{_pct(p["hibrid"])}</b></td></tr>' for name, p in rows)
    body += (f'<tr class="psm-tr-sum"><td>Skor kandungan (purata objektif, skop, konsep)</td><td></td><td></td>'
             f'<td><b>{_pct(m["skor_kandungan"])}</b></td></tr>'
             f'<tr class="psm-tr-sum"><td>Skor keseluruhan = {f_t:.0%} × tajuk + {f_c:.0%} × kandungan</td>'
             f'<td></td><td></td><td><b>{_pct(m["skor_akhir"])}</b></td></tr>')
    terms = ", ".join(ui.esc(t) for t in m["istilah_sepadan"]) or "tiada"
    return (f'<table class="psm-table psm-score-table"><thead><tr><th>Pasangan teks</th><th>TF-IDF</th>'
            f'<th>Sentence-BERT</th><th>Hibrid ({w_t:.0%} / {w_s:.0%})</th></tr></thead><tbody>{body}</tbody></table>'
            f'<div class="psm-why"><b>Istilah tajuk yang sama (TF-IDF):</b> {terms}</div>')


def _match_card(m, result, show_breakdown: bool) -> None:
    chips = f'<span class="psm-chip">{ui.esc(m["kategori"])}</span>'
    if m["kategori_sama"]:
        chips += ' <span class="psm-chip psm-chip-ok">Kategori sama</span>'
    year = f'Tahun {ui.esc(m["tahun"])}' if m["tahun"] is not None else "Tahun tidak diketahui"
    sentence = m["ayat_hampir"]
    if len(sentence) > 400:
        sentence = sentence[:400].rsplit(" ", 1)[0] + " …"
    st.markdown(
        f'<div class="psm-match-head"><div class="psm-rank">{m["kedudukan"]}</div>'
        f'<div class="psm-match-title"><div class="psm-match-name">{ui.esc(m["tajuk"])}</div>'
        f'<div class="psm-match-meta">{chips}<span>{year}</span></div></div>'
        f'<div class="psm-score"><div class="psm-score-val">{_pct(m["skor_akhir"])}</div>'
        f'<div class="psm-score-lbl">Peratus persamaan</div></div></div>'
        f'{_bar(m["skor_akhir"], "psm-bar-big")}'
        f'<div class="psm-why"><b>Bahagian abstrak yang paling hampir dengan kandungan anda '
        f'(objektif, skop dan konsep):</b> '
        f'<span class="psm-excerpt">“{ui.esc(sentence)}”</span></div>',
        unsafe_allow_html=True,
    )
    with st.expander("Lihat Abstrak Penuh"):
        st.markdown(
            f'<div class="psm-abs-title">{ui.esc(m["tajuk"])}</div>'
            f'<div class="psm-match-meta"><span class="psm-chip">{ui.esc(m["kategori"])}</span><span>{year}</span></div>'
            f'<div class="psm-abs-label">Abstrak Bahasa Melayu</div>'
            f'<div class="psm-abs-text">{ui.esc(m["abstrak_bm"] or "Abstrak Bahasa Melayu belum tersedia.")}</div>'
            f'<div class="psm-abs-label">Abstrak Bahasa Inggeris</div>'
            f'<div class="psm-abs-text">{ui.esc(m["abstrak_bi"] or "Abstrak Bahasa Inggeris belum tersedia.")}</div>',
            unsafe_allow_html=True,
        )
    if show_breakdown:
        with st.expander("Butiran skor (paparan pentadbir)"):
            st.markdown(_breakdown_html(m, result), unsafe_allow_html=True)


def render_results(conn, user) -> None:
    result = st.session_state.get("results")
    proposal = st.session_state.get("proposal")
    if not result or not proposal:
        st.session_state["page"] = "semakan"
        render_form(conn, user)
        return
    names = {c["id_kategori"]: c["nama"] for c in records.list_categories(conn)}

    with st.container(key="psm_page"):
        ui.show_flash()
        ui.page_heading("Semakan Persamaan", "Hasil Analisis Persamaan")
        _proposal_summary(proposal, names.get(proposal["id_kategori"], "-"))

        matches = result["padanan"]
        if not matches:
            st.info("Tiada rekod PSM tersedia untuk analisis persamaan.")
        else:
            heading = "5 Padanan PSM Tertinggi" if len(matches) == 5 else \
                f"Padanan PSM Tertinggi ({len(matches)} rekod)"
            st.markdown(
                f'<div class="psm-h2" style="margin-top:8px">{heading}</div>'
                f'<div class="psm-muted">Dibandingkan dengan {result["bilangan_dibandingkan"]} rekod PSM '
                f'{"daripada semua kategori" if result["semua_kategori"] else "dalam kategori yang sama"}. '
                f'Peratus persamaan menggabungkan persamaan tajuk serta persamaan objektif, skop dan '
                f'konsep anda dengan abstrak PSM terdahulu.</div>',
                unsafe_allow_html=True,
            )
            show_breakdown = user["peranan"] == services.ROLE_ADMIN
            for m in matches:
                with st.container(key=f"match_{m['kedudukan']}"):
                    _match_card(m, result, show_breakdown)
        ui.note(ui.DISCLAIMER)

        c1, c2, c3, _ = st.columns([1, 1, 1, 1.5])
        c1.button("Ubah Cadangan", key="btn_ubah", icon=":material/edit:", on_click=_edit_proposal,
                  **ui.FULL_WIDTH)
        c2.button("Semakan Baharu", key="btn_baharu", type="primary", icon=":material/add:",
                  on_click=_new_check, **ui.FULL_WIDTH)
        c3.button("Log Keluar", key="btn_keluar_hasil", icon=":material/logout:",
                  on_click=session.logout, **ui.FULL_WIDTH)
