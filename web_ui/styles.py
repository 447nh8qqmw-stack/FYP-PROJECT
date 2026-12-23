"""Design system for the web system (colours, typography, layout).

Colours (navy blue + soft blue):
    navy        #142D4E   header line, headings, main buttons, footer
    muted blue  #315B85   active menu underline, hover, accents
    soft blue   #DCEAF7   hero band, user bar, progress tracks
    background  #F5F7FA   page background
To change the look later, edit the variables in :root below - the Python
pages do not need to change.
"""

BASE_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&display=swap');

:root {
    --psm-navy: #142D4E;
    --psm-navy-2: #1E3A63;
    --psm-blue: #315B85;
    --psm-blue-light: #4F7DAE;
    --psm-soft: #DCEAF7;
    --psm-soft-2: #EEF4FB;
    --psm-bg: #F5F7FA;
    --psm-text: #1B2A3D;
    --psm-text-muted: #5B6B80;
    --psm-border: #DDE5EF;
    --psm-danger: #B42318;
    --psm-radius: 12px;
    --psm-shadow: 0 2px 10px rgba(20, 45, 78, 0.07);
    --psm-font: 'Poppins', 'Segoe UI', system-ui, -apple-system, Roboto, Arial, sans-serif;
}

/* ---------- hide the default Streamlit chrome ---------- */
header[data-testid="stHeader"], [data-testid="stDecoration"], [data-testid="stToolbar"],
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="collapsedControl"], #MainMenu, footer { display: none !important; }

/* <style> blocks take no space */
[data-testid="stElementContainer"]:has(style), .element-container:has(style) { display: none !important; }

/* one font everywhere, except Streamlit's icon font */
html, body, .stApp,
.stApp *:not([data-testid="stIconMaterial"]):not([class*="material"]):not(code):not(pre) {
    font-family: var(--psm-font) !important;
}
/* "Press Enter to submit form" / character counter inside inputs */
[data-testid="InputInstructions"] { display: none !important; }
.stApp { background: var(--psm-bg); color: var(--psm-text); }

[data-testid="stMainBlockContainer"], .block-container {
    padding: 0 !important; max-width: 100% !important;
}
.st-key-psm_root { gap: 0 !important; min-height: 100vh; }

/* ---------- header (like the UPNM website) ---------- */
.st-key-psm_header {
    background: #FFFFFF;
    border-top: 6px solid var(--psm-navy);
    box-shadow: 0 2px 12px rgba(20, 45, 78, 0.08);
    padding: 12px 4vw;
    position: sticky; top: 0; z-index: 990;
}
.st-key-psm_header [data-testid="stHorizontalBlock"] { align-items: center; }
@media (min-width: 769px) {
    /* The menu keeps its full width on one row; the system name wraps onto
       two lines when the window is narrow (e.g. 5 administrator menu items). */
    .st-key-psm_header > [data-testid="stHorizontalBlock"],
    .st-key-psm_header [data-testid="stHorizontalBlock"]:has(.psm-brand) { flex-wrap: wrap !important; }
    .st-key-psm_header [data-testid="stColumn"]:has(.psm-brand),
    .st-key-psm_header [data-testid="column"]:has(.psm-brand) {
        flex: 1 1 0 !important; width: auto !important; min-width: 260px !important;
    }
    .st-key-psm_header [data-testid="stColumn"]:has(.st-key-psm_nav),
    .st-key-psm_header [data-testid="column"]:has(.st-key-psm_nav) {
        flex: 0 0 auto !important; width: auto !important; max-width: 100%;
    }
}

