"""Credit: spreads by rating and region, compression, implied default risk, carry cushions,
credit ETFs and the link with equity volatility."""

# NumPy / pandas, Plotly and Streamlit.
import numpy as np
import pandas as pd  # tables indexed by date
import plotly.graph_objects as go  # charts
import streamlit as st  # page layout and widgets

# Loaders, design system, language helpers, instrument lists.
from cas import data, ui
from cas.i18n import fdate, h, t  # dates, horizon labels, English / French text
from cas.universe import CREDIT_ETFS, CREDIT_INDICES, CREDIT_OAS, CREDIT_YIELDS, name  # the spread, yield and ETF lists


# KPI tiles: headline spreads (bp) and effective yields (%), with their percentile since 2018.
def _cards(fr: dict):
    cards = []
    for label, i, *_ in CREDIT_INDICES + [(lab, i) for lab, i in CREDIT_YIELDS]:
        s = fr.get(i, pd.Series(dtype=float))  # FRED series (empty if missing)
        m = data.moves(s, "rate")  # last value and moves in bp
        if not m:
            continue  # no data: no tile
        # ICE BofA effective-yield series end in 'EY'; the others are spreads.
        is_spread = not i.endswith("EY")  # ICE BofA effective yields end in EY
        value = f"{m['last'] * 100:.0f} bp" if is_spread else ui.fmt_rate(m["last"])  # spreads in bp, yields in %
        # Where today's level sits in its history (percentile).
        pct = data.percentile(s, m["last"])
        title = name(label) + (t(" spread", " (spread)") if is_spread else "")  # tile title in the current language
        sub = (f"{h('1M')} {data.fmt_move(m['1M'], 'rate')} · "  # 1M and YTD moves, percentile
               + t(f"{ui.ordinal(pct)} pct since {s.index[0].year}", f"{ui.ordinal(pct)} centile depuis {s.index[0].year}"))
        cards.append(ui.kpi(title, value, m["1D"], "bp", sub=sub, asset="credit", spark=s))  # tile with the 1D move in bp and a 3-month sparkline
    if cards:
        ui.kpi_grid(cards, min_width=200)  # show the tiles
    ui.note(t("Option-adjusted spread (OAS) = extra yield over Treasuries for credit risk (ICE BofA indices); percentile = "  # definition of OAS and percentile
              "share of days since the start of the sample with a lower spread (low = tight).",
              "Spread ajusté des options (OAS) = surplus de rendement par rapport aux Treasuries pour le risque de crédit "
              "(indices ICE BofA) ; centile = part des jours depuis le début de l'échantillon avec un spread plus bas "
              "(bas = spreads serrés)."))


# Three years of each headline spread, one panel each.
def _history(fr: dict):
    series = {name(lab): fr[i].loc[fr[i].index >= fr[i].index[-1] - pd.DateOffset(years=3)] * 100
              for lab, i, *_ in CREDIT_INDICES if not fr.get(i, pd.Series(dtype=float)).empty}
    if series:  # at least one series downloaded
        fig = ui.small_multiples(series, colours={k: ui.ASSET["credit"][1] for k in series}, cols=4,  # one panel per spread, own scale, credit colour
                                 height_per_row=200, ysuffix={k: " bp" for k in series})
        ui.chart(fig, key="cr_hist")  # draw it
        ui.note(t("Three years of each spread in basis points, each on its own scale.",  # how to read it
                  "Trois ans de chaque spread en points de base, chacun sur sa propre échelle."))


