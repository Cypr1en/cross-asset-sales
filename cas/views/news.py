"""News: headlines from official and media feeds, read by transparent keyword rules.

No AI model is involved: each headline is matched against a fixed list of themes
(cas/reference.py). A theme brings its asset classes, why it matters, the two usual market
reactions and the market to watch. The rules are crude by design but always explainable.
"""

# NumPy / pandas, Plotly, Streamlit.
import numpy as np
import pandas as pd  # tables, timestamps
import plotly.graph_objects as go  # charts
import streamlit as st  # page layout and widgets

# Loaders, news rules, design system, language helpers.
from cas import data, reference, ui
from cas.i18n import L, fdate, h, t  # English / French helpers, dates, horizon labels

# Market shown next to each headline (FRED yields need a label and a unit).
CHART_LABELS = {"DGS2": (("US 2Y yield", "Taux 2 ans US"), "rate"), "DGS10": (("US 10Y yield", "Taux 10 ans US"), "rate"),
                "DGS30": (("US 30Y yield", "Taux 30 ans US"), "rate"), "^GSPC": (("S&P 500", "S&P 500"), "price"),
                "BZ=F": (("Brent", "Brent"), "price"), "GC=F": (("Gold", "Or"), "price"),
                "USDCNH=X": (("USD/CNH", "USD/CNH"), "price"), "^IXIC": (("Nasdaq", "Nasdaq"), "price"),
                "HYG": (("HYG (US high yield)", "HYG (high yield US)"), "price"),
                "DX-Y.NYB": (("Dollar index", "Indice dollar"), "price"), "HG=F": (("Copper", "Cuivre"), "price"),
                "BTC-USD": (("Bitcoin", "Bitcoin"), "price")}
# Asset classes available in the filter.
ASSET_OPTS = ["equity", "rates", "credit", "fi", "fx", "commo", "vol"]


# Age of a headline in words: '25 min ago', '3 h ago', or the date.
def _ago(ts) -> str:
    if ts is None or pd.isna(ts):
        return t("date n/a", "date inconnue")
    hours = (pd.Timestamp.now(tz="UTC") - ts).total_seconds() / 3600  # age in hours
    if hours < 1:  # less than an hour: minutes
        return t(f"{max(1, int(hours * 60))} min ago", f"il y a {max(1, int(hours * 60))} min")
    if hours < 48:  # less than two days: hours
        return t(f"{int(hours)} h ago", f"il y a {int(hours)} h")
    return fdate(ts)  # older: the date


# Shorten a summary to about n characters, ending at a full stop when possible.
def _short(text: str, n: int = 320) -> str:
    if len(text) <= n:
        return text
    cut = text[:n]  # first n characters
    stop = cut.rfind(". ")  # last full stop inside them
    return cut[:stop + 1] if stop > 120 else cut.rsplit(" ", 1)[0] + "…"  # end at that full stop if it is far enough, else at a word, with …


# Mini market panel next to a headline: sparkline, last level and 1-week move of the theme's market.
def _market_cells(theme: dict, market: dict) -> str:
    code = theme["chart"]
    s = market.get(code)  # series of the theme's market
    if s is None or s.dropna().empty:
        return ""  # no data: no panel
    label, kind = CHART_LABELS.get(code, ((code, code), "price"))  # name and unit (prices by default)
    m = data.moves(s, kind)  # last value and moves
    if not m:
        return ""  # no moves: no panel
    lvl = ui.fmt_rate(m["last"]) if kind == "rate" else ui.fmt_level(m["last"])  # yield in % or price level
    colour = ui.ASSET[theme["assets"][0]][1]  # colour of the theme's first asset class
    return (f'<div style="text-align:right;min-width:170px">{ui.sparkline(s.iloc[-22:], colour, 160, 46)}'  # sparkline, name, level and 1-month move
            f'<div class="src">{ui.esc(L(label))} · {lvl}</div>'
            f'<div class="src">{h("1D")} {data.fmt_move(m.get("1D"), kind)} · {h("1M")} '
            f'{data.fmt_move(m.get("1M"), kind)}</div></div>')


