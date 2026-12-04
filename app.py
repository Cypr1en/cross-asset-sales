"""Cross Asset Sales dashboard, by Cyprien Ollive.

Run it from this folder:   uv run streamlit run app.py   (opens on http://localhost:8501)

Layout
  app.py           navigation, language (FR/EN) and layout (Classic/Terminal) switches
  cas/i18n.py      French/English text and French number formatting
  cas/ui.py        design system: palettes, cards, insight boxes, chart style
  cas/data.py      data loaders (Yahoo Finance, FRED, BIS, ECB, Bank of England, RSS)
  cas/analytics.py pricing and risk maths (Black-Scholes, bonds, curves, Monte Carlo)
  cas/reference.py central banks, macro indicators, news rules (static, dated)
  cas/universe.py  instrument lists
  cas/views/       one module per page
The FRED key is read from the FRED_API_KEY environment variable or .streamlit/secrets.toml.
"""

# sys and Path let Python find the cas/ package next to this file, wherever the app is launched from.
import sys
# Path builds file paths that work on Mac, Windows and Linux.
from pathlib import Path

# Folder that contains app.py.
HERE = Path(__file__).resolve().parent
# Add it to the import path once, so 'from cas import ...' always works.
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

# Streamlit turns this script into a web app.
import streamlit as st  # noqa: E402

# data = downloads and caches; ui = look and layout; t() picks the English or French text.
from cas import data, ui  # noqa: E402
from cas.i18n import DEFAULT_LANG, t  # noqa: E402
# One module per page; each has a render() function that draws it.
from cas.views import (commodities, credit, equity, fixed_income, fx, greeks, intro, macro,  # noqa: E402
                       news, overview, rates, structured)

# Languages offered by the switch.
LANGS = {"fr": "Français", "en": "English"}
# Profile link shown in the sidebar.
LINKEDIN = "https://www.linkedin.com/in/cyprien-ollive"

# Browser-tab title and icon, full-width layout. Must be the first Streamlit call.
st.set_page_config(page_title="Cross Asset Sales · Cyprien Ollive", page_icon=":material/monitoring:", layout="wide")

# --- Language and layout: one value per session, mirrored by the two switches at the top -------
# First visit: take the language from the URL (?lang=en) if given, else French.
if "lang" not in st.session_state:
    q = st.query_params.get("lang", DEFAULT_LANG)
    # Keep the URL value only if it is a known language.
    st.session_state.lang = q if q in LANGS else DEFAULT_LANG
# Same for the layout (?layout=terminal), else Classic.
if "ui_mode" not in st.session_state:
    q = st.query_params.get("layout", ui.DEFAULT_MODE)
    # Keep the URL value only if it is a known layout.
    st.session_state.ui_mode = q if q in ui.MODES else ui.DEFAULT_MODE
# Make each switch show the current choice (needed after a page change).
for widget, state in (("lang_w", "lang"), ("mode_w", "ui_mode")):
    if st.session_state.get(widget) is None:
        st.session_state[widget] = st.session_state[state]


# Called when a switch is clicked: copy its value to the session (or undo a deselection).
def _sync(widget: str, state: str) -> None:
    value = st.session_state[widget]
    if value is None:  # clicking the active option deselects it: keep the current choice
        st.session_state[widget] = st.session_state[state]
    else:
        st.session_state[state] = value


# Find the FRED key (environment, local secrets file or Streamlit Cloud secrets).
data.load_fred_key()