# Rating ladder: spread by rating today vs one year ago, and decompression gaps.
def _ladder(fr: dict):
    c1, c2 = st.columns([1.3, 1])
    rows = []  # one tuple per rating bucket
    # Spread now, one year ago, and its percentile, for each rating bucket.
    for lab, i, bucket, _ in CREDIT_OAS:
        s = fr.get(i, pd.Series(dtype=float)).dropna()
        if s.empty:
            continue  # no data for this bucket
        # Rating, bucket, spread now and 1 year ago (bp), percentile.
        rows.append((name(lab), bucket, s.iloc[-1] * 100, data.value_at(s, s.index[-1] - pd.DateOffset(years=1)) * 100,
                     data.percentile(s, s.iloc[-1])))
    if not rows:
        return  # nothing to show
    df = pd.DataFrame(rows, columns=["rating", "bucket", "now", "y1", "pct"])  # table of the ladder
    with c1:
        # Darker shade for high-yield buckets.
        dark = "#9c2f5e" if ui.mode() == "classic" else "#ff4fa0"
        fig = go.Figure()  # empty chart
        # Bars = today, dots = one year ago, log scale (spreads range from 50 to 1,000+ bp).
        fig.add_trace(go.Bar(x=df["rating"], y=df["now"], name=t("Today", "Aujourd'hui"),
                             marker=dict(color=[ui.ASSET["credit"][1] if b == "IG" else dark for b in df["bucket"]],
                                         cornerradius=4),
                             text=[f"{v:.0f}" for v in df["now"]], textposition="outside", cliponaxis=False,
                             hovertemplate="%{x}: %{y:.0f} bp<extra></extra>"))
        fig.add_trace(go.Scatter(x=df["rating"], y=df["y1"], name=t("1 year ago", "Il y a 1 an"), mode="markers",  # marker = spread one year ago
                                 marker=dict(symbol="line-ew", size=26, line=dict(width=3, color=ui.INK2)),
                                 hovertemplate="%{x}: %{y:.0f} bp<extra></extra>"))
        ui.style(fig, height=340, ytitle=t("spread (bp, log scale)", "spread (pb, échelle log)"), hover="closest")  # common style, log y axis title
        fig.update_yaxes(type="log", tickvals=[25, 50, 100, 200, 500, 1000, 2000])  # log scale with readable ticks
        ui.chart(fig, key="cr_ladder")  # draw it
        ui.note(t("US corporate spread by rating today (bars; light = investment grade, dark = high yield) and one year "  # how to read it
                  "ago (dash); log scale because CCC pays about 20× AAA.",
                  "Spread des entreprises américaines par notation aujourd'hui (barres ; clair = investment grade, foncé "
                  "= high yield) et il y a un an (tiret) ; échelle logarithmique car le CCC paie environ 20 fois le AAA."))
    with c2:
        # Spread series in bp.
        def sp(i):
            return fr.get(i, pd.Series(dtype=float)).dropna() * 100
        # Decompression gaps: HY − IG, BBB − A, CCC − BB, with their 1-year change and percentile.
        pairs = [("HY − IG", sp("BAMLH0A0HYM2") - sp("BAMLC0A0CM")), ("BBB − A", sp("BAMLC0A4CBBB") - sp("BAMLC0A3CA")),
                 ("CCC − BB", sp("BAMLH0A3HYC") - sp("BAMLH0A1HYBB"))]
        trs = []  # table rows
        for lab, s in pairs:  # each gap
            s = s.dropna()  # valid days only
            if s.empty:
                continue  # no data
            trs.append([f"<b>{lab}</b>", f"{s.iloc[-1]:.0f} bp",  # gap now, 1-year change, percentile
                        ui.delta_html(s.iloc[-1] - data.value_at(s, s.index[-1] - pd.DateOffset(months=3)), "bp"),
                        ui.ordinal(data.percentile(s, s.iloc[-1]))])
        if trs:
            ui.show(ui.html_table([t("Decompression gap", "Écart de décompression"), t("Now", "Actuel"),  # table of the gaps
                                   t("3M chg", "Var. 3M"), t("Percentile", "Centile")], trs))
            ui.note(t("Gap between a riskier and a safer bucket: falling = compression (investors reach for yield), rising "  # compression vs decompression
                      "= decompression (they discriminate: stress building).",
                      "Écart entre une catégorie risquée et une plus sûre : en baisse = compression (les investisseurs "
                      "cherchent du rendement), en hausse = décompression (ils deviennent sélectifs : la tension monte)."))
        # How many buckets sit in the tightest fifth of their history.
        tight = int((df["pct"] < 20).sum())
        ui.insight("read", t(f"{tight} of {len(df)} rating buckets trade in the tightest 20 % of their history. Tight spreads "  # reading of how many buckets are at their tightest
                             "leave little cushion: the asymmetry is to the wider side."
                             if tight else "Spreads are not at historically tight levels: some cushion against widening.",
                             f"{tight} catégories de notation sur {len(df)} se traitent dans les 20 % les plus serrés de "
                             "leur historique. Des spreads serrés laissent peu de marge : le risque est asymétrique, vers "
                             "l'écartement." if tight else "Les spreads ne sont pas à des niveaux historiquement serrés : il "
                             "reste une marge face à un écartement."),
                   title=t("Valuation", "Valorisation"))


