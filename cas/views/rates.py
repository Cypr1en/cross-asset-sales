"""Rates: government curves, curve moves (bull/bear, steepening/flattening), forwards,
sovereign spreads, money markets and the real-yield / breakeven split."""

# NumPy / pandas, Plotly and Streamlit.
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Analytics (bootstrap, forwards, curve regimes), loaders, design system, language helpers, instrument lists.
from cas import analytics as an
from cas import data, ui
from cas.i18n import L, fdate, fmonth, h, is_fr, t, tenor
from cas.universe import GILT, OECD_10Y, UST, name

# Overnight reference rates: name, FRED id, currency, tenor, description (bilingual).
OVERNIGHT = [("SOFR", "SOFR", "USD", "O/N", ("Secured (repo), New York Fed; replaced USD LIBOR",
                                             "Garanti (repo), Fed de New York ; a remplacé le LIBOR USD")),
             ("EFFR", "DFF", "USD", "O/N", ("Unsecured interbank, the Fed's operating target",
                                            "Interbancaire non garanti, cible opérationnelle de la Fed")),
             ("SOFR 30D", "SOFR30DAYAVG", "USD", "30D", ("Compounded SOFR over the last 30 days",
                                                          "SOFR composé sur les 30 derniers jours")),
             ("SOFR 90D", "SOFR90DAYAVG", "USD", "90D", ("Compounded SOFR over the last 90 days",
                                                          "SOFR composé sur les 90 derniers jours")),
             ("SOFR 180D", "SOFR180DAYAVG", "USD", "180D", ("Compounded SOFR over the last 180 days",
                                                             "SOFR composé sur les 180 derniers jours")),
             ("€STR", "ECBESTRVOLWGTTRMDMNRT", "EUR", "O/N", ("Unsecured overnight, ECB; replaced EONIA",
                                                              "Au jour le jour non garanti, BCE ; a remplacé l'EONIA")),
             ("SONIA", "IUDSOIA", "GBP", "O/N", ("Unsecured overnight, Bank of England; replaced GBP LIBOR",
                                                 "Au jour le jour non garanti, Banque d'Angleterre ; a remplacé le LIBOR GBP"))]
# Look-back horizons for curve changes.
OFFSETS = {"1W": pd.DateOffset(weeks=1), "1M": pd.DateOffset(months=1), "3M": pd.DateOffset(months=3),
           "1Y": pd.DateOffset(years=1)}
# Display names of the three curves.
CURVE_NAMES = {"ust": ("US Treasuries", "Treasuries US"), "ecb": ("Euro area AAA (≈ Bund)", "Zone euro AAA (≈ Bund)"),
               "gilt": ("UK gilts (zero-coupon)", "Gilts britanniques (zéro-coupon)")}


# French tenor labels: O/N → JJ (jour le jour), 30D → 30J.
def _days_label(lab: str) -> str:
    """O/N and 30D in English; JJ (jour le jour) and 30J in French."""
    if not is_fr():
        return lab
    return "JJ" if lab == "O/N" else lab.replace("D", "J")


# Build the three curves as tables (dates × maturity in years).
def _curve_frames(fr: dict) -> dict[str, pd.DataFrame]:
    """{curve key: DataFrame(date x tenor in years)}"""
    out = {}
    # US Treasuries from FRED, one column per maturity.
    ust = pd.DataFrame({an.TENOR_YEARS[k]: fr[i] for k, i in UST if not fr[i].empty}).sort_index()
    if not ust.empty:
        out["ust"] = ust.dropna(how="all").ffill()
    # Euro area AAA curve from the ECB.
    ecb = data.ecb_curve()
    if not ecb.empty:
        out["ecb"] = ecb.rename(columns=an.TENOR_YEARS).sort_index().ffill()
    # UK gilt zero-coupon curve from the Bank of England (Bank Rate as a near-zero maturity).
    boe = data.boe_series(tuple(c for _, c, _ in GILT))
    if not boe.empty:
        g = boe.rename(columns={c: tt for _, c, tt in GILT}).rename(columns={0.0: 0.003})  # Bank Rate at overnight
        out["gilt"] = g.sort_index().ffill()
    return out


