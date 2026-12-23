"""Landing page and the Pelajar / Pentadbir home pages.

All numbers come from the database on every page load - nothing is hardcoded.
Only Malay abstracts (ABSTRAK_BM) are used in this phase.
"""
import streamlit as st

from . import archive_browse
from . import components as ui
from . import services, session


# ------------------------------------------------------------ public home
def render_landing(conn, user=None) -> None:
    with st.container(key="psm_hero"):
        st.markdown(
            '<div class="psm-hero-kicker">Projek Sarjana Muda · Jabatan Sains Komputer</div>'
            f'<div class="psm-hero-title">{ui.esc(ui.SYSTEM_NAME)}</div>'
            '<div class="psm-hero-text">Semak persamaan cadangan projek anda dengan arkib PSM terdahulu '
            'sebelum menghantar cadangan. Tajuk, objektif, skop dan konsep projek dibandingkan dengan tajuk '
            'dan abstrak PSM terdahulu menggunakan gabungan TF-IDF dan Sentence-BERT.</div>',
            unsafe_allow_html=True,
        )
        with st.container(key="psm_hero_buttons"):
            c1, c2 = st.columns(2)
            c1.button("Log Masuk", key="hero_login", type="primary", **ui.FULL_WIDTH,
                      on_click=session.go, args=("log_masuk",))
            c2.button("Daftar Akaun", key="hero_register", **ui.FULL_WIDTH,
                      on_click=session.go, args=("daftar",))

    with st.container(key="psm_page"):
        ui.show_flash()
        st.markdown('<div class="psm-h2" style="text-align:center">Cara semakan dilakukan</div>',
                    unsafe_allow_html=True)
        _steps()
        ui.note(ui.DISCLAIMER)


def _steps() -> None:
    st.markdown(
        '<div class="psm-steps">'
        '<div class="psm-step"><div class="psm-step-no">1</div><div class="psm-step-h">Masukkan cadangan</div>'
        '<p>Isi tajuk, kategori, objektif, skop dan konsep projek yang dicadangkan.</p></div>'
        '<div class="psm-step"><div class="psm-step-no">2</div><div class="psm-step-h">Analisis hibrid</div>'
        '<p>TF-IDF (perkataan yang sama) dan Sentence-BERT (makna yang sama) membandingkan tajuk '
        'serta objektif, skop dan konsep dengan abstrak Bahasa Melayu dalam arkib.</p></div>'
        '<div class="psm-step"><div class="psm-step-no">3</div><div class="psm-step-h">Lihat padanan</div>'
        '<p>Sistem memaparkan sehingga lima rekod PSM yang paling hampir beserta peratus persamaan.</p></div>'
        '</div>',
        unsafe_allow_html=True,
    )


# ------------------------------------------------------- student home
def render_student_home(conn, user) -> None:
    stats = services.archive_stats(conn)
    with st.container(key="psm_page"):
        ui.show_flash()
        ui.page_heading("Halaman Utama Pelajar", f"Selamat datang, {user['nama']}",
                        "Semak persamaan cadangan PSM anda dengan rekod projek terdahulu.")
        ui.stat_cards([
            ("Rekod PSM dalam arkib", stats["jumlah_rekod"], "Rekod sejarah PSM yang tersedia"),
            ("Kategori projek", stats["jumlah_kategori"], "Sistem Maklumat, IoT, Multimedia, Penyelidikan"),
            ("Abstrak Bahasa Melayu", stats["abstrak_bm"], "Digunakan untuk analisis kandungan"),
        ])
        if stats["jumlah_rekod"] == 0:
            st.info("Tiada rekod PSM tersedia untuk analisis persamaan.")

        left, right = st.columns([3, 2], gap="medium")
        with left, st.container(key="psm_action_card"):
            st.markdown(
                '<div class="psm-h2">Semakan Persamaan Cadangan PSM</div>'
                '<p class="psm-muted">Masukkan lima maklumat cadangan projek anda: tajuk, kategori, '
                'objektif, skop dan konsep projek. Sistem akan memaparkan sehingga lima rekod PSM '
                'terdahulu yang paling hampir. Maklumat yang anda masukkan tidak disimpan dalam '
                'pangkalan data.</p>',
                unsafe_allow_html=True,
            )
            st.button("Mulakan Semakan Persamaan", key="start_check", type="primary",
                      icon=":material/search:", on_click=session.go, args=("semakan",))
        with right:
            ui.category_bars(stats["kategori"], stats["jumlah_rekod"], "Rekod mengikut kategori")
        ui.note(ui.DISCLAIMER)

        # Archive list, so students can look at past projects before filling the form.
        st.markdown('<div class="psm-h2" style="margin-top:14px">Arkib PSM</div>'
                    '<div class="psm-muted">Lihat tajuk dan ringkasan abstrak projek PSM terdahulu.</div>',
                    unsafe_allow_html=True)
        archive_browse.render_archive_list(conn, prefix="pl")


