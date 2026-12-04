"""Commodities: front-month prices and performance, futures curves and calendar spreads,
and the macro drivers (real yields, the dollar, growth)."""

# NumPy / pandas, Plotly and Streamlit.
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Loaders, design system, language helpers, instrument lists.
from cas import data, ui
from cas.i18n import L, fdate, h, t
from cas.universe import COMMODITIES, FUTURES_CURVES, name

# Colour slot of each commodity group, and what drives each commodity (bilingual table).
GROUP_SLOT = {"Energy": 1, "Precious metals": 3, "Industrial metals": 0, "Agriculture": 2}
DRIVERS = [
    (("Crude oil", "Pétrole brut"),
     ("OPEC+ quotas, US shale output, inventories (EIA weekly), refinery demand, geopolitics on supply routes, the dollar.",
      "Quotas de l'OPEP+, production de pétrole de schiste américain, stocks (EIA, chaque semaine), demande des "
      "raffineries, géopolitique sur les routes d'approvisionnement, dollar.")),
    (("Natural gas", "Gaz naturel"),
     ("Weather (heating/cooling), storage levels vs the 5-year average, LNG export capacity; TTF (Europe) depends on LNG "
      "imports since 2022.",
      "Météo (chauffage, climatisation), niveau des stocks par rapport à la moyenne sur 5 ans, capacités d'export de "
      "GNL ; le TTF (Europe) dépend des importations de GNL depuis 2022.")),
    (("Gold", "Or"),
     ("US real yields (opportunity cost of holding a zero-yield asset), the dollar, central-bank buying, fear and "
      "geopolitics.",
      "Taux réels américains (coût d'opportunité d'un actif sans rendement), dollar, achats des banques centrales, "
      "peur et géopolitique.")),
    (("Copper", "Cuivre"),
     ("Chinese construction and grid investment, global manufacturing (PMIs), energy-transition demand, mine supply "
      "disruptions.",
      "Construction et investissements dans les réseaux électriques en Chine, industrie mondiale (PMI), demande liée "
      "à la transition énergétique, perturbations de l'offre minière.")),
    (("Grains & softs", "Céréales et produits tropicaux"),
     ("Weather and harvests (US, Brazil, Black Sea), the dollar, biofuel mandates, export bans.",
      "Météo et récoltes (États-Unis, Brésil, mer Noire), dollar, obligations d'incorporation de biocarburants, "
      "interdictions d'exportation.")),
]


# Price table by group: last, unit, 1D to 1Y moves, 1M realised vol.
def _table(px: pd.DataFrame):
    rows, groups = [], {}
    # One group header row per commodity group.
    for g, items in COMMODITIES.items():
        groups[len(rows)] = name(g)
        for nm, tk, unit in items:
            s = data.col(px, tk)
            m = data.moves(s, "price")
            # No data: an n/a row.
            if not m:
                rows.append([f'<span class="nm">{name(nm)}</span>', "n/a", unit] + [""] * 6)
                continue
            # 1-month realised volatility.
            vol = data.realised_vol(s).iloc[-1]
            rows.append([f'<span class="nm">{name(nm)}</span>', ui.fmt_level(m["last"]), f'<span class="mut">{unit}</span>']
                        + [ui.delta_html(m[k] / 100) for k in ("1D", "1W", "1M", "YTD", "1Y")]
                        + [f"{vol:.0f}%" if np.isfinite(vol) else "n/a"])
    # Table and its caveat (front-month futures roll every month).
    ui.show(ui.html_table([t("Commodity", "Matière première"), t("Last", "Dernier"), t("Unit", "Unité"), h("1D"), h("1W"),
                           h("1M"), "YTD", h("1Y"), t("Vol 1M", "Vol 1M")], rows, groups=groups))
    ui.note(t("Front-month futures (the nearest contract, rolled by Yahoo), so long-horizon changes include roll jumps; "
              "Vol 1M = annualised volatility of the last 21 daily returns.",
              "Futures de première échéance (contrat le plus proche, roulé par Yahoo) : les variations longues incluent "
              "des sauts de roulement ; Vol 1M = volatilité annualisée des 21 derniers rendements quotidiens."))