# Axis label of a maturity in years: O/N, 3M, 2Y (2A in French)...
def _tenor_label(x: float) -> str:
    if x < 0.01:
        return _days_label("O/N")
    if x < 1:
        return f"{round(x * 12)}M"
    return tenor(f"{x:g}Y")


# Curve today vs 1W / 1M / 1Y ago (left) and the change of each maturity in bp (right).
def _curve_chart(df: pd.DataFrame, key: str):
    lastd = df.index[-1]
    # Dates of the four snapshots and their colours.
    snaps = {"now": (lastd, t("Today", "Aujourd'hui")), "1W": (lastd - OFFSETS["1W"], t("1 week ago", "Il y a 1 semaine")),
             "1M": (lastd - OFFSETS["1M"], t("1 month ago", "Il y a 1 mois")),
             "1Y": (lastd - OFFSETS["1Y"], t("1 year ago", "Il y a 1 an"))}
    colours = {"now": ui.ASSET["rates"][1], "1W": ui.SERIES[1], "1M": ui.SERIES[2], "1Y": ui.AXIS}
    c1, c2 = st.columns([1.5, 1])
    with c1:
        fig = go.Figure()
        # One line per snapshot (oldest first so today is drawn on top).
        for k, (d, lab) in reversed(list(snaps.items())):
            past = df.loc[:d]
            if past.empty:
                continue
            row = past.iloc[-1].dropna().sort_index()
            fig.add_trace(go.Scatter(x=row.index, y=row.values, name=lab, mode="lines+markers",
                                     line=dict(color=colours[k], width=2.6 if k == "now" else 1.6),
                                     marker=dict(size=7 if k == "now" else 5),
                                     customdata=[_tenor_label(x) for x in row.index],
                                     hovertemplate=f"{lab} %{{customdata}}: %{{y:.2f}}%<extra></extra>"))
        # Log maturity axis so the short end is readable.
        ui.style(fig, height=340, ysuffix="%", hover="closest", xtitle=t("maturity (years)", "maturité (années)"))
        ticks = sorted(df.columns)
        fig.update_xaxes(type="log", tickvals=ticks, ticktext=[_tenor_label(x) for x in ticks])
        ui.chart(fig, key=f"rt_curve_{key}")
        ui.note(t(f"{L(CURVE_NAMES[key])}: yield by maturity today and at three earlier dates (maturity axis in log "
                  "scale so the short end is readable).",
                  f"{L(CURVE_NAMES[key])} : taux par maturité aujourd'hui et à trois dates antérieures (axe des "
                  "maturités en échelle logarithmique pour lire le court terme)."))
    with c2:
        # Change over the chosen horizon, in bp, one bar per maturity.
        hz = st.segmented_control(t("Change over", "Variation sur"), list(OFFSETS), format_func=h, default="1M",
                                  key=f"rt_h_{key}") or "1M"
        ref = df.loc[:lastd - OFFSETS[hz]]
        if ref.empty:
            st.caption(t("Not enough history.", "Historique insuffisant."))
            return
        chg = ((df.iloc[-1] - ref.iloc[-1]) * 100).dropna().sort_index()
        fig = go.Figure(go.Bar(x=[_tenor_label(x) for x in chg.index], y=chg.values,
                               marker=dict(color=ui.bar_colours(chg.values), cornerradius=4),
                               text=[f"{v:+.0f}" for v in chg.values], textposition="outside", cliponaxis=False,
                               hovertemplate="%{x}: %{y:+.1f} bp<extra></extra>"))
        ui.style(fig, height=290, legend=False, hover="closest", ytitle=t("bp", "pb"))
        fig.update_yaxes(zeroline=True, zerolinecolor=ui.AXIS)
        ui.chart(fig, key=f"rt_chg_{key}")
        ui.note(t(f"Change of each maturity over {h(hz)}, in basis points (blue = yields up, red = down).",
                  f"Variation de chaque maturité sur {h(hz)}, en points de base (bleu = hausse des taux, rouge = baisse)."))
        # Curve regime from the moves of the maturities closest to 2Y and 10Y.
        tenors = list(chg.index)
        short = min(tenors, key=lambda x: abs(x - 2)) if tenors else None
        long_ = min(tenors, key=lambda x: abs(x - 10)) if tenors else None
        if short is not None and long_ is not None and short != long_:
            reg = an.curve_regime(chg[short], chg[long_])
            ui.insight("read", f"<b>{L(an.REGIME_NAMES[reg])}</b> ({_tenor_label(short)} {chg[short]:+.0f} bp, "
                               f"{_tenor_label(long_)} {chg[long_]:+.0f} bp {t('over', 'sur')} {h(hz)}). "
                               f"{L(an.REGIMES[reg])}", title=t("Curve move", "Mouvement de courbe"))


