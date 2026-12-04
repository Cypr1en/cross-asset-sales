"""Design system of the dashboard: two interfaces, one set of components.

  classic   light, clean, sans-serif (default)
  terminal  black background, orange accents, monospace: a trading-terminal look

Colour rules (each colour has exactly one job):
  identity  ASSET  one accent per asset class (page header, KPI cards, chips)
  series    SERIES fixed order for multi-line charts, never cycled
  polarity  heatmaps go red (down) -> neutral -> blue (up); text deltas are green/red AND carry
            an arrow, so colour is never the only signal
Mode-dependent colours (INK, GRID, ASSET, SERIES…) are read as ui.INK etc.: the module
__getattr__ returns the value of the current interface. Components are rendered with st.html
(no markdown parsing) after French number formatting when the page is in French.
"""

# base64 encodes the sparkline SVGs; html escapes text; math tests for NaN.
import base64
import html as _html  # escape text placed inside HTML
import math  # ceil for the grid of small multiples

# NumPy, pandas, Plotly and Streamlit.
import numpy as np
import pandas as pd  # series and tables
import plotly.graph_objects as go  # chart objects
import streamlit as st  # st.html, session state

# Language helpers, re-exported so views can write ui.t(...), ui.L(...).
from cas.i18n import L, is_fr, localize_html, localize_text, t  # noqa: F401  (re-exported)

# The two layouts and the default one.
MODES = {"classic": ("Classic", "Classique"), "terminal": ("Terminal", "Terminal")}
DEFAULT_MODE = "classic"  # layout of a first visit

# Colour palettes of each layout: text, grid, page and surface colours, up / down colours, chart series, heatmap ends, one colour per asset class.
PALETTES = {
    "classic": dict(
        INK="#0b0b0b", INK2="#52514e", MUTED="#898781", GRID="#ecebe6", AXIS="#c3c2b7", PAGE="#f6f7f9",
        SURFACE="#ffffff", SURFACE2="#fafaf8", BORDER="#e6e5e0", UP="#0a7a2f", DOWN="#c62f2f",
        UP_BG="#e7f4ec", DOWN_BG="#fbeaea", FLAT_BG="#f0efec",
        SERIES=["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"],
        DIVERGING=[[0.0, "#c62f2f"], [0.5, "#f0efec"], [1.0, "#2a78d6"]], HEAT_MID=(0xF0, 0xEF, 0xEC),
        HEAT_UP=(0x2A, 0x78, 0xD6), HEAT_DOWN=(0xC6, 0x2F, 0x2F),
        FONT_FAMILY='-apple-system, BlinkMacSystemFont, "Segoe UI", Inter, system-ui, sans-serif',
        ASSET={"cross": "#0b0b0b", "macro": "#52514e", "news": "#52514e", "about": "#2a78d6",
               "equity": "#2a78d6", "rates": "#6250d6", "credit": "#d6588a", "fi": "#104281", "fx": "#1baf7a",
               "commo": "#d99400", "vol": "#eb6834", "deriv": "#eb6834", "struct": "#eb6834"},
    ),
    "terminal": dict(
        INK="#e6e6e6", INK2="#b0b0b0", MUTED="#7a7a7a", GRID="#1f1f1f", AXIS="#3d3d3d", PAGE="#000000",
        SURFACE="#0b0b0b", SURFACE2="#141414", BORDER="#2a2a2a", UP="#00d66b", DOWN="#ff4d4d",
        UP_BG="#062b18", DOWN_BG="#2e0d0d", FLAT_BG="#1a1a1a",
        SERIES=["#4a9bff", "#ff8a3d", "#1fd39a", "#ffc21a", "#f27fb0", "#3cc33c", "#9c8cff", "#ff5a57"],
        DIVERGING=[[0.0, "#ff4d4d"], [0.5, "#161616"], [1.0, "#4a9bff"]], HEAT_MID=(0x16, 0x16, 0x16),
        HEAT_UP=(0x2E, 0x8B, 0xFF), HEAT_DOWN=(0xFF, 0x4D, 0x4D),
        FONT_FAMILY='"IBM Plex Mono", "SFMono-Regular", Menlo, Consolas, monospace',
        ASSET={"cross": "#ff8000", "macro": "#a0a0a0", "news": "#a0a0a0", "about": "#ff8000",
               "equity": "#4a9bff", "rates": "#9c8cff", "credit": "#f27fb0", "fi": "#00c8ff", "fx": "#1fd39a",
               "commo": "#ffb000", "vol": "#ff8000", "deriv": "#ff8000", "struct": "#ff8000"},
    ),
}
# Name of each asset class in English and French (used in headers and chips).
ASSET_LABELS = {
    "cross": ("Cross-asset", "Multi-actifs"), "macro": ("Macro & central banks", "Macro et banques centrales"),
    "news": ("News", "Actualités"), "about": ("Introduction", "Introduction"), "equity": ("Equity", "Actions"),
    "rates": ("Rates", "Taux"), "credit": ("Credit", "Crédit"), "fi": ("Fixed income", "Obligations"),
    "fx": ("FX", "Change"), "commo": ("Commodities", "Matières premières"), "vol": ("Volatility", "Volatilité"),
    "deriv": ("Derivatives", "Dérivés"), "struct": ("Structured products", "Produits structurés"),
}


# Current layout (stored in the session).
def mode() -> str:
    return st.session_state.get("ui_mode", DEFAULT_MODE)