.psm-brand { display: flex; align-items: center; gap: 14px; min-height: 64px; }
.psm-logo { height: 62px; width: auto; display: block; flex-shrink: 0; }
.psm-logo-ph {
    height: 56px; width: 56px; border-radius: 50%; flex-shrink: 0;
    background: var(--psm-soft); color: var(--psm-navy);
    display: flex; align-items: center; justify-content: center;
    font-weight: 700; font-size: 15px; letter-spacing: .04em;
    border: 2px solid var(--psm-blue);
}
.psm-brand-divider { width: 1px; align-self: stretch; background: var(--psm-border); margin: 6px 2px; }
.psm-brand-text { display: flex; flex-direction: column; line-height: 1.25; }
.psm-brand-title {
    color: var(--psm-navy); font-weight: 700; font-size: 17px;
    letter-spacing: .02em; text-transform: uppercase;
}
.psm-brand-sub { color: var(--psm-text-muted); font-size: 12.5px; margin-top: 3px; }

/* menu buttons, laid out in one row on the right */
.st-key-psm_nav [data-testid="stHorizontalBlock"] {
    flex-direction: row !important; flex-wrap: wrap !important;
    justify-content: flex-end; align-items: center; gap: 2px !important;
}
.st-key-psm_nav [data-testid="stColumn"], .st-key-psm_nav [data-testid="column"] {
    width: auto !important; flex: 0 0 auto !important; min-width: 0 !important;
}
.st-key-psm_nav button {
    background: transparent !important; border: none !important; box-shadow: none !important;
    border-radius: 0 !important; border-bottom: 3px solid transparent !important;
    color: var(--psm-text) !important; padding: 10px 10px 7px !important; min-height: 0 !important;
}
.st-key-psm_nav button p {
    font-size: 13.5px !important; font-weight: 500 !important;
    text-transform: uppercase; letter-spacing: .02em; white-space: nowrap;
}
.st-key-psm_nav button:hover { color: var(--psm-blue) !important; background: var(--psm-soft-2) !important; }
.st-key-psm_nav button[kind="primary"],
.st-key-psm_nav button[data-testid="stBaseButton-primary"] {
    border-bottom-color: var(--psm-blue) !important; color: var(--psm-navy) !important;
}
.st-key-psm_nav button[kind="primary"] p,
.st-key-psm_nav button[data-testid="stBaseButton-primary"] p { font-weight: 600 !important; }
.st-key-nav_logout button {
    border: 1.5px solid var(--psm-navy) !important; border-radius: 8px !important;
    color: var(--psm-navy) !important; margin-left: 8px; padding: 7px 14px !important;
}
.st-key-nav_logout button:hover { background: var(--psm-navy) !important; color: #FFFFFF !important; }

/* logged-in user bar under the header */
.psm-userbar {
    background: var(--psm-soft); color: var(--psm-navy); font-size: 13px;
    padding: 8px 4vw; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 6px;
    border-bottom: 1px solid #C9DBEE;
}
.psm-userbar b { font-weight: 600; }
.psm-role {
    display: inline-block; background: var(--psm-navy); color: #FFFFFF; border-radius: 999px;
    font-size: 11px; padding: 2px 10px; margin-left: 6px; letter-spacing: .03em;
}

/* ---------- page body ---------- */
.st-key-psm_page {
    max-width: 1180px; width: 100%; margin: 0 auto; padding: 30px 24px 56px; flex: 1 0 auto;
    min-height: calc(100vh - 250px);   /* keeps the footer at the bottom of short pages */
}
.psm-crumb { color: var(--psm-blue); font-size: 12.5px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; }
.psm-h1 { color: var(--psm-navy); font-size: 28px; font-weight: 700; margin: 4px 0 2px; line-height: 1.25; }
.psm-lead { color: var(--psm-text-muted); font-size: 15px; margin: 0; }
.psm-h2 { color: var(--psm-navy); font-size: 18px; font-weight: 600; margin: 0 0 4px; }
.psm-muted { color: var(--psm-text-muted); font-size: 14px; }

.psm-card, .st-key-psm_action_card, .st-key-psm_form_card, .st-key-arkib_filters, .st-key-arkib_table {
    background: #FFFFFF; border: 1px solid var(--psm-border); border-radius: var(--psm-radius);
    box-shadow: var(--psm-shadow); padding: 22px 24px;
}
.psm-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 16px; }
.psm-stat {
    background: #FFFFFF; border: 1px solid var(--psm-border); border-radius: var(--psm-radius);
    box-shadow: var(--psm-shadow); padding: 18px 20px; border-top: 4px solid var(--psm-blue);
}
.psm-stat:first-child { border-top-color: var(--psm-navy); }
.psm-stat-label { color: var(--psm-text-muted); font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: .05em; }
.psm-stat-value { color: var(--psm-navy); font-size: 32px; font-weight: 700; line-height: 1.2; margin-top: 6px; }
.psm-stat-note { color: var(--psm-text-muted); font-size: 12.5px; margin-top: 2px; }