# Default risk implied by spreads (credit triangle), with adjustable recovery rates.
def _default_risk(fr: dict):
    c1, c2, c3 = st.columns(3)
    rec_ig = c1.slider(t("Recovery rate, investment grade", "Taux de recouvrement, investment grade"), 0.0, 0.8, 0.40,  # recovery assumption for IG (40 % by default)
                       0.05, key="cr_rec_ig")
    rec_hy = c2.slider(t("Recovery rate, high yield", "Taux de recouvrement, high yield"), 0.0, 0.8, 0.35, 0.05,  # recovery assumption for HY (35 % by default)
                       key="cr_rec_hy")
    # Typical spread durations, used for the breakeven widening.
    dur_ig, dur_hy = 6.5, 3.2
    c3.caption(t(f"Spread duration assumed: IG {dur_ig} years, HY {dur_hy} years (typical index levels).",  # durations used
                 f"Duration de spread retenue : IG {dur_ig} ans, HY {dur_hy} ans (niveaux typiques des indices)."
                 .replace(".5 ans", ",5 ans").replace(".2 ans", ",2 ans")))
    rows = []  # one row per rating bucket
    # For each rating bucket...
    for lab, i, bucket, _ in CREDIT_OAS:
        s = fr.get(i, pd.Series(dtype=float)).dropna()
        if s.empty:
            continue  # no data for this bucket
        # ...spread in decimals, recovery rate of its category...
        spread = s.iloc[-1] / 100
        rec = rec_ig if bucket == "IG" else rec_hy  # recovery of the bucket's category
        # ...hazard rate λ = spread / (1 − recovery), default probabilities over 1 and 5 years...
        lam = spread / (1 - rec)
        pd1, pd5 = 1 - np.exp(-lam), 1 - np.exp(-5 * lam)  # P(default) = 1 − e^(−λt) for 1 and 5 years
        # ...and breakeven widening = spread / duration (the widening that wipes out one year of carry).
        dur = dur_ig if bucket == "IG" else dur_hy
        rows.append([f"<b>{name(lab)}</b>", f"{spread * 1e4:.0f} bp", f"{lam * 100:.2f}%", f"{pd1 * 100:.2f}%",  # spread, λ, PD 1Y, PD 5Y, breakeven widening
                     f"{pd5 * 100:.1f}%", f"{spread * 1e4 / dur:.0f} bp"])
    if rows:
        ui.show(ui.html_table([t("Rating", "Notation"), t("Spread", "Spread"), t("Hazard rate", "Intensité de défaut"),  # default-risk table
                               t("Implied 1Y default prob.", "Proba. de défaut 1 an implicite"),
                               t("Implied 5Y cumul.", "Cumul 5 ans implicite"),
                               t("Breakeven widening (1Y)", "Écartement d'équilibre (1 an)")], rows))
        ui.note(t("Market-implied default risk from the credit triangle: spread ≈ default intensity × (1 − recovery). "  # the credit triangle in one line
                  "Breakeven widening = how much the spread can widen in a year before the extra carry is lost "
                  "(spread ÷ duration).",
                  "Risque de défaut implicite selon le triangle du crédit : spread ≈ intensité de défaut × (1 − "
                  "recouvrement). Écartement d'équilibre = hausse du spread sur un an qui efface le portage "
                  "supplémentaire (spread ÷ duration)."))
        ui.insight("warn", t("Implied probabilities are risk-neutral: they include a risk and liquidity premium, so they sit "  # risk-neutral vs real-world default rates
                             "well above historical default rates (especially for investment grade).",
                             "Ces probabilités sont risque-neutres : elles incluent une prime de risque et de liquidité "
                             "et dépassent donc nettement les taux de défaut historiques (surtout en investment grade)."))