# Palette of the current layout.
def pal() -> dict:
    return PALETTES[mode()]


# ui.ASSET['rates'] → (label in the current language, colour in the current layout).
class _AssetView:
    """ui.ASSET[key] -> (label in the current language, colour in the current interface)."""

    def __getitem__(self, key):
        return L(ASSET_LABELS[key]), pal()["ASSET"][key]  # label in the current language, colour of the current layout

    def __contains__(self, key):
        return key in ASSET_LABELS  # so that 'rates' in ui.ASSET works


# Single instance used everywhere.
ASSET = _AssetView()


# ui.INK, ui.GRID, ui.SERIES... return the colour of the current layout (module-level attribute lookup).
def __getattr__(name):  # ui.INK, ui.GRID, ui.SERIES… follow the current interface
    p = PALETTES[mode()]
    if name in p:  # a colour name of the palette
        return p[name]
    raise AttributeError(name)  # any other name: normal Python error


# --- CSS ------------------------------------------------------------------------------------
# Page styles: cards, KPI tiles, tables, insight boxes, introduction page. Colours come from CSS variables.
BASE_CSS = """
.stApp { background: var(--page); }
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button { min-height: 1.9rem; padding: .1rem .6rem; }
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button p { font-size: .8rem; }
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p { font-size: .75rem; color: var(--muted); }
[data-testid="stMainBlockContainer"], .block-container { padding-top: 5rem !important; padding-bottom: 3rem; max-width: 1480px; }
h1, h2, h3, h4 { letter-spacing: -0.01em; }
.cas-head { margin: 0 0 .2rem 0; }
.cas-kicker { display:flex; align-items:center; gap:.45rem; font-size:.78rem; font-weight:600;
  text-transform:uppercase; letter-spacing:.06em; color:var(--ink2); }
.cas-kicker .dot { width:.62rem; height:.62rem; border-radius:50%; background:var(--accent); }
.cas-head h1 { font-size:1.9rem; font-weight:700; margin:.15rem 0 .25rem 0; padding:0; color:var(--ink); }
.cas-head .lede { color:var(--ink2); font-size:.98rem; margin:0; max-width:980px; line-height:1.5; }
.cas-head .asof { color:var(--muted); font-size:.78rem; margin-top:.35rem; }
.cas-sec { margin:1.4rem 0 .1rem 0; border-top:1px solid var(--border); padding-top:1.1rem; }
.cas-sec h3 { font-size:1.18rem; font-weight:650; margin:0; padding:0; color:var(--ink); }
.cas-sec p { color:var(--ink2); font-size:.9rem; margin:.2rem 0 0 0; line-height:1.45; }
.cas-kpis { display:grid; grid-template-columns:repeat(auto-fill, minmax(190px, 1fr)); gap:.7rem; }
.cas-kpi { background:var(--surface); border:1px solid var(--border); border-radius:var(--radius);
  padding:.7rem .85rem .6rem .85rem; border-top:3px solid var(--accent); box-shadow:var(--shadow); }
.cas-kpi .lab { font-size:.78rem; color:var(--ink2); font-weight:600; white-space:nowrap; overflow:hidden;
  text-overflow:ellipsis; }
.cas-kpi .val { font-size:1.45rem; font-weight:700; color:var(--ink); margin:.1rem 0 0 0; white-space:nowrap;
  font-variant-numeric: tabular-nums; }
.cas-kpi .unit { font-size:.78rem; color:var(--muted); font-weight:500; margin-left:.2rem; }
.cas-kpi .row { display:flex; justify-content:space-between; align-items:flex-end; gap:.4rem; }
.cas-kpi .sub { font-size:.74rem; color:var(--muted); margin-top:.15rem; font-variant-numeric: tabular-nums; }
.cas-kpi img { display:block; }
.d-up { color:var(--up); font-weight:600; } .d-dn { color:var(--down); font-weight:600; }
.d-fl { color:var(--muted); font-weight:600; }
.cas-pill { display:inline-block; padding:.08rem .45rem; border-radius:999px; font-size:.76rem;
  font-weight:600; font-variant-numeric: tabular-nums; white-space:nowrap; }
.cas-pill.d-up { background:var(--up-bg); } .cas-pill.d-dn { background:var(--down-bg); }
.cas-pill.d-fl { background:var(--flat-bg); }
.cas-chip { display:inline-flex; align-items:center; gap:.3rem; padding:.1rem .5rem; border-radius:999px;
  font-size:.74rem; font-weight:600; border:1px solid var(--border); background:var(--surface); color:var(--ink);
  margin:0 .25rem .25rem 0; white-space:nowrap; }
.cas-chip i { width:.5rem; height:.5rem; border-radius:50%; display:inline-block; }
.cas-box { border-radius:var(--radius); padding:.75rem .95rem; margin:.35rem 0 .2rem 0; font-size:.9rem;
  line-height:1.5; border:1px solid; color:var(--ink); }
.cas-box b.t { display:block; font-size:.78rem; text-transform:uppercase; letter-spacing:.05em;
  margin-bottom:.2rem; }
.cas-box.read { background:var(--read-bg); border-color:var(--read-bd); } .cas-box.read b.t { color:var(--read-t); }
.cas-box.link { background:var(--link-bg); border-color:var(--link-bd); } .cas-box.link b.t { color:var(--link-t); }
.cas-box.sales { background:var(--sales-bg); border-color:var(--sales-bd); } .cas-box.sales b.t { color:var(--sales-t); }
.cas-box.warn { background:var(--warn-bg); border-color:var(--border); } .cas-box.warn b.t { color:var(--ink2); }
.cas-box.signal { background:var(--surface); border-color:var(--border); border-left:4px solid var(--accent); }
.cas-box.signal b.t { color:var(--ink); }
.cas-box ul { margin:.2rem 0 0 1.05rem; padding:0; } .cas-box li { margin:.1rem 0; }
.cas-box a, .cas-news a, .cas-hero a { color:var(--link); }
.cas-note { color:var(--ink2); font-size:.82rem; margin:-.3rem 0 .4rem 0; line-height:1.45; }
.cas-src { color:var(--muted); font-size:.74rem; margin:.1rem 0 .2rem 0; }
table.cas-t { width:100%; border-collapse:separate; border-spacing:0; background:var(--surface); font-size:.86rem;
  border:1px solid var(--border); border-radius:var(--radius); overflow:hidden; color:var(--ink); }
table.cas-t th { text-align:right; font-weight:600; color:var(--th); font-size:.74rem; text-transform:uppercase;
  letter-spacing:.04em; padding:.5rem .65rem; background:var(--surface2); border-bottom:1px solid var(--border);
  white-space:nowrap; }
table.cas-t td { text-align:right; padding:.42rem .65rem; border-bottom:1px solid var(--row);
  font-variant-numeric: tabular-nums; white-space:nowrap; }
table.cas-t tr:last-child td { border-bottom:none; }
table.cas-t th:first-child, table.cas-t td:first-child { text-align:left; }
table.cas-t td.l, table.cas-t th.l { text-align:left; }
table.cas-t td.wrap { white-space:normal; min-width:220px; color:var(--ink2); text-align:left; }
table.cas-t tr.grp td { background:var(--surface2); font-weight:650; color:var(--grp); font-size:.78rem;
  text-transform:uppercase; letter-spacing:.04em; }
table.cas-t td .nm { font-weight:600; color:var(--ink); }
table.cas-t td .mut { color:var(--muted); font-size:.76rem; }
.cas-cb { background:var(--surface); border:1px solid var(--border); border-radius:var(--radius);
  padding:.85rem .95rem; height:100%; color:var(--ink); }
.cas-cb .bank { font-weight:700; font-size:1rem; }
.cas-cb .gov { color:var(--ink2); font-size:.8rem; }
.cas-cb .rate { font-size:1.6rem; font-weight:700; margin:.3rem 0 0 0; font-variant-numeric: tabular-nums; }
.cas-cb .meta { font-size:.8rem; color:var(--ink2); line-height:1.55; margin-top:.25rem; }
.cas-cb .meta b { color:var(--ink); }
.cas-news { background:var(--surface); border:1px solid var(--border); border-radius:var(--radius);
  padding:.85rem 1rem; margin-bottom:.15rem; color:var(--ink); }
.cas-news .src { font-size:.75rem; color:var(--muted); }
.cas-news a.ttl { font-weight:650; font-size:1.02rem; color:var(--ink); text-decoration:none; line-height:1.35; }
.cas-news a.ttl:hover { text-decoration:underline; }
.cas-news .sum { color:var(--ink2); font-size:.88rem; margin:.3rem 0; line-height:1.5; }
.cas-news .why { font-size:.85rem; color:var(--ink); line-height:1.5; margin-top:.35rem; }
.cas-hero { background:var(--surface); border:1px solid var(--border); border-radius:calc(var(--radius) + 4px);
  padding:1.6rem 1.8rem; border-left:6px solid var(--accent); color:var(--ink); box-shadow:var(--shadow); }
.cas-hero h1 { font-size:2.3rem; font-weight:750; margin:.1rem 0 .2rem 0; padding:0; color:var(--ink); }
.cas-hero .role { font-size:1.08rem; color:var(--ink2); margin:0 0 .8rem 0; }
.cas-hero .pitch { font-size:1rem; line-height:1.6; max-width:900px; margin:0 0 1rem 0; }
.cas-btn { display:inline-flex; align-items:center; gap:.45rem; padding:.45rem .9rem; border-radius:999px;
  background:var(--accent); color:var(--on-accent) !important; font-weight:650; font-size:.9rem;
  text-decoration:none !important; }
.cas-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(260px, 1fr)); gap:.8rem; }
.cas-card { background:var(--surface); border:1px solid var(--border); border-radius:var(--radius);
  padding:.85rem 1rem; color:var(--ink); box-shadow:var(--shadow); }
.cas-card h4 { margin:0 0 .35rem 0; padding:0; font-size:.98rem; font-weight:700; display:flex; gap:.45rem;
  align-items:center; color:var(--ink); }
.cas-card h4 i { width:.6rem; height:.6rem; border-radius:50%; display:inline-block; }
.cas-card p, .cas-card li { font-size:.87rem; color:var(--ink2); line-height:1.5; margin:.1rem 0; }
.cas-card ul { margin:.2rem 0 0 1rem; padding:0; }
.cas-step { font-size:.74rem; font-weight:700; color:var(--accent); text-transform:uppercase; letter-spacing:.06em; }
section[data-testid="stSidebar"] .cas-side { font-size:.78rem; color:var(--ink2); line-height:1.5; }
section[data-testid="stSidebar"] .cas-side a { color:var(--link); }
"""