.psm-bar-row { margin: 12px 0; }
.psm-bar-head { display: flex; justify-content: space-between; font-size: 14px; color: var(--psm-text); margin-bottom: 5px; }
.psm-bar-head span:last-child { color: var(--psm-text-muted); }
.psm-bar-track { height: 9px; background: var(--psm-soft-2); border-radius: 999px; overflow: hidden; border: 1px solid var(--psm-border); }
.psm-bar-fill { height: 100%; background: linear-gradient(90deg, var(--psm-navy), var(--psm-blue-light)); border-radius: 999px; }

.psm-table { width: 100%; border-collapse: collapse; font-size: 14px; }
.psm-table th {
    text-align: left; color: var(--psm-navy); background: var(--psm-soft-2); font-weight: 600;
    padding: 10px 12px; border-bottom: 2px solid var(--psm-soft); font-size: 13px;
}
.psm-table td { padding: 10px 12px; border-bottom: 1px solid var(--psm-border); vertical-align: top; }
.psm-table tr:last-child td { border-bottom: none; }
.psm-chip {
    display: inline-block; background: var(--psm-soft-2); color: var(--psm-blue); border: 1px solid var(--psm-soft);
    border-radius: 999px; padding: 1px 10px; font-size: 12px; white-space: nowrap;
}