# Bull / bear / steepener / flattener quadrant: x = average move of 2Y and 10Y, y = 10Y − 2Y move.
def _regime_quadrant(ust: pd.DataFrame):
    if 2 not in ust or 10 not in ust:
        return
    c1, c2 = st.columns([1, 1.25])
    with c1:
        # US 2Y and 10Y moves over 1W, 1M and 3M (one dot each).
        two, ten = ust[2].dropna(), ust[10].dropna()
        pts = []
        for hz in ("1W", "1M", "3M"):
            d2 = (two.iloc[-1] - data.value_at(two, two.index[-1] - OFFSETS[hz])) * 100
            d10 = (ten.iloc[-1] - data.value_at(ten, ten.index[-1] - OFFSETS[hz])) * 100
            pts.append((h(hz), (d2 + d10) / 2, d10 - d2, L(an.REGIME_NAMES[an.curve_regime(d2, d10)])))
        # Symmetric axis range, the four quadrant labels, then the dots.
        lim = max(10, max(max(abs(p[1]), abs(p[2])) for p in pts) * 1.3)
        fig = go.Figure()
        for x, y, txt in ((-lim * .55, lim * .85, "Bull steepener"), (lim * .55, lim * .85, "Bear steepener"),
                          (-lim * .55, -lim * .85, "Bull flattener"), (lim * .55, -lim * .85, "Bear flattener")):
            fig.add_annotation(x=x, y=y, text=txt, showarrow=False, font=dict(size=12, color=ui.MUTED))
        fig.add_trace(go.Scatter(x=[p[1] for p in pts], y=[p[2] for p in pts], mode="markers+text+lines",
                                 text=[p[0] for p in pts], textposition="top center", line=dict(color=ui.AXIS, width=1),
                                 marker=dict(size=13, color=ui.ASSET["rates"][1], line=dict(color=ui.SURFACE, width=2)),
                                 customdata=[p[3] for p in pts],
                                 hovertemplate="%{text}: " + t("level", "niveau") + " %{x:+.0f} bp, " + t("slope", "pente")
                                 + " %{y:+.0f} bp<br>%{customdata}<extra></extra>"))
        fig.add_hline(y=0, line_color=ui.AXIS, line_width=1)
        fig.add_vline(x=0, line_color=ui.AXIS, line_width=1)
        ui.style(fig, height=360, legend=False, hover="closest",
                 xtitle=t("Δ level: average of 2Y and 10Y (bp)", "Δ niveau : moyenne 2 ans et 10 ans (pb)"),
                 ytitle=t("Δ slope: 10Y − 2Y (bp)", "Δ pente : 10 ans − 2 ans (pb)"))
        fig.update_xaxes(range=[-lim, lim], showgrid=True, gridcolor=ui.GRID)
        fig.update_yaxes(range=[-lim, lim])
        ui.chart(fig, key="rt_quadrant")
        ui.note(t("Each dot is the US curve move over 1W, 1M and 3M: right = yields up (bear), left = down (bull); up = "
                  "steeper, down = flatter.",
                  "Chaque point est le mouvement de la courbe US sur 1S, 1M et 3M : à droite = taux en hausse (bear), à "
                  "gauche = en baisse (bull) ; en haut = plus pentue, en bas = plus plate."))
    with c2:
        # Table of the regimes and what they usually mean; cross-asset reading below.
        rows = [[f"<b>{L(an.REGIME_NAMES[k])}</b>", ui.esc(L(v))] for k, v in an.REGIMES.items() if k != "Little change"]
        ui.show(ui.html_table([t("Regime", "Régime"), t("What it usually means", "Ce que cela signifie en général")],
                              rows, wrap_cols=(1,)))
        ui.insight("link", t("Bear flattener → USD up, equities (growth) down, financials mixed. Bull steepener → cuts "
                             "priced, USD down, gold and small caps up. Bear steepener → term premium: long bonds and real "
                             "estate down. Bull flattener → flight to quality, defensives up.",
                             "Bear flattener → USD en hausse, actions de croissance en baisse, financières partagées. Bull "
                             "steepener → baisses de taux intégrées, USD en baisse, or et petites capitalisations en hausse. "
                             "Bear steepener → prime de terme : obligations longues et immobilier en baisse. Bull flattener "
                             "→ fuite vers la qualité, défensives en hausse."),
                   title=t("Cross-asset reading", "Lecture multi-actifs"))