# CSS variable values of each layout.
VARS = {
    "classic": dict(page="#f6f7f9", surface="#ffffff", surface2="#fafaf8", ink="#0b0b0b", ink2="#52514e",
                    muted="#898781", border="#e6e5e0", row="#f0efea", th="#52514e", grp="#0b0b0b", up="#0a7a2f",
                    down="#c62f2f", **{"up-bg": "#e7f4ec", "down-bg": "#fbeaea", "flat-bg": "#f0efec",
                                       "read-bg": "#f2f7fd", "read-bd": "#d3e3f7", "read-t": "#1c5cab",
                                       "link-bg": "#f4f2fd", "link-bd": "#dcd7f6", "link-t": "#4a3aa7",
                                       "sales-bg": "#fdf7ec", "sales-bd": "#f3e1bd", "sales-t": "#8a5a00",
                                       "warn-bg": "#f7f7f5", "on-accent": "#ffffff"},
                    link="#1c5cab", radius="12px", shadow="0 1px 2px rgba(16,24,40,.04)"),
    "terminal": dict(page="#000000", surface="#0b0b0b", surface2="#141414", ink="#e6e6e6", ink2="#b0b0b0",
                     muted="#7a7a7a", border="#2a2a2a", row="#1a1a1a", th="#ff8000", grp="#ffb000", up="#00d66b",
                     down="#ff4d4d", **{"up-bg": "#062b18", "down-bg": "#2e0d0d", "flat-bg": "#1a1a1a",
                                        "read-bg": "#06121f", "read-bd": "#16324f", "read-t": "#4a9bff",
                                        "link-bg": "#100c22", "link-bd": "#2c2552", "link-t": "#9c8cff",
                                        "sales-bg": "#1c1200", "sales-bd": "#4a3300", "sales-t": "#ffb000",
                                        "warn-bg": "#111111", "on-accent": "#000000"},
                     link="#4a9bff", radius="2px", shadow="none"),
}