# The pages, grouped by section; titles follow the chosen language. Each Page points to a render().
pages = {
    t("Start", "Accueil"): [
        st.Page(intro.render, title="Introduction", icon=":material/person:", url_path="intro", default=True),
    ],
    t("Markets", "Marchés"): [
        st.Page(overview.render, title=t("Overview", "Vue d'ensemble"), icon=":material/dashboard:",
                url_path="overview"),
        st.Page(news.render, title=t("News", "Actualités"), icon=":material/newspaper:", url_path="news"),
        st.Page(macro.render, title=t("Macro & central banks", "Macro et banques centrales"),
                icon=":material/account_balance:", url_path="macro"),
    ],
    t("Asset classes", "Classes d'actifs"): [
        st.Page(equity.render, title=t("Equity", "Actions"), icon=":material/show_chart:", url_path="equity"),
        st.Page(rates.render, title=t("Rates", "Taux"), icon=":material/percent:", url_path="rates"),
        st.Page(credit.render, title=t("Credit", "Crédit"), icon=":material/credit_score:", url_path="credit"),
        st.Page(fixed_income.render, title=t("Fixed income", "Obligations"), icon=":material/receipt_long:",
                url_path="fixed-income"),
        st.Page(commodities.render, title=t("Commodities", "Matières premières"), icon=":material/oil_barrel:",
                url_path="commodities"),
        st.Page(fx.render, title=t("FX", "Change"), icon=":material/currency_exchange:", url_path="fx"),
    ],
    t("Derivatives", "Dérivés"): [
        st.Page(structured.render, title=t("Structured products", "Produits structurés"), icon=":material/account_tree:",
                url_path="structured"),
        st.Page(greeks.render, title=t("Greeks & options", "Grecques et options"), icon=":material/function:",
                url_path="greeks"),
    ],
}
# Sidebar navigation menu built from the pages above.
nav = st.navigation(pages, position="sidebar")

# Language and layout switches, in the sidebar under the page list.
with st.sidebar:
    st.segmented_control(t("Language", "Langue"), list(LANGS), format_func=LANGS.get, key="lang_w",
                         on_change=_sync, args=("lang_w", "lang"))
    # Layout switch: Classic (light) or Terminal (dark), labels in the current language.
    st.segmented_control(t("Layout", "Mise en page"), list(ui.MODES), format_func=lambda m: ui.L(ui.MODES[m]),
                         key="mode_w", on_change=_sync, args=("mode_w", "ui_mode"))
# Apply the CSS of the chosen layout (Classic or Terminal).
ui.inject_css()

# If the app was started from another folder, its theme file was not read: warn the user.
if st.get_option("theme.base") != "light":  # launched from another folder: this app's config.toml was not read
    st.warning(t("This app has its own theme: launch it from its own folder with `uv run streamlit run app.py`.",
                 "Cette application a son propre thème : lancez-la depuis son dossier avec "
                 "`uv run streamlit run app.py`."), icon=":material/info:")

# Sidebar footer: refresh button, author, data sources, FRED key status.
with st.sidebar:
    # The button empties every cache and reloads the page, so all data are downloaded again.
    if st.button(t("Refresh market data", "Actualiser les données"), icon=":material/refresh:", width="stretch"):
        data.clear_caches()
        # Run the script again from the top with empty caches.
        st.rerun()
    # Text for the FRED key status (never the key itself).
    key_txt = (t("found", "trouvée") if data.fred_key() else
               t("<b>missing</b> (rates, credit and macro pages need it)",
                 "<b>absente</b> (nécessaire aux pages taux, crédit et macro)"))
    # Footer text: author and LinkedIn, the free data sources and how often they refresh.
    ui.show(
        f'<div class="cas-side"><b>Cross Asset Sales</b> · Cyprien Ollive · '
        f'<a href="{LINKEDIN}" target="_blank" rel="noopener">LinkedIn</a><br>'
        + t("Free data: Yahoo Finance (≈15 min delayed), FRED, BIS, ECB, Bank of England, official RSS feeds. "
            "Prices refresh every 15 min, macro series every few hours.",
            "Données gratuites : Yahoo Finance (≈15 min de différé), FRED, BRI, BCE, Banque d'Angleterre, flux RSS "
            "officiels. Cours actualisés toutes les 15 min, séries macro toutes les quelques heures.")
        + f"<br>{t('FRED key', 'Clé FRED')}{' :' if st.session_state.lang == 'fr' else ':'} {key_txt}</div>")

# Draw the page chosen in the navigation menu.
nav.run()