# Credit ETFs: price and 1D / 1M / YTD / 1Y moves.
def _etfs(px: pd.DataFrame):
    rows = []
    for nm, tk in CREDIT_ETFS:  # one row per ETF
        m = data.moves(data.col(px, tk), "price")  # moves of its price
        if not m:
            rows.append([ui.esc(name(nm)), "n/a", "", "", ""])  # no data: n/a row
            continue  # next ETF
        rows.append([f'<span class="nm">{ui.esc(name(nm))}</span>', ui.fmt_level(m["last"]), ui.delta_html(m["1D"] / 100),  # price and 1D / 1M / YTD moves
                     ui.delta_html(m["1M"] / 100), ui.delta_html(m["YTD"] / 100)])
    ui.show(ui.html_table([t("Credit ETF", "ETF crédit"), t("Price", "Cours"), h("1D"), h("1M"), "YTD"], rows))  # ETF table
    ui.note(t("Tradable credit exposure (prices, not total return): what a client can buy or hedge with today.",  # prices, not total return
              "Exposition crédit négociable (cours, hors coupons) : ce qu'un client peut acheter ou utiliser pour se "
              "couvrir aujourd'hui."))


# HY spread against the VIX: daily scatter over two years, today highlighted.
def _credit_vs_equity(fr: dict, px: pd.DataFrame):
    hy = fr.get("BAMLH0A0HYM2", pd.Series(dtype=float)) * 100
    vix = data.col(px, "^VIX")  # VIX closes
    df = pd.concat([hy.rename("hy"), vix.rename("vix")], axis=1).dropna()  # HY spread and VIX on common dates
    if len(df) < 30:
        return  # too little data
    df = df.iloc[-504:]  # last two years
    c1, c2 = st.columns([1.3, 1])  # chart left, reading right
    with c1:
        fig = go.Figure()  # scatter chart
        fig.add_trace(go.Scatter(x=df["vix"], y=df["hy"], mode="markers", name=t("Daily (2 years)", "Quotidien (2 ans)"),  # one dot per day
                                 marker=dict(size=6, color=ui.ASSET["credit"][1], opacity=0.35),
                                 hovertemplate="VIX %{x:.1f} · HY %{y:.0f} bp<extra></extra>"))
        fig.add_trace(go.Scatter(x=[df["vix"].iloc[-1]], y=[df["hy"].iloc[-1]], mode="markers+text",  # today highlighted
                                 name=t("Today", "Aujourd'hui"), text=[t("today", "aujourd'hui")], textposition="top center",
                                 marker=dict(size=13, color=ui.INK, line=dict(color=ui.SURFACE, width=2))))
        ui.style(fig, height=330, xtitle="VIX (pts)", ytitle=t("US HY spread (bp)", "Spread HY US (pb)"), hover="closest")  # axes titles
        ui.chart(fig, key="cr_vix")  # draw it
        ui.note(t("Each dot is one day: equity implied volatility (x) against the high-yield spread (y).",  # how to read it
                  "Chaque point est une journée : volatilité implicite des actions (x) contre spread high yield (y)."))
    with c2:
        # Correlation of daily changes, and today's spread vs the level implied by the VIX (linear fit).
        corr = df["hy"].diff().corr(df["vix"].diff())
        fair = np.polyval(np.polyfit(df["vix"], df["hy"], 1), df["vix"].iloc[-1])  # spread implied by today's VIX on the fitted line
        gap = df["hy"].iloc[-1] - fair  # actual − implied, in bp
        verdict = (t("Credit looks <b>cheap</b> vs equity vol.", "Le crédit paraît <b>bon marché</b> face à la vol actions.")  # cheap / rich / in line, depending on the gap
                   if gap > 25 else
                   t("Credit looks <b>rich</b> vs equity vol: little reward if vol spikes.",
                     "Le crédit paraît <b>cher</b> face à la vol actions : peu de rémunération si la vol s'envole.")
                   if gap < -25 else
                   t("Credit and equity vol are consistent.", "Crédit et vol actions sont cohérents."))
        ui.insight("link", t(f"Daily changes correlate at <b>{corr:.2f}</b>. Equity holders are long a call on the firm and "  # why credit and equity vol move together (Merton)
                             "bondholders short a put (Merton model): when equity vol rises, spreads widen. At today's VIX "
                             f"the 2-year relation implies about {fair:.0f} bp; HY trades at {df['hy'].iloc[-1]:.0f} bp "
                             f"({gap:+.0f} bp). ",
                             f"Les variations quotidiennes sont corrélées à <b>{corr:.2f}</b>. L'actionnaire détient un "
                             "call sur l'entreprise et le créancier a vendu un put (modèle de Merton) : quand la vol "
                             "actions monte, les spreads s'écartent. Au VIX actuel, la relation sur 2 ans donne environ "
                             f"{fair:.0f} bp ; le HY se traite à {df['hy'].iloc[-1]:.0f} bp ({gap:+.0f} bp). ") + verdict,
                   title=t("Credit vs equity", "Crédit contre actions"))