# Extra styles of the Terminal layout: black background, monospace font, orange accents, dark widgets.
TERMINAL_CSS = """
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&display=swap');
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button,
[data-testid="stSidebar"], .react-aria-Popover, [role="listbox"], .cas-kpi, .cas-box, table.cas-t,
.cas-cb, .cas-news, .cas-hero, .cas-card, .cas-head, .cas-sec { font-family: "IBM Plex Mono", Menlo, monospace !important; }
.stApp, .stApp p, .stApp li, .stApp label, [data-testid="stWidgetLabel"] p, [data-testid="stCaptionContainer"],
[data-testid="stMarkdownContainer"] { color: var(--ink); }
header[data-testid="stHeader"] { background: transparent !important; }
section[data-testid="stSidebar"], section[data-testid="stSidebar"] > div { background: #070707 !important; }
section[data-testid="stSidebar"] { border-right: 1px solid #262626; }
[data-testid="stSidebarNav"] span, [data-testid="stSidebarNavItems"] span,
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] * { color: #b0b0b0 !important; }
[data-testid="stSidebarNavLink"][aria-current="page"], [data-testid="stSidebarNavLink"]:hover {
  background: #1c1c1c !important; }
[data-testid="stSidebarNavLink"][aria-current="page"] span { color: #ff8000 !important; }
/* inputs: selectbox, number and text inputs (react-aria widgets, Streamlit >= 1.6x) */
.stSelectbox [role="group"], .stMultiSelect [role="group"], [data-testid="stNumberInputContainer"],
[data-testid="stTextInputRootElement"], .stTextInput [role="group"], .stDateInput [role="group"] {
  background: #111 !important; border-color: #333 !important; }
.stSelectbox input, .stMultiSelect input, .stNumberInput input, .stTextInput input, .stDateInput input {
  color: #e6e6e6 !important; background: transparent !important; -webkit-text-fill-color: #e6e6e6; }
.stSelectbox button svg, .stMultiSelect button svg { fill: #b0b0b0 !important; color: #b0b0b0 !important; }
[data-testid="stNumberInputStepUp"], [data-testid="stNumberInputStepDown"] { background: #161616 !important;
  color: #e6e6e6 !important; }
/* dropdown lists */
.react-aria-Popover, [role="listbox"] { background: #111 !important; border-color: #333 !important; }
[role="option"] { color: #e6e6e6 !important; background: #111 !important; }
[role="option"][data-focused="true"], [role="option"][data-hovered="true"], [role="option"]:hover,
[role="option"][aria-selected="true"] { background: #222 !important; }
/* buttons, segmented controls and pills */
.stButton button, .stDownloadButton button, [data-testid^="stBaseButton"] { background: #111 !important;
  color: #e6e6e6 !important; border-color: #333 !important; border-radius: 2px !important; }
button[data-variant="segmented_control"], button[data-variant="pills"] { background: #111 !important;
  color: #e6e6e6 !important; border-color: #333 !important; border-radius: 2px !important; }
button[data-variant="segmented_control"] *, button[data-variant="pills"] * { color: #e6e6e6 !important; }
button[data-variant="segmented_control"][data-selected="true"], button[data-variant="pills"][data-selected="true"] {
  background: #ff8000 !important; border-color: #ff8000 !important; }
button[data-variant="segmented_control"][data-selected="true"] *, button[data-variant="pills"][data-selected="true"] * {
  color: #000 !important; }
/* sliders and toggles: the light theme's blue turned to terminal orange */
.stSlider [role="group"] { filter: hue-rotate(178deg) saturate(1.4); }
[data-testid="stSliderTickBar"] p { color: #7a7a7a !important; }
[data-testid="stCheckbox"] label > div:not([data-testid]) { filter: hue-rotate(178deg) saturate(1.4); }
/* expanders, alerts */
[data-testid="stExpander"] details, [data-testid="stExpander"] > div { background: #0b0b0b; border-color: #2a2a2a !important; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * { color: #e6e6e6 !important; }
[data-testid="stAlertContainer"] { background: #1c1200 !important; color: #e6e6e6 !important; }
.modebar { background: transparent !important; }
.cas-head h1, .cas-hero h1 { color: #ff8000; letter-spacing: 0; }
.cas-kicker { color: #ffb000; }
.cas-sec h3 { color: #ffb000; text-transform: uppercase; font-size: 1.02rem; letter-spacing: .04em; }
.cas-sec { border-top: 1px solid #2a2a2a; }
"""


