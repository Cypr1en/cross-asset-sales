"""Language layer: French / English.

Every visible string is written as t("English", "Français"). Static catalogues hold
("English", "Français") tuples, resolved with L(). In French, numbers are written the
French way when a component is rendered (4,25 % ; 6 612,30 ; 25 pb), dates use French
month names, and horizon labels become 1J / 1S / 1M / 3M / YTD / 1A.
"""

# re: regular expressions used to rewrite numbers in French format.
import re

# pandas: to test for missing dates; Streamlit: to read the chosen language from the session.
import pandas as pd
import streamlit as st

# French unless the user switches.
DEFAULT_LANG = "fr"
# Short labels of the two languages.
LANGS = {"fr": "FR", "en": "EN"}


# Current language, stored in the user's session.
def lang() -> str:
    return st.session_state.get("lang", DEFAULT_LANG)


# True when the page is shown in French.
def is_fr() -> bool:
    return lang() == "fr"


# Pick the text in the current language: t('Rates', 'Taux').
def t(en: str, fr: str | None = None) -> str:
    """The string in the current language (English when no French is given)."""
    return fr if (fr is not None and is_fr()) else en


# Same for a pair stored as a tuple (en, fr) or a dict {'en': ..., 'fr': ...}; other values pass through.
def L(x):
    """Resolve a ("English", "Français") tuple or {"en":…, "fr":…} dict; pass strings through."""
    if isinstance(x, tuple) and len(x) == 2:
        return x[1] if is_fr() else x[0]
    if isinstance(x, dict) and "en" in x:
        return x.get(lang(), x["en"])
    return x


# --- Horizons, tenors, dates --------------------------------------------------------------
# French abbreviations of the horizons (1D = 1 jour → 1J, 1W → 1S, 1Y → 1A).
HORIZON_FR = {"1D": "1J", "1W": "1S", "1M": "1M", "3M": "3M", "6M": "6M", "YTD": "YTD", "1Y": "1A",
              "2Y": "2A", "5Y": "5A"}


# Horizon label in the current language.
def h(label: str) -> str:
    """Horizon label: 1D/1W/1Y in English, 1J/1S/1A in French."""
    return HORIZON_FR.get(label, label) if is_fr() else label


# Maturity label: 10Y becomes 10A in French.
def tenor(label: str) -> str:
    """Maturity label: 10Y in English, 10A in French (months stay M)."""
    if is_fr() and label.endswith("Y") and label[:-1].replace(".", "").isdigit():
        return label[:-1] + "A"
    return label


# Short French month names, as used in French dates (8 janv. 2027).
MONTHS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


# Date in the current language: '8 Jan 2027' or '8 janv. 2027'.
def fdate(d, with_year: bool = True) -> str:
    """24 Nov 2026 / 24 nov. 2026."""
    # No date or a missing date: show n/a.
    if d is None:
        return "n/a"
    try:
        if pd.isna(d):
            return "n/a"
    except (TypeError, ValueError):
        pass
    # French: day, French month, year.
    if is_fr():
        return f"{d.day} {MONTHS_FR[d.month - 1]}" + (f" {d.year}" if with_year else "")
    # English: day, month, year.
    return f"{d:%d %b}" + (f" {d.year}" if with_year else "")


# Month and year only: 'Jan 2027' or 'janv. 2027'.
def fmonth(d) -> str:
    """Nov 2026 / nov. 2026."""
    if d is None:
        return "n/a"
    return f"{MONTHS_FR[d.month - 1]} {d.year}" if is_fr() else f"{d:%b %Y}"


# --- French number typography ------------------------------------------------------------
# French typography: thin non-breaking space for thousands and before %.
NNBSP = " "  # narrow no-break space (thousands, before %)
# Patterns: thousands comma (1,234), decimal point (1.25), percent sign, 'bp', 'n/a', and HTML tags.
_THOU = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_DEC = re.compile(r"(?<=\d)\.(?=\d)")
_PCT = re.compile(r"(?<=\d) ?%")
_BP = re.compile(r"\bbp\b")
_NA = re.compile(r"\bn/a\b")
_TAG = re.compile(r"(<[^>]*>)")


# Rewrite the numbers of a plain text in French format (English text is left unchanged).
def localize_text(s: str) -> str:
    """6,612.30 → 6 612,30 ; 4.25% → 4,25 % ; bp → pb (French only)."""
    if not is_fr() or not s:
        return s
    # 1,234 → 1 234 ; 1.25 → 1,25 ; 5% → 5 % ; n/a → n.d. ; bp → pb.
    s = _THOU.sub(NNBSP, s)
    s = _DEC.sub(",", s)
    s = _PCT.sub(NNBSP + "%", s)
    s = _NA.sub("n.d.", s)
    return _BP.sub("pb", s)


# Same for HTML: only the text between tags is rewritten, never the tags or their attributes.
def localize_html(markup: str) -> str:
    """Apply localize_text to the text between tags only (never to attributes or URLs)."""
    if not is_fr():
        return markup
    # Split into tags and text pieces, rewrite the text pieces, glue everything back.
    parts = _TAG.split(markup)
    return "".join(p if p.startswith("<") else localize_text(p) for p in parts)