# Draw the Credit page.
def render():
    # FRED spread and yield series, plus credit ETFs and the VIX from Yahoo.
    ids = (tuple(i for _, i, *_ in CREDIT_INDICES) + tuple(i for _, i, *_ in CREDIT_OAS)
           + tuple(i for _, i in CREDIT_YIELDS))
    with st.spinner(t("Loading credit data…", "Chargement des données de crédit…")):  # loading message while downloading
        fr = data.fred(ids, start="2018-01-01")  # all FRED spread and yield series since 2018
        px = data.prices(tuple(tk for _, tk in CREDIT_ETFS) + ("^VIX",), "2y")  # credit ETFs and the VIX, two years
    hy = fr.get("BAMLH0A0HYM2")  # US high-yield spread
    ui.page_header(t("Credit", "Crédit"),  # title, purpose and data date
                   t("How much investors are paid to take default risk, by rating and region; what those spreads imply for "
                     "defaults; and how credit trades against equity volatility.",
                     "Combien les investisseurs sont payés pour porter le risque de défaut, par notation et par région ; "
                     "ce que ces spreads impliquent pour les défauts ; et comment le crédit se comporte face à la "
                     "volatilité des actions."), "credit",
                   (t("ICE BofA spreads to ", "Spreads ICE BofA au ") + fdate(hy.index[-1])) if hy is not None and len(hy) else None)
    # No FRED key: say what is missing.
    if not data.fred_key():
        ui.insight("warn", t("No FRED key found: spreads need FRED_API_KEY in .streamlit/secrets.toml (see README).",
                             "Aucune clé FRED trouvée : les spreads nécessitent FRED_API_KEY dans .streamlit/secrets.toml "
                             "(voir le README)."))
    # Sections: KPI tiles, history, rating ladder, default risk, ETFs, credit vs equity vol, then the CDS caveat.
    _cards(fr)
    ui.section(t("Spread history by market", "Historique des spreads par marché"))  # history
    _history(fr)  # three-year charts
    ui.section(t("The rating ladder", "L'échelle des notations"),  # rating ladder
               t("Spreads rise as ratings fall; the gaps between buckets measure risk appetite.",
                 "Les spreads montent quand la notation baisse ; les écarts entre catégories mesurent l'appétit pour le risque."))
    _ladder(fr)  # ladder chart and decompression table
    ui.section(t("What spreads imply for defaults", "Ce que les spreads impliquent pour les défauts"),  # default risk
               t("Turn spreads into default probabilities and carry cushions.",
                 "Transformer les spreads en probabilités de défaut et en coussins de portage."))
    _default_risk(fr)  # sliders and default table
    ui.section(t("Credit ETFs", "ETF crédit"))  # credit ETFs
    _etfs(px)  # ETF table
    ui.section(t("Credit vs equity volatility", "Crédit et volatilité des actions"))  # credit vs equity volatility
    _credit_vs_equity(fr, px)  # scatter and reading
    ui.insight("warn", t("<b>CDS, iTraxx and CDX</b> (single-name and index credit default swaps: iTraxx Main / Crossover in "  # what free data cannot provide (CDS)
                         "Europe, CDX IG / HY in the US, 5-year tenor, new series every March and September) are dealer "
                         "data with no free feed. The cash-bond spreads above move with them; the CDS–bond <b>basis</b> "
                         "(CDS spread − bond spread) is usually small but widens in funding stress.",
                         "Les <b>CDS, iTraxx et CDX</b> (dérivés de crédit sur un émetteur ou un indice : iTraxx Main et "
                         "Crossover en Europe, CDX IG et HY aux États-Unis, maturité 5 ans, nouvelle série chaque mars et "
                         "septembre) sont des données de banques sans flux gratuit. Les spreads obligataires ci-dessus "
                         "évoluent avec eux ; la <b>base</b> CDS–obligation (spread CDS − spread obligataire) est "
                         "généralement faible mais s'élargit en cas de tension sur le financement."),
               title=t("CDS indices", "Indices de CDS"))
    ui.source(t("FRED (ICE BofA option-adjusted spreads and effective yields) · Yahoo Finance (credit ETFs, VIX).",  # sources
                "FRED (spreads ajustés des options et rendements effectifs ICE BofA) · Yahoo Finance (ETF crédit, VIX)."))