# Send the CSS of the current layout: its variables, the base styles, and the Terminal overrides if chosen.
def inject_css() -> None:
    v = VARS[mode()]  # CSS variables of the current layout
    root = ":root{" + "".join(f"--{k}:{val};" for k, val in v.items()) + "--accent:" + pal()["ASSET"]["cross"] + ";}"  # declare them, plus the accent colour
    st.html("<style>" + root + BASE_CSS + (TERMINAL_CSS if mode() == "terminal" else "") + "</style>")  # one <style> block: variables, base styles, Terminal overrides


# Render HTML: strip indentation, apply French number formatting when needed, then display.
def show(markup: str, container=None) -> None:
    """Render an HTML component (one line per source line, French numbers if needed)."""
    html = localize_html("\n".join(line.strip() for line in markup.strip().splitlines()))  # strip the indentation of each line, French numbers if needed
    (container or st).html(html)  # draw in the given container, else on the page


# Escape text before putting it inside HTML.
def esc(x) -> str:
    return _html.escape(str(x))


# --- Number formatting ----------------------------------------------------------------------
# True for a real number (not None, not NaN).
def isnum(x) -> bool:
    return x is not None and isinstance(x, (int, float, np.floating, np.integer)) and not math.isnan(x)


# Price level: 2 decimals above 10, 4 below (FX rates), or the decimals asked.
def fmt_level(x, decimals: int | None = None) -> str:
    if not isnum(x):
        return "n/a"
    if decimals is not None:  # decimals asked by the caller
        return f"{x:,.{decimals}f}"
    return f"{x:,.2f}" if abs(x) >= 10 else f"{x:,.4f}"  # 2 decimals above 10, 4 below (FX rates)


# Yield in %: 2 decimals, or 3 when the third one matters.
def fmt_rate(x) -> str:
    """A yield or policy rate: 2 decimals, 3 if needed (3.875 %)."""
    if not isnum(x):  # missing value
        return "n/a"
    return f"{x:.2f}%" if round(x, 2) == round(x, 3) else f"{x:.3f}%"  # 3 decimals only when the third one is not zero


# A change with its unit: % (from a fraction), bp, percentage points or plain number.
def delta_txt(x, kind: str = "pct") -> str:
    """Signed change: kind pct (x is a fraction), bp, pts (index points / vol points), pp."""
    if not isnum(x):  # missing value
        return "n/a"
    if kind == "pct":  # fraction → % with sign
        return f"{x * 100:+.2f}%"
    if kind == "bp":  # basis points
        return f"{x:+.0f} bp"
    if kind == "pp":  # percentage points
        return f"{x:+.2f} pp"
    return f"{x:+.2f}"  # plain number with sign


# CSS class of a change: up, down or flat.
def delta_class(x, eps: float = 1e-12) -> str:
    if not isnum(x) or abs(x) < eps:
        return "d-fl"
    return "d-up" if x > 0 else "d-dn"  # up colour if positive, down colour otherwise


# Coloured change with an arrow (never colour alone).
def delta_html(x, kind: str = "pct", pill: bool = False) -> str:
    if not isnum(x):
        return '<span class="d-fl">n/a</span>'
    arrow = "▲" if x > 0 else "▼" if x < 0 else "■"  # up, down or flat arrow
    return f'<span class="{"cas-pill " if pill else ""}{delta_class(x)}">{arrow} {delta_txt(x, kind)}</span>'  # arrow and value in the up / down colour


# Ordinal: 1st, 2nd, 63rd in English; 1er, 2e in French (percentile ranks).
def ordinal(n: float) -> str:
    """1st / 2nd / 3rd… in English; 1er / 2e / 3e… in French."""
    if not isnum(n):  # missing value
        return "n/a"
    n = int(round(n))  # whole number
    if is_fr():  # French: 1er, 2e, 3e…
        return "1er" if n == 1 else f"{n}e"
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")  # English: 11th, 12th, 13th, else st / nd / rd / th
    return f"{n}{suffix}"  # e.g. 63rd


# --- Components ------------------------------------------------------------------------------
# Page header: asset-class tag, title, one-line purpose and data date.
def page_header(title: str, lede: str, asset: str, asof: str | None = None) -> None:
    label, colour = ASSET[asset]
    # Header HTML: coloured tag, title, purpose line, optional data date.
    show(f"""
    <div class="cas-head" style="--accent:{colour}">
    <div class="cas-kicker"><span class="dot"></span>{esc(label)}</div>
    <h1>{esc(title)}</h1>
    <p class="lede">{lede}</p>
    {f'<div class="asof">{esc(asof)}</div>' if asof else ''}
    </div>""")