# Curve slopes over five years: 2s10s, 3m10y, 5s30s in bp, with the zero line (inversion).
def _spreads_history(ust: pd.DataFrame):
    if not {0.25, 2, 5, 10, 30} <= set(ust.columns):
        return
    c210, c310, c530 = t("2s10s (10Y − 2Y)", "2-10 ans (10A − 2A)"), t("3m10y (10Y − 3M)", "3 mois-10 ans (10A − 3M)"), \
        t("5s30s (30Y − 5Y)", "5-30 ans (30A − 5A)")
    df = pd.DataFrame({c210: (ust[10] - ust[2]) * 100, c310: (ust[10] - ust[0.25]) * 100,
                       c530: (ust[30] - ust[5]) * 100}).dropna()
    if df.empty:
        return
    df = df.loc[df.index >= df.index[-1] - pd.DateOffset(years=5)]
    fig = ui.line_fig(df, colours=[ui.ASSET["rates"][1], ui.SERIES[1], ui.SERIES[2]], height=320, ysuffix=" bp",
                      hover_fmt=".0f")
    fig.add_hline(y=0, line_color=ui.INK2, line_width=1)
    ui.chart(fig, key="rt_spreads")
    ui.note(t("US curve slopes in basis points over five years; below zero the curve is inverted.",
              "Pentes de la courbe US en points de base sur cinq ans ; sous zéro, la courbe est inversée."))
    # Current slopes and the last date the 2s10s was inverted.
    cur = df.iloc[-1]
    inv = df[c210] < 0
    last_inv = inv[inv].index.max() if inv.any() else None
    since = (t(f"Last inverted on {fdate(last_inv)}. ", f"Dernière inversion le {fdate(last_inv)}. ")
             if last_inv is not None and cur.iloc[0] >= 0 else "")
    ui.insight("read", t(f"2s10s at <b>{cur.iloc[0]:+.0f} bp</b>, 3m10y at <b>{cur.iloc[1]:+.0f} bp</b>. ",
                         f"Pente 2-10 ans à <b>{cur.iloc[0]:+.0f} bp</b>, 3 mois-10 ans à <b>{cur.iloc[1]:+.0f} bp</b>. ")
               + since
               + t("An inverted curve (short rates above long rates) says the market expects rate cuts, historically "
                   "ahead of recessions; the <b>re-steepening</b> after an inversion often comes when cuts actually start.",
                   "Une courbe inversée (taux courts au-dessus des taux longs) signifie que le marché attend des baisses "
                   "de taux, historiquement avant les récessions ; la <b>repentification</b> qui suit arrive souvent "
                   "quand les baisses commencent vraiment."),
               title=t("Inversion", "Inversion"))