# One headline card: source, age, title, tone, asset-class chips, why it matters, usual reactions.
def _card(row, market: dict) -> str:
    c = row["cls"]
    themes = c["themes"]  # themes found in the headline
    chips = "".join(ui.asset_chip(a) for a in c["assets"]) or ui.chip(t("Unclassified", "Non classé"), ui.MUTED)  # asset-class labels, or 'unclassified'
    # Tone label from the keyword rules.
    tone = {"positive": (t("Tone: positive", "Ton : positif"), "d-up"),
            "negative": (t("Tone: negative", "Ton : négatif"), "d-dn"),
            "neutral": (t("Tone: neutral", "Ton : neutre"), "d-fl")}[c["tone"]]
    body = ""  # explanation block (empty if no theme)
    # Main theme: why it matters and the usual reaction if it goes one way or the other.
    if themes:
        th = themes[0]
        other = ""  # other themes, if any
        if len(themes) > 1:  # list up to two more themes
            other = t(" Also: ", " Également : ") + ", ".join(ui.esc(L(x["name"])) for x in themes[1:3]) + "."
        body = (f'<div class="why"><b>{t("Why it matters", "Pourquoi c&#39;est important")} '  # why it matters + reaction if up / if down
                f'({ui.esc(L(th["name"]))}).</b> {ui.esc(L(th["why"]))}{other}</div>'
                f'<div class="why"><b>{t("Possible consequences.", "Conséquences possibles.")}</b> '
                f'{ui.esc(L(th["if_up"]))}<br>{ui.esc(L(th["if_down"]))}</div>')
    # Market panel and link to the article.
    side = _market_cells(themes[0], market) if themes else ""
    link = ui.esc(row["link"]) if row["link"] else "#"  # article link ("#" if none)
    return (f'<div class="cas-news"><div style="display:flex;gap:1rem;justify-content:space-between">'  # card HTML
            f'<div style="flex:1"><div class="src">{ui.esc(row["source"])} · {_ago(row["published"])} · '
            f'<span class="{tone[1]}">{tone[0]}</span></div>'
            f'<a class="ttl" href="{link}" target="_blank" rel="noopener">{ui.esc(row["title"])}</a>'
            f'<div class="sum">{ui.esc(_short(row["summary"]))}</div><div>{chips}</div>{body}</div>'
            f'{side}</div></div>')