# ------------------------------------------------------ lecturer home
def render_lecturer_home(conn, user) -> None:
    """Pensyarah's only page: archive list with Cari Tajuk, Kategori and Tahun."""
    with st.container(key="psm_page"):
        ui.show_flash()
        ui.page_heading("Arkib PSM", f"Selamat datang, {user['nama']}",
                        "Taip tajuk dalam Cari Tajuk untuk melihat semua tajuk PSM terdahulu disusun "
                        "mengikut peratus persamaan. Kosongkan untuk melihat senarai penuh.")
        archive_browse.render_lecturer_archive(conn, prefix="ps")


# ------------------------------------------------- administrator home
def render_admin_home(conn, user) -> None:
    stats = services.archive_stats(conn)
    with st.container(key="psm_page"):
        ui.show_flash()
        ui.page_heading("Halaman Utama Pentadbir", f"Selamat datang, {user['nama']}",
                        "Ringkasan terkini arkib PSM dalam pangkalan data.")
        if stats["tahun_min"] is None:
            year_note = "Tiada maklumat tahun"
        elif stats["tahun_min"] == stats["tahun_max"]:
            year_note = f"Tahun {stats['tahun_min']}"
        else:
            year_note = f"Tahun {stats['tahun_min']} hingga {stats['tahun_max']}"
        ui.stat_cards([
            ("Jumlah rekod PSM", stats["jumlah_rekod"], year_note),
            ("Jumlah kategori", stats["jumlah_kategori"], "Kategori rasmi JSK"),
            ("Abstrak Bahasa Melayu", stats["abstrak_bm"],
             f"{stats['tanpa_abstrak_bm']} rekod tanpa abstrak BM"),
        ])
        if stats["tanpa_abstrak_bm"]:
            st.warning(f"{stats['tanpa_abstrak_bm']} rekod belum mempunyai abstrak Bahasa Melayu "
                       "dan tidak dapat digunakan untuk analisis kandungan.")

        q1, q2, q3, _ = st.columns([1, 1, 1, 1])
        q1.button("Pengurusan Arkib PSM", key="home_arkib", icon=":material/folder_open:",
                  on_click=session.go, args=("arkib",), **ui.FULL_WIDTH)
        q2.button("Tambah Rekod PSM", key="home_tambah", icon=":material/add:",
                  on_click=session.go, args=("tambah",), **ui.FULL_WIDTH)
        q3.button("Semakan Persamaan", key="home_semakan", type="primary", icon=":material/search:",
                  on_click=session.go, args=("semakan",), **ui.FULL_WIDTH)

        left, right = st.columns([2, 3], gap="medium")
        with left:
            ui.category_bars(stats["kategori"], stats["jumlah_rekod"], "Taburan rekod mengikut kategori",
                             "Bilangan rekod semasa bagi setiap kategori rasmi.")
        with right:
            _recent_table(services.recent_titles(conn, 8))
        ui.note(ui.DISCLAIMER)


def _recent_table(rows) -> None:
    if not rows:
        body = '<p class="psm-muted">Tiada rekod PSM dalam arkib.</p>'
    else:
        lines = "".join(
            f'<tr><td>{i}</td><td>{ui.esc(r["tajuk"])}</td>'
            f'<td><span class="psm-chip">{ui.esc(r["kategori"])}</span></td>'
            f'<td>{ui.esc(r["tahun"] if r["tahun"] is not None else "-")}</td></tr>'
            for i, r in enumerate(rows, start=1)
        )
        body = ('<table class="psm-table"><thead><tr><th>Bil.</th><th>Tajuk PSM</th><th>Kategori</th>'
                f'<th>Tahun</th></tr></thead><tbody>{lines}</tbody></table>')
    st.markdown(f'<div class="psm-card"><div class="psm-h2">Rekod terkini dalam arkib</div>'
                f'<div class="psm-muted" style="margin-bottom:10px">Paparan ringkas sahaja.</div>{body}</div>',
                unsafe_allow_html=True)