# Zero-coupon and forward curves bootstrapped from today's Treasury par yields.
def _forwards(ust: pd.DataFrame):
    row = ust.iloc[-1].dropna()
    row = row[row.index >= 0.5]
    if len(row) < 5:
        return
    # Bootstrap on a half-year grid, then 1-year forward rates along the curve.
    curve = an.bootstrap_par(list(row.index), list(row.values))
    grid = curve["t"][curve["t"] <= 29]
    fwd1 = [an.forward_rate(curve, x, x + 1) for x in grid]
    c1, c2 = st.columns([1.5, 1])
    with c1:
        # Chart: par, zero-coupon and 1-year forward curves.
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=curve["t"], y=curve["par"], name=t("Par yield (market)", "Taux pair (marché)"),
                                 mode="lines", line=dict(color=ui.AXIS, width=2)))
        fig.add_trace(go.Scatter(x=curve["t"], y=curve["zero"], name=t("Zero-coupon (bootstrapped)", "Zéro-coupon (bootstrap)"),
                                 mode="lines", line=dict(color=ui.ASSET["rates"][1], width=2.4)))
        fig.add_trace(go.Scatter(x=grid, y=fwd1, name=t("1-year forward rate", "Taux forward 1 an"), mode="lines",
                                 line=dict(color=ui.SERIES[1], width=2)))
        ui.style(fig, height=330, ysuffix="%", xtitle=t("years", "années"))
        ui.chart(fig, key="rt_fwd")
        ui.note(t("US Treasury par curve, the zero-coupon curve bootstrapped from it, and the 1-year rate implied for each "
                  "future year (the market's break-even path).",
                  "Courbe des taux pairs des Treasuries, courbe zéro-coupon qui en est extraite (bootstrap) et taux à "
                  "1 an implicite pour chaque année future (trajectoire d'équilibre du marché)."))
    with c2:
        # Table of standard forwards (1y1y, 2y3y, 5y5y, 10y10y...) vs the spot rate of the same length.
        rows = []
        for lab, t1, t2 in (("1y1y", 1, 2), ("2y1y", 2, 3), ("1y2y", 1, 3), ("2y3y", 2, 5), ("5y5y", 5, 10), ("10y10y", 10, 20)):
            f = an.forward_rate(curve, t1, t2)
            spot = float(np.interp(t2 - t1, curve["t"], curve["zero"]))
            rows.append([f"<b>{lab}</b>", f"{f:.2f}%", f"{spot:.2f}%", ui.delta_html((f - spot) * 100, "bp")])
        ui.show(ui.html_table([t("Forward", "Forward"), t("Rate", "Taux"), t("Spot same tenor", "Spot même durée"),
                               t("Fwd − spot", "Fwd − spot")], rows))
        ui.note(t("'2y3y' = the 3-year rate starting in 2 years. Forward above spot = the market prices higher rates later "
                  "(or demands a term premium).",
                  "« 2y3y » = le taux à 3 ans qui démarre dans 2 ans. Forward au-dessus du spot = le marché intègre des "
                  "taux plus élevés plus tard (ou exige une prime de terme)."))
        ui.insight("sales", t("Forward-starting swaps and payer/receiver swaptions are priced off these forwards: a client "
                              "who thinks rates will stay below the forwards receives fixed forward.",
                              "Les swaps à départ différé et les swaptions payeuses ou receveuses se valorisent à partir de "
                              "ces forwards : un client qui pense que les taux resteront sous les forwards reçoit le taux "
                              "fixe à terme."))