# Section title with an optional subtitle.
def section(title: str, sub: str | None = None) -> None:
    show(f'<div class="cas-sec"><h3>{esc(title)}</h3>{f"<p>{sub}</p>" if sub else ""}</div>')


# One-sentence explanation under a chart or table.
def note(text: str) -> None:
    """One-sentence explanation under a figure: every figure is explained."""
    show(f'<div class="cas-note">{text}</div>')  # grey sentence


# Source line at the bottom of a page.
def source(text: str) -> None:
    show(f'<div class="cas-src">{t("Source", "Source")}{" :" if is_fr() else ":"} {text}</div>')


# Default titles of the four kinds of insight box.
BOX_TITLES = {"read": ("How to read it", "Comment le lire"), "link": ("Cross-asset link", "Lien entre classes d'actifs"),
              "sales": ("Sales angle", "Angle commercial"), "warn": ("Data caveat", "Limite des données"),
              "signal": ("Signal", "Signal")}


# Insight box (how to read it / cross-asset link / sales angle / data caveat).
def insight(kind: str, body: str, title: str | None = None, accent: str | None = None) -> None:
    style = f' style="--accent:{accent}"' if accent else ""
    show(f'<div class="cas-box {kind}"{style}><b class="t">{esc(title or L(BOX_TITLES[kind]))}</b>{body}</div>')  # box with its title and text


# Small coloured label.
def chip(text: str, colour: str) -> str:
    return f'<span class="cas-chip"><i style="background:{colour}"></i>{esc(text)}</span>'


# Label of an asset class in its colour.
def asset_chip(key: str) -> str:
    label, colour = ASSET[key]
    return chip(label, colour)  # chip in the asset-class colour


# Tiny line chart of the last 3 months, drawn as an SVG image (no Plotly needed).
def sparkline(s: pd.Series, colour: str, w: int = 92, h: int = 30) -> str:
    """Tiny line of the last ~3 months as an <img> (st.html strips inline <svg>)."""
    s = s.dropna().iloc[-66:]  # about 3 months of trading days
    if len(s) < 3:  # too short to draw
        return ""
    v = s.to_numpy(dtype=float)  # values as numbers
    # Scale the values to the box height and join the points into a polyline.
    lo, hi = v.min(), v.max()
    span = hi - lo or 1.0  # avoid dividing by zero on a flat series
    xs = np.linspace(1, w - 1, len(v))  # x positions across the box
    ys = h - 2 - (v - lo) / span * (h - 4)  # y positions (SVG y goes down)
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))  # x,y pairs of the polyline
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'  # line plus a dot on the last value
           f'<polyline points="{pts}" fill="none" stroke="{colour}" stroke-width="1.6" '
           f'stroke-linejoin="round" stroke-linecap="round"/>'
           f'<circle cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="2.2" fill="{colour}"/></svg>')
    # Embedded as a data URI image (Streamlit strips inline SVG).
    return (f'<img alt="" width="{w}" height="{h}" '
            f'src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}"/>')


# KPI tile: label, value, coloured change, sub-text, optional sparkline and tooltip.
def kpi(label: str, value: str, delta=None, kind: str = "pct", sub: str = "", asset: str = "equity",
        spark: pd.Series | None = None, unit: str = "", title: str = "") -> str:
    colour = ASSET[asset][1]
    sp = sparkline(spark, colour) if spark is not None else ""  # mini chart, if a series was given
    d = delta_html(delta, kind, pill=True) if delta is not None else ""  # coloured change pill, if a change was given
    tip = f' title="{esc(title)}"' if title else ""  # tooltip on hover, if given
    return (f'<div class="cas-kpi" style="--accent:{colour}"{tip}><div class="lab">{esc(label)}</div>'  # tile HTML
            f'<div class="row"><div><div class="val">{value}<span class="unit">{esc(unit)}</span></div>'
            f'<div>{d}</div></div>{sp}</div><div class="sub">{sub}</div></div>')


# Grid of KPI tiles that wraps to the screen width.
def kpi_grid(cards: list[str], min_width: int = 190, container=None) -> None:
    show(f'<div class="cas-kpis" style="grid-template-columns:repeat(auto-fill, minmax({min_width}px, 1fr))">'
         + "".join(cards) + "</div>", container)


# HTML table: escaped headers, left-aligned first columns, optional group rows.
def html_table(header: list[str], rows: list[list[str]], left_cols: int = 1,
               groups: dict[int, str] | None = None, wrap_cols: tuple[int, ...] = ()) -> str:
    """rows hold ready-made HTML cells; groups = {row index: group title} inserts a band;
    wrap_cols = columns of free text (left-aligned, wrapping)."""
    # CSS class of column j: wrapped text, left-aligned or right-aligned (numbers).
    def cls(j):
        return "wrap" if j in wrap_cols else "l" if j < left_cols else ""
    th = "".join(f'<th class="{"l" if (i < left_cols or i in wrap_cols) else ""}">{esc(hd)}</th>'  # header cells
                 for i, hd in enumerate(header))
    body = []  # body rows
    # Body rows, with a group header row where `groups` says so.
    for i, r in enumerate(rows):
        if groups and i in groups:
            body.append(f'<tr class="grp"><td colspan="{len(header)}">{esc(groups[i])}</td></tr>')
        tds = "".join(f'<td class="{cls(j)}">{c}</td>' for j, c in enumerate(r))  # cells of this row
        body.append(f"<tr>{tds}</tr>")  # add the row
    return f'<table class="cas-t"><thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table>'  # full table HTML


