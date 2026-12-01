"""Language layer: French / English.

Every visible string is written as t("English", "Français"). Static catalogues hold
("English", "Français") tuples, resolved with L(). In French, numbers are written the
French way when a component is rendered (4,25 % ; 6 612,30 ; 25 pb), dates use French
month names, and horizon labels become 1J / 1S / 1M / 3M / YTD / 1A.
"""

import re

import pandas as pd
import streamlit as st

DEFAULT_LANG = "fr"
LANGS = {"fr": "FR", "en": "EN"}


def lang() -> str:
    return st.session_state.get("lang", DEFAULT_LANG)


def is_fr() -> bool:
    return lang() == "fr"


def t(en: str, fr: str | None = None) -> str:
    """The string in the current language (English when no French is given)."""
    return fr if (fr is not None and is_fr()) else en


def L(x):
    """Resolve a ("English", "Français") tuple or {"en":…, "fr":…} dict; pass strings through."""
    if isinstance(x, tuple) and len(x) == 2:
        return x[1] if is_fr() else x[0]
    if isinstance(x, dict) and "en" in x:
        return x.get(lang(), x["en"])
    return x


# --- Horizons, tenors, dates --------------------------------------------------------------
HORIZON_FR = {"1D": "1J", "1W": "1S", "1M": "1M", "3M": "3M", "6M": "6M", "YTD": "YTD", "1Y": "1A",
              "2Y": "2A", "5Y": "5A"}


def h(label: str) -> str:
    """Horizon label: 1D/1W/1Y in English, 1J/1S/1A in French."""
    return HORIZON_FR.get(label, label) if is_fr() else label


def tenor(label: str) -> str:
    """Maturity label: 10Y in English, 10A in French (months stay M)."""
    if is_fr() and label.endswith("Y") and label[:-1].replace(".", "").isdigit():
        return label[:-1] + "A"
    return label


MONTHS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def fdate(d, with_year: bool = True) -> str:
    """24 Nov 2026 / 24 nov. 2026."""
    if d is None:
        return "n/a"
    try:
        if pd.isna(d):
            return "n/a"
    except (TypeError, ValueError):
        pass
    if is_fr():
        return f"{d.day} {MONTHS_FR[d.month - 1]}" + (f" {d.year}" if with_year else "")
    return f"{d:%d %b}" + (f" {d.year}" if with_year else "")


def fmonth(d) -> str:
    """Nov 2026 / nov. 2026."""
    if d is None:
        return "n/a"
    return f"{MONTHS_FR[d.month - 1]} {d.year}" if is_fr() else f"{d:%b %Y}"


# --- French number typography ------------------------------------------------------------
NNBSP = " "  # narrow no-break space (thousands, before %)
_THOU = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_DEC = re.compile(r"(?<=\d)\.(?=\d)")
_PCT = re.compile(r"(?<=\d) ?%")
_BP = re.compile(r"\bbp\b")
_NA = re.compile(r"\bn/a\b")
_TAG = re.compile(r"(<[^>]*>)")


def localize_text(s: str) -> str:
    """6,612.30 → 6 612,30 ; 4.25% → 4,25 % ; bp → pb (French only)."""
    if not is_fr() or not s:
        return s
    s = _THOU.sub(NNBSP, s)
    s = _DEC.sub(",", s)
    s = _PCT.sub(NNBSP + "%", s)
    s = _NA.sub("n.d.", s)
    return _BP.sub("pb", s)


def localize_html(markup: str) -> str:
    """Apply localize_text to the text between tags only (never to attributes or URLs)."""
    if not is_fr():
        return markup
    parts = _TAG.split(markup)
    return "".join(p if p.startswith("<") else localize_text(p) for p in parts)