# Euro sovereign 10Y yields (OECD monthly) and their spread over the Bund.
def _sovereigns(fr: dict):
    df = pd.DataFrame({nm: fr[i] for nm, i in OECD_10Y if not fr[i].empty}).dropna(how="all")
    if df.empty or "Germany (Bund)" not in df:
        ui.insight("warn", t("OECD sovereign yields unavailable.", "Rendements souverains de l'OCDE indisponibles."))
        return
    # Latest month and 12 months earlier.
    ff = df.ffill()
    last = ff.iloc[-1]
    prev = ff.iloc[-13] if len(ff) > 13 else ff.iloc[0]
    rows = []
    # Yield, spread over the Bund and its 12-month change for each country.
    for nm in df.columns:
        is_de = nm.startswith("Germany")
        sp = (last[nm] - last["Germany (Bund)"]) * 100
        sp_prev = (prev[nm] - prev["Germany (Bund)"]) * 100
        rows.append([f'<span class="nm">{ui.esc(name(nm))}</span>', ui.fmt_rate(last[nm]),
                     "—" if is_de else f"{sp:+.0f} bp", "—" if is_de else ui.delta_html(sp - sp_prev, "bp"),
                     ui.delta_html((last[nm] - prev[nm]) * 100, "bp")])
    c1, c2 = st.columns([1.35, 1])
    with c1:
        ui.show(ui.html_table([t("10Y government bond", "Obligation d'État 10 ans"), t("Yield", "Taux"),
                               t("Spread vs Bund", "Spread vs Bund"), t("Spread chg 12M", "Var. spread 12M"),
                               t("Yield chg 12M", "Var. taux 12M")], rows))
        ui.note(t(f"Monthly averages (OECD via FRED), latest month {fmonth(df.index[-1])}: daily OAT, BTP and Bund yields "
                  "are not freely available.",
                  f"Moyennes mensuelles (OCDE via FRED), dernier mois {fmonth(df.index[-1])} : les taux quotidiens OAT, BTP "
                  "et Bund ne sont pas disponibles gratuitement."))
    with c2:
        # Spreads over the Bund over six years (one line per country).
        sp = pd.DataFrame({f"{name(nm).split(' ')[0]} − Bund": (df[nm] - df["Germany (Bund)"]) * 100
                           for nm in ("France (OAT)", "Italy (BTP)", "Spain (Bonos)") if nm in df}).dropna()
        if sp.empty:
            return
        fig = ui.line_fig(sp.loc[sp.index >= sp.index[-1] - pd.DateOffset(years=6)], height=300, ysuffix=" bp",
                          hover_fmt=".0f")
        ui.chart(fig, key="rt_sov")
        ui.note(t("Euro area 10Y spreads over the Bund in basis points: the market's price of each country's fiscal and "
                  "political risk.",
                  "Spreads à 10 ans de la zone euro contre le Bund, en points de base : le prix du risque budgétaire et "
                  "politique de chaque pays."))
    ui.insight("link", t("Wider OAT–Bund or BTP–Bund spreads = fiscal or political stress in the euro area: usually with a "
                         "weaker EUR, underperforming French/Italian banks and calls for an ECB backstop (TPI).",
                         "Des spreads OAT–Bund ou BTP–Bund plus larges signalent une tension budgétaire ou politique dans "
                         "la zone euro : en général avec un euro plus faible, des banques françaises ou italiennes à la "
                         "traîne et des appels à un filet de sécurité de la BCE (TPI)."),
               title=t("Why spreads matter", "Pourquoi les spreads comptent"))


# Overnight rates (SOFR, EFFR, €STR, SONIA, SOFR averages) with 1D / 1M / 1Y changes.
def _money_markets(fr: dict):
    rows = []
    for nm, i, ccy, ten, desc in OVERNIGHT:
        m = data.moves(fr.get(i, pd.Series(dtype=float)), "rate")
        rows.append([f'<span class="nm">{ui.esc(_days_label(nm) if "SOFR " in nm else nm)}</span>', ccy, _days_label(ten),
                     ui.fmt_rate(m.get("last")) if m else "n/a", ui.delta_html(m.get("1M"), "bp") if m else "n/a",
                     fdate(m["date"]) if m else "n/a", f'<span class="mut">{ui.esc(L(desc))}</span>'])
    ui.show(ui.html_table([t("Rate", "Taux"), t("Ccy", "Devise"), t("Tenor", "Durée"), t("Level", "Niveau"),
                           t("1M chg", "Var. 1M"), t("Date", "Date"), t("What it is", "Définition")], rows))
    ui.note(t("Overnight risk-free rates (the floating legs of OIS swaps) and SOFR compounded averages (used in loans and "
              "floating-rate notes since the end of LIBOR).",
              "Taux sans risque au jour le jour (jambes variables des swaps OIS) et moyennes composées du SOFR "
              "(utilisées dans les prêts et les obligations à taux variable depuis la fin du LIBOR)."))
    # What free data cannot provide (swap / OIS curves).
    ui.insight("warn", t("Swap and OIS curves (SOFR, €STR, SONIA swaps), swap spreads and swaption vols come from dealer "
                         "screens and are not free. The forward curve above is built from Treasuries and the Fed path from "
                         "fed funds futures (Macro page): the closest free proxies.",
                         "Les courbes de swaps et d'OIS (swaps SOFR, €STR, SONIA), les spreads de swap et les vols de "
                         "swaptions proviennent des écrans des banques et ne sont pas gratuits. La courbe forward ci-dessus "
                         "est construite à partir des Treasuries, et la trajectoire de la Fed à partir des futures fed "
                         "funds (page Macro) : les meilleures approximations gratuites."))