# Ranked performance over the chosen horizon, coloured by group.
def _performance(px: pd.DataFrame):
    hz = ["1W", "1M", "3M", "YTD", "1Y"]
    hsel = st.segmented_control(t("Horizon", "Horizon"), hz, format_func=h, default="YTD", key="co_h") or "YTD"
    perf = []
    # Move of each commodity over the horizon.
    for g, items in COMMODITIES.items():
        for nm, tk, _ in items:
            m = data.moves(data.col(px, tk), "price")
            if m and np.isfinite(m[hsel]):
                perf.append((name(nm), g, m[hsel]))
    if not perf:
        return
    df = pd.DataFrame(perf, columns=["name", "group", "chg"]).sort_values("chg")
    # One bar trace per group (for the legend), sorted by move.
    fig = go.Figure()
    for g in COMMODITIES:
        d = df[df["group"] == g]
        fig.add_trace(go.Bar(x=d["chg"], y=d["name"], orientation="h", name=name(g),
                             marker=dict(color=ui.SERIES[GROUP_SLOT[g]], cornerradius=4),
                             text=[f"{v:+.1f}%" for v in d["chg"]], textposition="outside", cliponaxis=False,
                             hovertemplate="%{y}: %{x:+.2f}%<extra></extra>"))
    ui.style(fig, height=80 + 26 * len(df), hover="closest")
    fig.update_yaxes(categoryorder="array", categoryarray=list(df["name"]))
    fig.update_xaxes(showgrid=True, gridcolor=ui.GRID, ticksuffix="%", zeroline=True, zerolinecolor=ui.AXIS)
    fig.update_layout(margin=dict(l=10, r=60, t=36, b=10), bargap=0.3)
    ui.pad_x(fig, df["chg"])
    ui.chart(fig, key="co_perf")
    ui.note(t(f"Price change over {h(hsel)}, ranked; colour = commodity group.",
              f"Variation de prix sur {h(hsel)}, classée ; couleur = famille de matières premières."))


# Futures curve of the chosen commodity and its calendar spreads.
def _curves():
    sel = st.selectbox(t("Futures curve", "Courbe des futures"), list(FUTURES_CURVES), format_func=name, key="co_curve")
    root, exch, n, ahead, unit = FUTURES_CURVES[sel]
    # Last price of each upcoming monthly contract.
    curve = data.futures_curve(root, exch, n=n, months_ahead=ahead)
    # Fewer than three contracts: Yahoo does not have them right now.
    if len(curve) < 3:
        ui.insight("warn", t(f"Individual {sel} contracts are not available from Yahoo right now (tickers like "
                             f"{root}F27.{exch}).",
                             f"Les contrats individuels « {name(sel)} » ne sont pas disponibles sur Yahoo pour le moment "
                             f"(tickers du type {root}F27.{exch})."))
        return
    c1, c2 = st.columns([1.5, 1])
    # Price by delivery month.
    with c1:
        fig = go.Figure(go.Scatter(x=curve["month"], y=curve["price"], mode="lines+markers",
                                   line=dict(color=ui.ASSET["commo"][1], width=2.4), marker=dict(size=7),
                                   customdata=curve["ticker"], hovertemplate="%{x|%m/%Y} (%{customdata}): %{y:,.2f}<extra></extra>"))
        ui.style(fig, height=320, legend=False, ytitle=unit, hover="closest")
        fig.update_xaxes(tickformat="%m/%y")
        ui.chart(fig, key="co_curve_chart")
        ui.note(t(f"{sel}: last price of each monthly futures contract, by delivery month ({len(curve)} contracts, "
                  f"prices of {fdate(curve['date'].max())}).",
                  f"{name(sel)} : dernier cours de chaque contrat mensuel, par mois de livraison ({len(curve)} contrats, "
                  f"cours du {fdate(curve['date'].max())})."))
    with c2:
        # Calendar spreads M1 − M2, M1 − M3, M1 − M6, M1 − M12, in price and as annualised roll yield.
        p = curve.set_index("month")["price"]
        m1 = p.iloc[0]
        rows = []
        for k in (1, 2, 5, 11):
            if len(p) > k:
                rows.append([f"M1 − M{k + 1}", f"{m1 - p.iloc[k]:+,.2f}", f"{(m1 / p.iloc[k] - 1) * 12 / k * 100:+.1f}%"])
        ui.show(ui.html_table([t("Calendar spread", "Spread calendaire"), t(f"Price ({unit})", f"Prix ({unit})"),
                               t("Roll yield (ann.)", "Rendement de roulement (ann.)")], rows))
        ui.note(t("Positive spread = nearby above deferred (backwardation): a long futures position earns the roll.",
                  "Spread positif = échéance proche au-dessus des suivantes (backwardation) : une position longue gagne "
                  "au roulement."))
        # Backwardation (nearby above later months) or contango, and what it means for a long position.
        back = p.iloc[min(5, len(p) - 1)] < m1
        if back:
            txt = t("Curve in <b>backwardation</b>. Nearby contracts trade <b>above</b> later ones: the market pays for "
                    "immediate supply (tight inventories, convenience yield). Long investors earn a positive roll yield.",
                    "Courbe en <b>backwardation</b>. Les échéances proches cotent <b>au-dessus</b> des suivantes : le "
                    "marché paie pour une livraison immédiate (stocks tendus, rendement d'opportunité). Les investisseurs "
                    "acheteurs gagnent au roulement.")
        else:
            txt = t("Curve in <b>contango</b>. Later contracts trade <b>above</b> the nearby: storage costs and financing "
                    "are priced in, inventories are comfortable. Long investors lose on each roll.",
                    "Courbe en <b>contango</b>. Les échéances lointaines cotent <b>au-dessus</b> de la proche : coûts de "
                    "stockage et de financement intégrés, stocks confortables. Les investisseurs acheteurs perdent à "
                    "chaque roulement.")
        ui.insight("read", txt, title=t("Curve shape", "Forme de la courbe"))