# --- Charts ----------------------------------------------------------------------------------
# Plotly toolbar: no logo, no selection tools, PNG export at 2x.
PLOT_CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"],
               "toImageButtonOptions": {"format": "png", "scale": 2}}


# Common chart style: fonts, colours, margins, legend, hover, axes of the current layout.
def style(fig: go.Figure, height: int = 330, ytitle: str | None = None, xtitle: str | None = None,
          legend: bool = True, hover: str = "x unified", ysuffix: str = "", yformat: str | None = None,
          margin: dict | None = None) -> go.Figure:
    p = pal()  # colours of the current layout
    fig.update_layout(  # size, theme, fonts, background, margins, hover box, legend
        height=height, template="plotly_dark" if mode() == "terminal" else "plotly_white",
        font=dict(family=p["FONT_FAMILY"], size=12, color=p["INK2"]),
        paper_bgcolor=p["SURFACE"], plot_bgcolor=p["SURFACE"],
        margin=margin or dict(l=10, r=10, t=36 if legend else 14, b=10), hovermode=hover,
        hoverlabel=dict(bgcolor=p["SURFACE2"], bordercolor=p["BORDER"], font=dict(color=p["INK"], size=12,
                                                                                    family=p["FONT_FAMILY"])),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, title_text="",
                    font=dict(size=12, color=p["INK2"]), bgcolor="rgba(0,0,0,0)"),
    )
    fig.update_xaxes(showgrid=False, linecolor=p["AXIS"], ticks="outside", tickcolor=p["AXIS"], title_text=xtitle,  # x axis: no grid, ticks outside
                     zeroline=False, title_font=dict(size=12, color=p["INK2"]))
    fig.update_yaxes(gridcolor=p["GRID"], gridwidth=1, zeroline=False, linecolor=p["AXIS"], title_text=ytitle,  # y axis: light grid, optional title and unit suffix
                     ticksuffix=ysuffix, title_font=dict(size=12, color=p["INK2"]))
    # Optional number format of the y axis.
    if yformat:
        fig.update_yaxes(tickformat=yformat)
    return fig  # same figure, styled


# French date formats on time axes (day/month, month, year depending on zoom).
DATE_STOPS_FR = [dict(dtickrange=[None, 86400000 * 27], value="%d/%m"),
                 dict(dtickrange=[86400000 * 27, 86400000 * 330], value="%m/%Y"),
                 dict(dtickrange=[86400000 * 330, None], value="%Y")]


# Localise every string inside a (nested) text array; numbers stay numbers.
def _loc_seq(x):
    """Localize strings inside (nested) text arrays; numbers stay numbers for texttemplate formats."""
    if isinstance(x, str):  # one string
        return localize_text(x)
    if isinstance(x, (list, tuple, np.ndarray)):  # a list: localise each element
        return [_loc_seq(v) for v in x]
    return x  # numbers and anything else: unchanged


# French version of a chart: comma decimals, French dates, translated text, names, axis titles.
def _localize_fig(fig: go.Figure) -> go.Figure:
    """French numbers and dates inside a figure (labels, hovers, annotations)."""
    if not is_fr():  # English: unchanged
        return fig
    # Plotly separators: decimal comma, space for thousands.
    fig.update_layout(separators=", ")
    date_axes = set()  # x axes that hold dates
    # Text, hover templates and names of every trace; remember which x axes are dates.
    for tr in fig.data:
        if getattr(tr, "text", None) is not None:
            tr.text = _loc_seq(tr.text)
        ht = getattr(tr, "hovertemplate", None)  # hover template of the trace
        if isinstance(ht, str):  # has a hover template
            tr.hovertemplate = localize_text(ht.replace("%d %b %Y", "%d/%m/%Y"))
        if getattr(tr, "name", None):  # legend name
            tr.name = localize_text(tr.name)
        x = getattr(tr, "x", None)  # x values: dates or not?
        if x is not None and len(x) and isinstance(x[0], (pd.Timestamp, np.datetime64)) or (  # first x value is a date
                x is not None and len(x) and hasattr(x[0], "year") and not isinstance(x[0], str)):
            date_axes.add(getattr(tr, "xaxis", "x") or "x")
    # Day/month/year date formats on those axes.
    for ax in date_axes:
        name = "xaxis" if ax == "x" else "xaxis" + ax[1:]
        if name in fig.layout:  # axis exists
            fig.layout[name].tickformatstops = DATE_STOPS_FR
            fig.layout[name].hoverformat = "%d/%m/%Y"  # day/month/year in tooltips
    # Annotations and axis titles / suffixes / tick labels.
    for a in fig.layout.annotations or []:
        if a.text:
            a.text = localize_text(a.text)
    for key in fig.layout:  # every x and y axis
        if key.startswith(("xaxis", "yaxis")):
            ax = fig.layout[key]
            if ax.title and ax.title.text:  # axis title
                ax.title.text = localize_text(ax.title.text)
            if ax.ticksuffix:  # unit suffix: bp → pb, % → space %
                ax.ticksuffix = localize_text(ax.ticksuffix) if "bp" in ax.ticksuffix else (
                    " %" if ax.ticksuffix == "%" else ax.ticksuffix)
            if ax.ticktext:  # custom tick labels
                ax.ticktext = [localize_text(str(x)) for x in ax.ticktext]
    if fig.layout.title and fig.layout.title.text:  # chart title
        fig.layout.title.text = localize_text(fig.layout.title.text)
    return fig  # French figure