# Nominal 10Y = real 10Y (TIPS) + breakeven inflation, over three years.
def _real_vs_breakeven(fr: dict):
    cols = {t("Nominal 10Y", "Nominal 10 ans"): fr["DGS10"], t("Real 10Y (TIPS)", "Réel 10 ans (TIPS)"): fr["DFII10"],
            t("Breakeven inflation 10Y", "Inflation anticipée 10 ans"): fr["T10YIE"]}
    df = pd.DataFrame(cols).dropna()
    if df.empty:
        return
    df = df.loc[df.index >= df.index[-1] - pd.DateOffset(years=3)]
    fig = ui.line_fig(df, colours=[ui.ASSET["rates"][1], ui.SERIES[2], ui.SERIES[1]], height=320, ysuffix="%")
    ui.chart(fig, key="rt_real")
    ui.note(t("Nominal yield = real yield + breakeven inflation (the inflation rate that equalises a Treasury and a TIPS), "
              "US 10-year, daily.",
              "Taux nominal = taux réel + inflation anticipée (le point mort d'inflation qui égalise un Treasury et un "
              "TIPS), 10 ans US, quotidien."))
    # One-month change of each, and which one drove the nominal move.
    past = df.loc[:df.index[-1] - pd.DateOffset(months=1)]
    if past.empty:
        return
    d = (df.iloc[-1] - past.iloc[-1]) * 100
    real_d, be_d = d.iloc[1], d.iloc[2]
    driver = t("real yields", "les taux réels") if abs(real_d) > abs(be_d) else t("inflation expectations",
                                                                                     "les anticipations d'inflation")
    ui.insight("link", t(f"Over one month the 10Y moved {d.iloc[0]:+.0f} bp: real yield {real_d:+.0f} bp, breakeven "
                         f"{be_d:+.0f} bp → driven mostly by <b>{driver}</b>. Rising real yields hurt gold and growth "
                         "stocks most; rising breakevens help commodities and inflation-linked bonds.",
                         f"Sur un mois, le 10 ans a bougé de {d.iloc[0]:+.0f} bp : taux réel {real_d:+.0f} bp, inflation "
                         f"anticipée {be_d:+.0f} bp → mouvement surtout porté par <b>{driver}</b>. La hausse des taux "
                         "réels pénalise surtout l'or et les valeurs de croissance ; celle de l'inflation anticipée "
                         "profite aux matières premières et aux obligations indexées."),
               title=t("What drives the 10Y", "Ce qui fait bouger le 10 ans"))