.psm-steps { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; }
.psm-step { background: #FFFFFF; border: 1px solid var(--psm-border); border-radius: var(--psm-radius); padding: 20px; box-shadow: var(--psm-shadow); }
.psm-step-no {
    width: 34px; height: 34px; border-radius: 50%; background: var(--psm-navy); color: #FFFFFF;
    display: flex; align-items: center; justify-content: center; font-weight: 600; margin-bottom: 10px;
}
.psm-step-h { color: var(--psm-navy); font-size: 16px; margin: 0 0 6px; font-weight: 600; }
.psm-step p { color: var(--psm-text-muted); font-size: 14px; margin: 0; }

.psm-note {
    background: var(--psm-soft-2); border-left: 4px solid var(--psm-blue); border-radius: 8px;
    padding: 12px 16px; color: var(--psm-navy); font-size: 13.5px;
}

/* ---------- buttons inside pages ---------- */
.st-key-psm_page button[kind="primary"], .st-key-psm_page button[data-testid="stBaseButton-primary"],
.st-key-psm_hero button[kind="primary"], .st-key-psm_hero button[data-testid="stBaseButton-primary"],
.st-key-auth_card button[kind="primary"], .st-key-auth_card button[data-testid="stBaseButton-primary"],
.st-key-auth_card [data-testid="stFormSubmitButton"] button {
    background: var(--psm-navy) !important; border: 1px solid var(--psm-navy) !important;
    color: #FFFFFF !important; border-radius: 8px !important; min-height: 44px; font-weight: 600 !important;
}
.st-key-psm_page button[kind="primary"]:hover, .st-key-psm_page button[data-testid="stBaseButton-primary"]:hover,
.st-key-psm_hero button[kind="primary"]:hover, .st-key-psm_hero button[data-testid="stBaseButton-primary"]:hover,
.st-key-auth_card [data-testid="stFormSubmitButton"] button:hover {
    background: var(--psm-blue) !important; border-color: var(--psm-blue) !important;
}
.st-key-psm_page button[kind="secondary"], .st-key-psm_page button[data-testid="stBaseButton-secondary"],
.st-key-psm_hero button[kind="secondary"], .st-key-psm_hero button[data-testid="stBaseButton-secondary"],
.st-key-auth_card button[kind="secondary"], .st-key-auth_card button[data-testid="stBaseButton-secondary"] {
    background: #FFFFFF !important; border: 1.5px solid var(--psm-navy) !important;
    color: var(--psm-navy) !important; border-radius: 8px !important; min-height: 44px;
}
.st-key-psm_page button[kind="secondary"]:hover, .st-key-psm_page button[data-testid="stBaseButton-secondary"]:hover,
.st-key-psm_hero button[kind="secondary"]:hover, .st-key-psm_hero button[data-testid="stBaseButton-secondary"]:hover,
.st-key-auth_card button[kind="secondary"]:hover, .st-key-auth_card button[data-testid="stBaseButton-secondary"]:hover {
    background: var(--psm-soft-2) !important;
}

/* ---------- form fields ---------- */
.stApp [data-testid="stWidgetLabel"] p { color: var(--psm-navy); font-weight: 600; font-size: 14px; }
.stApp div[data-baseweb="input"], .stApp div[data-baseweb="textarea"] {
    border-radius: 8px !important; border: 1px solid #C7D3E2 !important; background: #FFFFFF !important;
}
.stApp div[data-baseweb="input"]:focus-within, .stApp div[data-baseweb="textarea"]:focus-within {
    border-color: var(--psm-blue) !important; box-shadow: 0 0 0 3px rgba(49, 91, 133, .15) !important;
}
.stApp div[data-baseweb="input"] input { background: #FFFFFF !important; color: var(--psm-text) !important; }

/* ---------- landing hero ---------- */
.st-key-psm_hero {
    background: linear-gradient(120deg, #EEF4FB 0%, #DCEAF7 55%, #C7DCF1 100%);
    padding: 64px 4vw 60px; border-bottom: 1px solid #C9DBEE;
    align-items: center; text-align: center;     /* everything in the hero is centred */
}
.st-key-psm_hero .psm-hero-title, .st-key-psm_hero .psm-hero-text { margin-left: auto; margin-right: auto; }
.psm-hero-kicker { color: var(--psm-blue); font-weight: 600; font-size: 13px; letter-spacing: .08em; text-transform: uppercase; }
.psm-hero-title { color: var(--psm-navy); font-size: 38px; font-weight: 700; line-height: 1.2; margin: 10px 0 12px; max-width: 820px; }
.psm-hero-text { color: #3A4D66; font-size: 16px; max-width: 720px; margin-bottom: 8px; }
.st-key-psm_hero_buttons { width: 100%; max-width: 460px; margin: 6px auto 0 !important; align-self: center; }
.st-key-psm_hero div:has(> .st-key-psm_hero_buttons) { width: 100%; max-width: 460px; margin: 0 auto !important; }

/* ---------- log masuk / daftar ---------- */
.st-key-auth_stage {
    min-height: calc(100vh - 190px); padding: 48px 16px 56px;
    align-items: center; justify-content: center;
    background: var(--psm-auth-bg);
    background-size: cover; background-position: center;
}
.st-key-auth_stage div:has(> .st-key-auth_card) {
    width: 100% !important; max-width: 460px !important;
    margin-left: auto !important; margin-right: auto !important; align-self: center !important;
}
.st-key-auth_card {
    margin-left: auto !important; margin-right: auto !important; align-self: center !important;
    width: 100%; max-width: 450px; background: rgba(255, 255, 255, 0.97);
    border-radius: 14px; border-top: 5px solid var(--psm-navy);
    box-shadow: 0 18px 44px rgba(10, 25, 45, 0.28); padding: 30px 32px 24px;
}
.psm-auth-head { text-align: center; margin-bottom: 6px; }
.psm-auth-head img { height: 64px; width: auto; margin: 0 auto 10px; display: block; }
.psm-auth-system { color: var(--psm-blue); font-size: 12px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; }
.psm-auth-title { color: var(--psm-navy); font-size: 26px; font-weight: 700; margin: 4px 0 2px; }
.psm-auth-sub { color: var(--psm-text-muted); font-size: 14px; }
.psm-auth-alt { text-align: center; color: var(--psm-text-muted); font-size: 13.5px; margin-top: 4px; }
.psm-auth-note { text-align: center; color: var(--psm-text-muted); font-size: 12px; margin-top: 4px; }
.st-key-to_forgot { align-self: flex-end; margin-top: -6px; }
.st-key-auth_card .st-key-to_forgot button,
.st-key-auth_card .st-key-to_forgot button[kind="secondary"],
.st-key-auth_card .st-key-to_forgot button[data-testid="stBaseButton-secondary"],
.st-key-auth_card .st-key-to_forgot button:hover {
    background: transparent !important; border: none !important; box-shadow: none !important;
    min-height: 0 !important; padding: 0 !important; color: var(--psm-blue) !important;
}
.st-key-to_forgot button p { font-size: 13px !important; text-decoration: underline; }
.psm-auth-divider { border: none; border-top: 1px solid var(--psm-border); margin: 6px 0; }

/* ---------- similarity form and results ---------- */
.st-key-psm_form_card { padding: 24px 26px 18px; }
.psm-sum-row { display: grid; grid-template-columns: 110px 1fr; gap: 12px; padding: 8px 0;
    border-bottom: 1px solid var(--psm-border); font-size: 14px; }
.psm-sum-row:last-child { border-bottom: none; }
.psm-sum-label { color: var(--psm-blue); font-weight: 600; }
.psm-sum-value { color: var(--psm-text); white-space: pre-wrap; }
[class*="st-key-match_"] {
    background: #FFFFFF; border: 1px solid var(--psm-border); border-radius: var(--psm-radius);
    box-shadow: var(--psm-shadow); padding: 20px 24px 14px; border-left: 5px solid var(--psm-blue);
}
.st-key-match_1 { border-left-color: var(--psm-navy); }
.psm-match-head { display: flex; gap: 16px; align-items: flex-start; }
.psm-rank {
    flex: 0 0 auto; width: 40px; height: 40px; border-radius: 50%; background: var(--psm-navy);
    color: #FFFFFF; font-weight: 700; display: flex; align-items: center; justify-content: center; font-size: 17px;
}
.psm-match-title { flex: 1 1 auto; min-width: 0; }
.psm-match-name { color: var(--psm-navy); font-weight: 600; font-size: 16px; line-height: 1.35; }
.psm-match-meta { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 6px;
    color: var(--psm-text-muted); font-size: 13px; }
.psm-chip-ok { background: #E7F3EC; color: #1E6B3A; border-color: #CBE6D5; }
.psm-score { flex: 0 0 auto; text-align: right; }
.psm-score-val { color: var(--psm-navy); font-size: 30px; font-weight: 700; line-height: 1.1; }
.psm-score-lbl { color: var(--psm-text-muted); font-size: 12px; }
.psm-bar-big { height: 12px; margin: 14px 0 12px; }
.psm-bar-small { height: 7px; }
.psm-breakdown { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; font-size: 13px; }
.psm-breakdown .psm-bar-head { font-size: 13px; }
.psm-why { font-size: 13.5px; color: var(--psm-text); margin-top: 10px; }
.psm-why b { color: var(--psm-navy); font-weight: 600; }
.psm-excerpt { color: var(--psm-text-muted); font-style: italic; }
.psm-abs-title { color: var(--psm-navy); font-weight: 700; font-size: 17px; }
.psm-abs-label { color: var(--psm-blue); font-weight: 600; font-size: 13px; text-transform: uppercase;
    letter-spacing: .05em; margin: 16px 0 6px; }
.psm-abs-text { white-space: pre-wrap; font-size: 14.5px; line-height: 1.7; color: var(--psm-text);
    text-align: justify; }
.stApp [data-testid="stExpander"] details { border-radius: 10px; border-color: var(--psm-border); }
.stApp [data-testid="stExpander"] summary p { color: var(--psm-blue); font-weight: 600; }

.psm-score-table td:not(:first-child), .psm-score-table th:not(:first-child) { text-align: right; white-space: nowrap; }
.psm-tr-sum td { background: var(--psm-soft-2); }

/* method chooser on Tambah Rekod PSM (looks like tabs) */
.st-key-tambah_kaedah_box [role="radiogroup"] { gap: 8px; flex-wrap: wrap; }
.st-key-tambah_kaedah_box [role="radiogroup"] > label {
    background: #FFFFFF; border: 1.5px solid #C7D3E2; border-radius: 999px; padding: 6px 16px !important;
    margin: 0 !important;
}
.st-key-tambah_kaedah_box [role="radiogroup"] > label:has(input:checked) {
    background: var(--psm-navy); border-color: var(--psm-navy);
}
.st-key-tambah_kaedah_box [role="radiogroup"] > label:has(input:checked) p { color: #FFFFFF !important; }
.st-key-tambah_kaedah_box [role="radiogroup"] > label p { font-weight: 500; font-size: 14px; }

/* ---------- archive list (Pelajar / Pensyarah) ---------- */
[class*="st-key-pl_item_"], [class*="st-key-ps_item_"] {
    background: #FFFFFF; border: 1px solid var(--psm-border); border-radius: var(--psm-radius);
    box-shadow: var(--psm-shadow); padding: 16px 20px 10px; border-left: 4px solid var(--psm-blue);
}
.st-key-pl_filters, .st-key-ps_filters {
    background: #FFFFFF; border: 1px solid var(--psm-border); border-radius: var(--psm-radius);
    box-shadow: var(--psm-shadow); padding: 16px 20px;
}
.psm-brief { color: var(--psm-text); font-size: 14px; line-height: 1.65; margin-top: 8px; }

/* "Dari mana peratus ini datang?" on the Pensyarah search results */
.psm-src { background: var(--psm-soft-2); border: 1px solid #D5E3F2; border-radius: 10px; padding: 12px 16px; margin-top: 4px; }
.psm-src-title { color: var(--psm-navy); font-weight: 600; font-size: 14px; margin-bottom: 6px; }
.psm-src-row { display: grid; grid-template-columns: 1fr 160px 70px; gap: 12px; align-items: center;
    padding: 5px 0; border-bottom: 1px dashed #D5E3F2; font-size: 13.5px; }
.psm-src-text { color: var(--psm-text); }
.psm-src-how { display: block; color: var(--psm-text-muted); font-size: 12px; }
.psm-calc { width: 100%; border-collapse: collapse; font-size: 13px; }
.psm-calc th { text-align: left; color: var(--psm-navy); font-weight: 600; padding: 6px 8px;
               border-bottom: 2px solid #dbe6f3; }
.psm-calc td { padding: 6px 8px; border-bottom: 1px solid #eef3f9; color: var(--psm-text); }
.psm-calc-total td { border-bottom: none; color: var(--psm-navy); font-weight: 600; }
.psm-src-bar { height: 7px; background: #FFFFFF; border-radius: 999px; overflow: hidden; border: 1px solid var(--psm-border); }
.psm-src-bar > div { height: 100%; background: var(--psm-blue); border-radius: 999px; }
.psm-src-val { text-align: right; font-weight: 600; color: var(--psm-navy); }
.psm-match-list { margin: 2px 0 4px 18px; padding: 0; font-size: 14px; color: var(--psm-text); }
.psm-match-list li { margin: 3px 0; }
.psm-src mark { background: #FFE58F; color: inherit; padding: 0 2px; border-radius: 3px; }
@media (max-width: 768px) { .psm-src-row { grid-template-columns: 1fr 60px; } .psm-src-bar { display: none; } }

/* ---------- archive management ---------- */
.st-key-arkib_filters { padding: 16px 20px; }
.st-key-arkib_table { padding: 6px 18px; gap: 0 !important; }
.st-key-row_head { border-bottom: 2px solid var(--psm-soft); padding: 8px 0; }
.psm-th { color: var(--psm-navy); font-weight: 600; font-size: 13px; }
[class*="st-key-row_"]:not(.st-key-row_head) { border-bottom: 1px solid var(--psm-border); padding: 6px 0; }
.psm-td { font-size: 14px; color: var(--psm-text); }
.psm-td-title { font-weight: 500; line-height: 1.35; }
[class*="st-key-row_"] button { min-height: 32px !important; padding: 2px 8px !important; }
[class*="st-key-row_"] button p { font-size: 12.5px !important; }
[class*="st-key-padam_"] button { color: var(--psm-danger) !important; border-color: #E9B4AE !important; }
.st-key-btn_padam_sah button { background: var(--psm-danger) !important; border-color: var(--psm-danger) !important;
    color: #FFFFFF !important; }
.st-key-arkib_panel {
    background: var(--psm-soft-2); border: 1px solid #C9DBEE; border-radius: var(--psm-radius);
    padding: 18px 22px; margin: 8px 0 12px;
}

/* ---------- footer ---------- */
.psm-footer {
    background: var(--psm-navy); color: #D6E2F0; font-size: 13px;
    padding: 18px 4vw; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px;
}
.psm-footer b { color: #FFFFFF; font-weight: 600; }

/* ---------- small screens ---------- */
@media (max-width: 768px) {
    .st-key-psm_header { position: static; padding: 10px 16px; }
    .psm-logo { height: 46px; }
    .psm-brand-title { font-size: 14px; }
    .psm-brand-sub { display: none; }
    .st-key-psm_nav [data-testid="stHorizontalBlock"] { justify-content: flex-start; }
    .psm-hero-title { font-size: 28px; }
    .psm-h1 { font-size: 23px; }
    .st-key-auth_card { padding: 24px 20px 20px; }
    .st-key-auth_stage { padding: 28px 12px 36px; }
    .psm-match-head { flex-wrap: wrap; }
    .psm-score { text-align: left; }
    .psm-breakdown { grid-template-columns: 1fr; }
    .psm-sum-row { grid-template-columns: 1fr; gap: 2px; }
}
"""

# Used on the Log Masuk / Daftar pages when assets/background.* does not exist yet.
DEFAULT_AUTH_BACKGROUND = (
    "radial-gradient(circle at 15% 20%, rgba(255,255,255,0.55) 0, rgba(255,255,255,0) 40%),"
    "radial-gradient(circle at 85% 80%, rgba(79,125,174,0.35) 0, rgba(79,125,174,0) 45%),"
    "linear-gradient(135deg, #DCEAF7 0%, #A9C6E6 55%, #315B85 100%)"
)


def auth_background_css(image_data_uri=None) -> str:
    """CSS value for the Log Masuk / Daftar background.

    With a photo, a navy overlay keeps the white form readable on any image.
    """
    if image_data_uri:
        value = ("linear-gradient(rgba(20,45,78,0.45), rgba(20,45,78,0.45)), "
                 f"url('{image_data_uri}')")
    else:
        value = DEFAULT_AUTH_BACKGROUND
    return ":root { --psm-auth-bg: " + value + "; }"