# Draw a chart (French version when needed) at full width with the toolbar settings.
def chart(fig: go.Figure, key: str | None = None, container=None) -> None:
    (container or st).plotly_chart(_localize_fig(fig), width="stretch", theme=None, config=PLOT_CONFIG, key=key)


# Line chart of several columns, one colour each.
def line_fig(df: pd.DataFrame, colours: list[str] | None = None, height: int = 330, ytitle=None,
             ysuffix: str = "", width: float = 2.0, hover_fmt: str = ".2f") -> go.Figure:
    fig = go.Figure()
    colours = colours or pal()["SERIES"]  # default series colours
    for i, col in enumerate(df.columns):  # one line per column
        s = df[col].dropna()  # its values without gaps
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=str(col), mode="lines",  # one line, colours in turn
                                 line=dict(width=width, color=colours[i % len(colours)]),
                                 hovertemplate=f"%{{y:{hover_fmt}}}{ysuffix}<extra>{esc(col)}</extra>"))
    return style(fig, height=height, ytitle=ytitle, ysuffix=ysuffix, legend=len(df.columns) > 1)  # legend only when there are several lines


# Small multiples: one panel per series, each on its own scale (never a dual axis).
def small_multiples(series: dict[str, pd.Series], colours: dict[str, str] | None = None,
                    cols: int = 3, height_per_row: int = 190, ysuffix: dict | None = None,
                    log: bool = False) -> go.Figure:
    """One panel per series, each on its own real-value axis (no dual axes, no base 100)."""
    from plotly.subplots import make_subplots  # grid of panels
    # Series that have data, laid out in a grid of `cols` columns.
    names = [n for n, s in series.items() if s is not None and not s.dropna().empty]
    rows = max(1, math.ceil(len(names) / cols))  # number of rows of panels
    total = rows * height_per_row + 40  # figure height
    fig = make_subplots(rows=rows, cols=cols, subplot_titles=names, horizontal_spacing=0.06,  # one panel per series, spacing adapted to the number of rows
                        vertical_spacing=min(0.3, 75 / total) if rows > 1 else 0.1)
    # One line per panel.
    for i, n in enumerate(names):
        s = series[n].dropna()
        c = (colours or {}).get(n, pal()["SERIES"][0])  # colour of this series
        suf = (ysuffix or {}).get(n, "")  # unit suffix of this series
        fig.add_trace(go.Scatter(x=s.index, y=s.values, mode="lines", line=dict(width=1.8, color=c),  # line in its panel (row, column)
                                 name=n, hovertemplate=f"%{{x|%d %b %Y}}<br>%{{y:,.2f}}{suf}<extra>{esc(n)}</extra>"),
                      row=i // cols + 1, col=i % cols + 1)
    # Common style, panel titles, optional log scale.
    style(fig, height=total, legend=False, hover="closest", margin=dict(l=10, r=10, t=30, b=10))
    fig.update_annotations(font=dict(size=12, color=pal()["INK"]))  # panel titles
    if log:  # log scale asked
        fig.update_yaxes(type="log")
    return fig  # grid figure


# Heatmap cell colour: grey at 0, towards blue (up) or red (down), capped at ±2.5 typical moves.
def heat_colours(z: float, cap: float = 2.5) -> str:
    """Background colour for a normalised move (z in 'typical moves'): red <- neutral -> blue."""
    p = pal()  # colours of the current layout
    if not isnum(z):  # no value: plain background
        return p["SURFACE"]
    tt = max(-1.0, min(1.0, z / cap))  # move scaled to −1…1
    mid = np.array(p["HEAT_MID"])  # colour of "no move"
    end = np.array(p["HEAT_UP"] if tt > 0 else p["HEAT_DOWN"])  # blue end for up, red end for down
    rgb = mid + (end - mid) * abs(tt) * 0.85  # blend towards the end colour
    return "#" + "".join(f"{int(v):02x}" for v in rgb)  # as a hex colour


# Black or white text depending on the background brightness.
def text_on(bg: str) -> str:
    r, g, b = (int(bg[i:i + 2], 16) for i in (1, 3, 5))
    return "#ffffff" if (0.299 * r + 0.587 * g + 0.114 * b) < 150 else "#0b0b0b"  # perceived brightness below 150: white text


# Widen the x axis so the value labels outside the bars are not cut.
def pad_x(fig: go.Figure, values, row: int | None = None, col: int | None = None, pad: float = 0.3) -> None:
    """Room on both sides of horizontal bars so outside labels never collide with the axis labels."""
    v = np.asarray([x for x in values if isnum(x)], dtype=float)  # numeric values only
    if not len(v):  # nothing to pad
        return
    lo, hi = min(v.min(), 0.0), max(v.max(), 0.0)  # range including zero
    span = (hi - lo) or 1.0  # width of that range
    kw = {"row": row, "col": col} if row is not None else {}  # apply to one panel if row / col given
    fig.update_xaxes(range=[lo - pad * span if lo < 0 else lo, hi + pad * span if hi > 0 else hi], **kw)  # add pad × range on the side(s) with bars


# Bar colours: blue for positive values, red for negative ones.
def bar_colours(values) -> list[str]:
    """Blue for positive, red for negative bars (current interface)."""
    s = pal()["SERIES"]  # series colours
    return [s[0] if (isnum(v) and v >= 0) else s[7] for v in values]  # first colour (blue) for ≥ 0, eighth (red) for < 0