# Draw the Rates page.
def render():
    # FRED series needed: Treasury curve, OECD yields, overnight rates, TIPS and breakevens.
    ids = tuple(i for _, i in UST) + tuple(i for _, i in OECD_10Y) + tuple(o[1] for o in OVERNIGHT) + (
        "DFII10", "T10YIE", "T5YIFR", "T5YIE")
    # Download FRED series and build the three curves.
    with st.spinner(t("Loading rates data…", "Chargement des données de taux…")):
        fr = data.fred(ids, start="2019-01-01")
        curves = _curve_frames(fr)
    ust = curves.get("ust", pd.DataFrame())
    ui.page_header(t("Rates", "Taux"),
                   t("Government curves and how they move, forwards, euro sovereign spreads, money-market rates and the "
                     "split of yields into real rates and inflation.",
                     "Courbes souveraines et leurs mouvements, taux forward, spreads souverains européens, taux "
                     "monétaires et décomposition des taux entre taux réels et inflation."), "rates",
                   (t("US Treasury data to ", "Données Treasuries au ") + fdate(ust.index[-1])) if not ust.empty else None)
    # No FRED key: say what is missing.
    if not data.fred_key():
        ui.insight("warn", t("No FRED key found: add FRED_API_KEY to .streamlit/secrets.toml (see README).",
                             "Aucune clé FRED trouvée : ajoutez FRED_API_KEY dans .streamlit/secrets.toml (voir le README)."))
    # KPI tiles: US 2Y, 10Y, 30Y, the 2s10s slope, euro AAA and gilt 10Y.
    cards = []
    for label, i in (((t("US 2Y", "US 2 ans")), "DGS2"), (t("US 10Y", "US 10 ans"), "DGS10"), (t("US 30Y", "US 30 ans"), "DGS30"),
                     (t("US 10Y real", "US 10 ans réel"), "DFII10"), (t("10Y breakeven", "Inflation anticipée 10 ans"), "T10YIE"),
                     (t("5y5y inflation", "Inflation 5 ans dans 5 ans"), "T5YIFR")):
        m = data.moves(fr[i], "rate")
        if m:
            cards.append(ui.kpi(label, ui.fmt_rate(m["last"]), m["1D"], "bp",
                                sub=f"{h('1M')} {data.fmt_move(m['1M'], 'rate')}", asset="rates", spark=fr[i]))
    if not ust.empty and {2, 10} <= set(ust.columns):
        s = (ust[10] - ust[2]).dropna()
        m = data.moves(s, "rate")
        if m:
            cards.append(ui.kpi(t("2s10s slope", "Pente 2-10 ans"), f"{m['last'] * 100:+.0f} bp", m["1D"], "bp",
                                sub=f"{h('1M')} {data.fmt_move(m['1M'], 'rate')}", asset="rates", spark=s))
    for key, label in (("ecb", t("Euro AAA 10Y", "Zone euro AAA 10 ans")), ("gilt", t("UK gilt 10Y", "Gilt 10 ans"))):
        dfc = curves.get(key)
        if dfc is not None and 10 in dfc:
            m = data.moves(dfc[10], "rate")
            if m:
                cards.append(ui.kpi(label, ui.fmt_rate(m["last"]), m["1D"], "bp",
                                    sub=f"{h('1M')} {data.fmt_move(m['1M'], 'rate')}", asset="rates", spark=dfc[10]))
    if cards:
        ui.kpi_grid(cards, min_width=170)

    # Sections: curves, regime quadrant, slopes, forwards, sovereign spreads, money markets, real yields.
    ui.section(t("Yield curves", "Courbes de taux"),
               t("Today vs one week, one month and one year ago; choose the curve.",
                 "Aujourd'hui contre il y a une semaine, un mois et un an ; choisissez la courbe."))
    if curves:
        keys = list(curves)
        which = st.segmented_control(t("Curve", "Courbe"), keys, format_func=lambda k: L(CURVE_NAMES[k]),
                                     default=keys[0], key="rt_which") or keys[0]
        _curve_chart(curves[which], which)
    if not ust.empty:
        ui.section(t("Bull, bear, steepening, flattening", "Bull, bear, pentification, aplatissement"),
                   t("The four ways a curve moves, and what each one says.",
                     "Les quatre façons dont une courbe bouge, et ce que chacune signifie."))
        _regime_quadrant(ust)
        ui.section(t("Curve slopes and inversion", "Pentes de courbe et inversion"))
        _spreads_history(ust)
        ui.section(t("Forward rates", "Taux forward"),
                   t("What today's curve implies for future rates.", "Ce que la courbe actuelle implique pour les taux futurs."))
        _forwards(ust)
    ui.section(t("Euro sovereign spreads (Bund, OAT, BTP, Bonos, Gilt)", "Spreads souverains (Bund, OAT, BTP, Bonos, Gilt)"))
    _sovereigns(fr)
    ui.section(t("Money markets and OIS", "Marché monétaire et OIS"))
    _money_markets(fr)
    ui.section(t("Real yields and breakeven inflation", "Taux réels et inflation anticipée"))
    _real_vs_breakeven(fr)
    ui.source(t("FRED (US Treasury H.15, TIPS, breakevens, SOFR, EFFR, €STR, SONIA, OECD 10Y yields) · ECB (euro AAA spot "
                "curve, Svensson) · Bank of England (gilt zero-coupon yields, Bank Rate).",
                "FRED (Treasuries H.15, TIPS, inflation anticipée, SOFR, EFFR, €STR, SONIA, taux 10 ans OCDE) · BCE "
                "(courbe zéro-coupon AAA de la zone euro, Svensson) · Banque d'Angleterre (taux zéro-coupon des gilts, "
                "Bank Rate)."))