# Macro drivers: gold vs real yields, copper/gold vs the 10Y yield, oil vs the dollar.
def _drivers(px: pd.DataFrame, fr: dict):
    c1, c2 = st.columns(2)
    with c1:
        # Gold price against the US 10Y real yield, daily over two years.
        gold, real = data.col(px, "GC=F"), fr.get("DFII10", pd.Series(dtype=float))
        df = pd.concat([gold.rename("gold"), real.rename("real")], axis=1).dropna().iloc[-504:]
        if len(df) > 30:
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=df["real"], y=df["gold"], mode="markers", name=t("daily, 2 years", "quotidien, 2 ans"),
                                     marker=dict(size=6, color=ui.ASSET["commo"][1], opacity=0.35),
                                     hovertemplate=t("real yield", "taux réel") + " %{x:.2f}% · " + t("gold", "or")
                                     + " %{y:,.0f}<extra></extra>"))
            fig.add_trace(go.Scatter(x=[df["real"].iloc[-1]], y=[df["gold"].iloc[-1]], mode="markers+text",
                                     text=[t("today", "aujourd'hui")], textposition="top center", name=t("today", "aujourd'hui"),
                                     marker=dict(size=12, color=ui.INK, line=dict(color=ui.SURFACE, width=2))))
            ui.style(fig, height=320, xtitle=t("US 10Y real yield (%)", "Taux réel 10 ans US (%)"),
                     ytitle=t("gold ($/oz)", "or ($/oz)"), hover="closest", legend=False)
            ui.chart(fig, key="co_gold")
            # Correlation of daily changes.
            corr = df["gold"].pct_change().corr(df["real"].diff())
            ui.note(t(f"Gold against the US real yield, daily over two years; correlation of daily changes {corr:.2f}.",
                      f"Or contre taux réel américain, données quotidiennes sur deux ans ; corrélation des variations "
                      f"quotidiennes {corr:.2f}."))
            ui.insight("link", t("Gold pays no coupon, so a higher real yield raises the cost of holding it: the classic "
                                 "relation is negative. When gold rises <b>with</b> real yields, other buyers (central "
                                 "banks, geopolitical hedging) dominate.",
                                 "L'or ne verse pas de coupon : un taux réel plus élevé augmente le coût de sa détention, "
                                 "d'où une relation classiquement négative. Quand l'or monte <b>avec</b> les taux réels, "
                                 "d'autres acheteurs dominent (banques centrales, couverture géopolitique)."),
                       title=t("Gold and real rates", "Or et taux réels"))
    with c2:
        # Copper / gold ratio (growth vs fear) next to the US 10Y yield, each in its own panel.
        cu, au, ten = data.col(px, "HG=F"), data.col(px, "GC=F"), fr.get("DGS10", pd.Series(dtype=float))
        ratio = (cu / au * 1000).dropna()
        a, b = t("Copper / gold ratio (×1000)", "Ratio cuivre / or (×1000)"), t("US 10Y yield (%)", "Taux 10 ans US (%)")
        df = pd.concat([ratio.rename(a), ten.rename(b)], axis=1).dropna()
        if len(df) > 30:
            fig = ui.small_multiples({a: df[a], b: df[b]}, colours={a: ui.ASSET["commo"][1], b: ui.ASSET["rates"][1]},
                                     cols=1, height_per_row=150)
            ui.chart(fig, key="co_cugold")
            corr = df[a].pct_change().corr(df[b].diff())
            ui.note(t(f"Copper/gold ratio (growth vs fear) and the US 10Y yield, one panel each; correlation of daily "
                      f"changes {corr:.2f}.",
                      f"Ratio cuivre/or (croissance contre peur) et taux 10 ans US, un graphique chacun ; corrélation des "
                      f"variations quotidiennes {corr:.2f}."))
            ui.insight("link", t("Copper rises with global growth, gold with fear: their ratio tracks growth expectations "
                                 "and tends to move with long-term yields.",
                                 "Le cuivre monte avec la croissance mondiale, l'or avec la peur : leur ratio suit les "
                                 "anticipations de croissance et évolue souvent avec les taux longs."),
                       title=t("Copper/gold and yields", "Cuivre/or et taux"))
    # Brent vs the dollar index: 6-month rolling correlation of daily returns.
    oil, dxy = data.col(px, "BZ=F"), data.col(px, "DX-Y.NYB")
    if len(oil) > 130 and len(dxy) > 130:
        r = pd.concat([np.log(oil).diff(), np.log(dxy).diff()], axis=1).dropna()
        roll = r.iloc[:, 0].rolling(126).corr(r.iloc[:, 1]).dropna()
        if len(roll):
            ui.insight("read", t(f"Brent vs the dollar index, 6-month correlation of daily returns: <b>{roll.iloc[-1]:+.2f}</b>. "
                                 "Commodities are priced in USD, so a stronger dollar usually weighs on them (negative "
                                 "correlation); a positive reading means a supply shock is driving both.",
                                 "Brent contre indice dollar, corrélation des rendements quotidiens sur 6 mois : "
                                 f"<b>{roll.iloc[-1]:+.2f}</b>. Les matières premières étant cotées en dollars, un dollar fort "
                                 "pèse généralement sur elles (corrélation négative) ; une valeur positive signale un choc "
                                 "d'offre qui pousse les deux."),
                       title=t("Oil and the dollar", "Pétrole et dollar"))