# Draw the News page.
def render():
    ui.page_header(t("News that moves markets", "Les actualités qui font bouger les marchés"),
                   t("Headlines from central banks (Fed, ECB, BoE) and market media, sorted by relevance. Each one is "
                     "tagged by <b>transparent keyword rules</b>: theme → asset classes affected → why it matters → the "
                     "usual market reactions → the market to watch.",
                     "Titres des banques centrales (Fed, BCE, BoE) et des médias financiers, classés par pertinence. "
                     "Chacun est analysé par des <b>règles de mots-clés transparentes</b> : thème → classes d'actifs "
                     "concernées → pourquoi c'est important → réactions habituelles du marché → marché à surveiller."),
                   "news")
    # Collect every headline (cached).
    with st.spinner(t("Collecting headlines…", "Collecte des actualités…")):
        df = data.headlines()
    # No feed reachable: say so and stop.
    if df.empty:
        ui.insight("warn", t("No headline could be downloaded (feeds unreachable). Try <b>Refresh market data</b> in "
                             "the sidebar in a minute.",
                             "Aucun titre n'a pu être téléchargé (flux inaccessibles). Réessayez avec <b>Actualiser les "
                             "données</b> dans la barre latérale d'ici une minute."))
        return  # stop here
    # Classify every headline (themes, asset classes, tone, relevance score).
    df["cls"] = [reference.classify(ti, s, src) for ti, s, src in zip(df["title"], df["summary"], df["source"])]
    df["score"] = [c["score"] for c in df["cls"]]  # relevance score of each headline

    # Download the market series shown next to the headlines (Yahoo and FRED).
    yahoo_codes = tuple(sorted({th["chart"] for th in reference.NEWS_THEMES if not th["chart"].startswith("DGS")}))
    px = data.prices(yahoo_codes, "6mo")  # markets of the themes, 6 months
    fr = data.fred(("DGS2", "DGS10", "DGS30"), start="2025-06-01")  # US 2Y, 10Y, 30Y yields
    market = {**{k: data.col(px, k) for k in yahoo_codes}, **fr}  # code → series, Yahoo and FRED together

    # Theme counts over the last 3 days (a headline can have several themes).
    recent = df[df["published"] >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=3)]
    counts = {}  # theme name → number of headlines
    for c in recent["cls"]:  # each recent headline
        for th in c["themes"]:  # each of its themes
            counts[L(th["name"])] = counts.get(L(th["name"]), 0) + 1  # add one
    # Bar chart of the theme counts.
    if counts:
        ui.section(t("What the headlines are about", "De quoi parlent les titres"),
                   t("Number of headlines per theme over the last 3 days (a headline can carry several themes).",
                     "Nombre de titres par thème sur les 3 derniers jours (un titre peut avoir plusieurs thèmes)."))
        cs = pd.Series(counts).sort_values()  # counts, smallest first
        fig = go.Figure(go.Bar(x=cs.values, y=cs.index, orientation="h",  # horizontal bars with the count as label
                               marker=dict(color=ui.SERIES[0], cornerradius=4), text=[f"{int(v)}" for v in cs.values],
                               textposition="outside", cliponaxis=False,
                               hovertemplate="%{y}: %{x}<extra></extra>"))
        ui.style(fig, height=60 + 26 * len(cs), legend=False, hover="closest")  # height grows with the number of themes
        fig.update_layout(margin=dict(l=10, r=30, t=10, b=10))  # margins
        fig.update_xaxes(showgrid=True, gridcolor=ui.GRID)  # vertical grid lines
        ui.pad_x(fig, cs.values, pad=0.08)  # labels never cut
        ui.chart(fig, key="news_themes")  # draw it
        ui.note(t("The longest bar is what the market is talking about; compare with the Overview page to see whether "  # how to read it
                  "prices are reacting.",
                  "La barre la plus longue indique le sujet du moment ; comparez avec la page Vue d'ensemble pour voir "
                  "si les prix réagissent."))

    # Filters: asset class, theme, free-text search, sort order.
    ui.section(t("Headlines", "Titres"))
    f1, f2, f3, f4 = st.columns([1.4, 1.2, 1.2, 0.8])  # four filters side by side
    chosen = f1.multiselect(t("Asset class", "Classe d'actifs"), ASSET_OPTS, format_func=lambda k: ui.ASSET[k][0],  # asset classes to keep
                            key="news_assets", placeholder=t("All asset classes", "Toutes les classes d'actifs"))
    theme_keys = ["all"] + [th["key"] for th in reference.NEWS_THEMES]  # 'all' then every theme
    by_key = {th["key"]: th for th in reference.NEWS_THEMES}  # theme key → theme
    theme = f2.selectbox(t("Theme", "Thème"), theme_keys, key="news_theme",  # theme to keep
                         format_func=lambda k: t("All themes", "Tous les thèmes") if k == "all" else L(by_key[k]["name"]))
    query = f3.text_input(t("Search", "Rechercher"), placeholder=t("e.g. Fed, oil, Nvidia", "ex. Fed, oil, Nvidia"),  # free-text search
                          key="news_q")
    order = f4.selectbox(t("Sort", "Tri"), ["rel", "new"], key="news_sort",  # relevance or newest first
                         format_func=lambda k: t("Relevance", "Pertinence") if k == "rel" else t("Newest", "Plus récents"))
    # Apply the filters one by one.
    sel = df.copy()
    if chosen:  # keep headlines touching a chosen asset class
        sel = sel[[any(a in c["assets"] for a in chosen) for c in sel["cls"]]]
    if theme != "all":  # keep headlines with that theme
        sel = sel[[any(th["key"] == theme for th in c["themes"]) for c in sel["cls"]]]
    if query:  # keep headlines containing the text
        q = query.lower()  # case-insensitive search
        sel = sel[sel["title"].str.lower().str.contains(q, regex=False)  # in the title or the summary
                  | sel["summary"].str.lower().str.contains(q, regex=False)]
    # Relevance sort: score minus a penalty that grows with the headline's age.
    if order == "rel":
        age_h = (pd.Timestamp.now(tz="UTC") - sel["published"]).dt.total_seconds().fillna(1e6) / 3600
        sel = sel.assign(rank=sel["score"] - np.log1p(age_h.clip(lower=0)) * 1.5).sort_values("rank", ascending=False)  # rank = score − 1.5 × log(1 + age in hours)
    ui.note(t(f"{len(sel)} headlines (of {len(df)} collected), shown in their original language. Tone counts positive "  # how many headlines and what tone means
              "vs negative words in the text; it is not a buy/sell signal.",
              f"{len(sel)} titres (sur {len(df)} collectés), affichés dans leur langue d'origine. Le ton compte les mots "
              "positifs et négatifs du texte ; ce n'est pas un signal d'achat ou de vente."))
    # Show the first 30 cards, then the method caveat and the sources.
    for _, row in sel.head(30).iterrows():
        ui.show(_card(row, market))
    ui.insight("warn", t("Classification uses keyword rules, not a language model: a headline can be tagged with a "  # limit of keyword rules
                         "theme it only mentions in passing, and irony or negation are not understood. Always open "
                         "the article before quoting it to a client.",
                         "Le classement repose sur des mots-clés, pas sur un modèle de langage : un titre peut recevoir "
                         "un thème qu'il ne fait qu'évoquer, et l'ironie ou la négation ne sont pas comprises. Ouvrez "
                         "toujours l'article avant de le citer à un client."))
    ui.source(t("RSS feeds of the Federal Reserve, ECB, Bank of England, MarketWatch and CNBC; Yahoo Finance news; "  # sources
                "market lines from Yahoo Finance and FRED.",
                "Flux RSS de la Réserve fédérale, de la BCE, de la Banque d'Angleterre, de MarketWatch et de CNBC ; "
                "actualités Yahoo Finance ; courbes de marché Yahoo Finance et FRED."))