# Draw the Commodities page.
def render():
    # Every commodity future plus the dollar index; real and nominal 10Y yields.
    tickers = tuple(tk for items in COMMODITIES.values() for _, tk, _ in items) + ("DX-Y.NYB",)
    with st.spinner(t("Loading commodity data…", "Chargement des données de matières premières…")):
        px = data.prices(tickers, "2y")
        fr = data.fred(("DFII10", "DGS10"), start="2023-01-01")
    ui.page_header(t("Commodities", "Matières premières"),
                   t("Energy, metals and agriculture: prices and performance, the shape of futures curves (what it costs or "
                     "pays to roll), and the macro forces behind them.",
                     "Énergie, métaux et agriculture : prix et performances, forme des courbes de futures (ce que coûte ou "
                     "rapporte le roulement) et forces macroéconomiques à l'œuvre."), "commo",
                   (t("Prices to ", "Cours au ") + fdate(px.index[-1])) if not px.empty else None)
    # No prices: say so and stop.
    if px.empty:
        ui.insight("warn", t("Yahoo Finance prices unavailable right now.", "Cours Yahoo Finance indisponibles pour le moment."))
        return
    # Sections: prices and performance, futures curves, macro drivers, drivers table.
    ui.section(t("Prices and performance", "Prix et performances"))
    _table(px)
    _performance(px)
    ui.section(t("Futures curves and calendar spreads", "Courbes de futures et spreads calendaires"),
               t("Each delivery month trades at its own price: the slope tells you about inventories and roll returns.",
                 "Chaque mois de livraison a son propre prix : la pente renseigne sur les stocks et le rendement du roulement."))
    _curves()
    ui.section(t("Macro drivers", "Moteurs macroéconomiques"),
               t("What moves each commodity, with the relations measured on recent data.",
                 "Ce qui fait bouger chaque matière première, avec les relations mesurées sur les données récentes."))
    _drivers(px, fr)
    ui.show(ui.html_table([t("Commodity", "Matière première"), t("Main drivers", "Principaux moteurs")],
                          [[f"<b>{L(a)}</b>", ui.esc(L(b))] for a, b in DRIVERS], wrap_cols=(1,)))
    ui.source(t("Yahoo Finance (front-month futures from NYMEX, ICE, COMEX, CBOT; individual contracts) · FRED (TIPS real "
                "yield, 10Y Treasury).",
                "Yahoo Finance (futures de première échéance NYMEX, ICE, COMEX, CBOT ; contrats individuels) · FRED (taux "
                "réel des TIPS, Treasury 10 ans)."))
