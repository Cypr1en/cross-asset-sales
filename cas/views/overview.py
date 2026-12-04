"""Overview: where every asset class stands, what moved most, and how the moves connect."""

# NumPy / pandas for the numbers, Plotly for charts, Streamlit for the page.
import numpy as np
import pandas as pd  # tables indexed by date
import plotly.graph_objects as go  # charts
import streamlit as st  # page layout and widgets
from plotly.subplots import make_subplots  # several panels in one figure

# Analytics (curve regime, betas), data loaders, design system, language helpers, instrument lists.
from cas import analytics as an
from cas import data, ui  # loaders and design system
from cas.i18n import L, fdate, h, is_fr, t  # English / French helpers
from cas.universe import OVERVIEW, name  # the overview catalogue, French names

# Markets the user can shock in the 'if X moves' tool: catalogue label, unit, default shock, display name.
DRIVERS = {  # key: (catalogue label, kind, default shock, unit, display name)
    "ust10": ("US 10Y", "rate", 25.0, "bp", ("US 10Y Treasury yield", "Taux 10 ans US")),
    "ust2": ("US 2Y", "rate", 25.0, "bp", ("US 2Y Treasury yield", "Taux 2 ans US")),
    "dxy": ("Dollar index (DXY)", "price", 2.0, "%", ("Dollar index (DXY)", "Indice dollar (DXY)")),
    "brent": ("Brent", "price", 10.0, "%", ("Brent crude", "Pétrole Brent")),
    "vix": ("VIX (S&P 500)", "level", 5.0, "pts", ("VIX", "VIX")),
    "hy": ("US HY spread (OAS)", "rate", 50.0, "bp", ("US high-yield spread", "Spread high yield US")),
    "spx": ("S&P 500", "price", -5.0, "%", ("S&P 500", "S&P 500")),
}
# Markets whose reaction is estimated.
TARGETS = ["S&P 500", "Nasdaq Composite", "Euro Stoxx 50", "Nikkei 225", "US 2Y", "US 10Y",
           "US HY spread (OAS)", "Dollar index (DXY)", "EUR/USD", "USD/JPY", "Gold", "Brent", "Copper",
           "VIX (S&P 500)"]
# Markets of the correlation matrix.
CORR_SET = ["S&P 500", "Euro Stoxx 50", "US 10Y", "US HY spread (OAS)", "Dollar index (DXY)", "USD/JPY",
            "Gold", "Brent", "Copper", "VIX (S&P 500)"]
# Unit shown after a move: % for prices, bp for yields and spreads, points for levels.
UNIT = {"price": "%", "rate": " bp", "level": " pts"}


# Every instrument of the overview catalogue, all groups together.
def _entries():
    return [e for rows in OVERVIEW.values() for e in rows]


# How an instrument's move is measured (price, rate or level).
def _kind(label: str) -> str:
    return next(e[4] for e in _entries() if e[0] == label)


# One KPI tile: last value, 1-day change, 1W and YTD moves, 3-month sparkline.
def _card(e, s: pd.Series) -> str:
    label, _, _, asset, kind, unit = e
    # All moves of this series (1D ... 1Y and z-scores).
    m = data.moves(s, kind)
    # No data: an 'n/a' tile, never an invented number.
    if not m:
        return ui.kpi(name(label), "n/a", None, sub=t("no data", "pas de donnée"), asset=asset)
    # Change shown in the pill: % for prices (as a fraction), bp or points otherwise.
    dkind = {"price": "pct", "rate": "bp", "level": "pts"}[kind]
    d1 = m["1D"] / 100 if kind == "price" else m["1D"]  # pill value: fraction for prices, bp or points otherwise
    sub = (f"{h('1W')} {data.fmt_move(m['1W'], kind)} · YTD {data.fmt_move(m['YTD'], kind)}"  # 1W and YTD moves, then the date of the last value
           f"<br>{fdate(m['date'])}")
    # Yields shown in %, other levels with their usual decimals.
    value = ui.fmt_rate(m["last"]) if kind == "rate" else ui.fmt_level(m["last"])
    return ui.kpi(name(label), value, d1, dkind, sub=sub, asset=asset, spark=s,  # tile with sparkline; unit shown except for yields
                  unit=f" {unit}" if unit and kind != "rate" else "")


# Automatic morning read: four rules applied to the weekly moves.
def _market_read(m: dict) -> list[str]:
    """Rule-based summary; each bullet states the data it rests on."""
    out = []  # bullets of the read
    # Rule 1: risk tone = equities up, VIX down, high-yield spreads tighter (one point each).
    spx, vix, hy = m.get("S&P 500", {}), m.get("VIX (S&P 500)", {}), m.get("US HY spread (OAS)", {})
    if spx and vix:  # both available
        score = (np.sign(spx.get("1W", 0) or 0) - np.sign(vix.get("1W", 0) or 0)
                 - np.sign((hy or {}).get("1W", 0) or 0))
        tone = (t("risk-on", "appétit pour le risque") if score >= 2 else  # +2 or more: risk-on; −2 or less: risk-off; else mixed
                t("risk-off", "aversion au risque") if score <= -2 else t("mixed", "mitigé"))
        out.append(t(f"<b>Risk tone over the week: {tone}.</b> ", f"<b>Ton de la semaine : {tone}.</b> ")  # bullet with the three weekly moves
                   + f"S&P 500 {data.fmt_move(spx.get('1W'), 'price')}, VIX {data.fmt_move(vix.get('1W'), 'level')} pts, "
                   + t("US high-yield spread", "spread high yield US") + f" {data.fmt_move((hy or {}).get('1W'), 'rate')}.")
    # Rule 2: US curve regime from the weekly change of the 2Y and 10Y yields.
    two, ten = m.get("US 2Y", {}), m.get("US 10Y", {})
    if two and ten and np.isfinite(two.get("1W", np.nan)) and np.isfinite(ten.get("1W", np.nan)):  # both weekly moves available
        reg = an.curve_regime(two["1W"], ten["1W"])
        out.append(t("<b>US curve: ", "<b>Courbe US : ") + L(an.REGIME_NAMES[reg]) + "</b> ("  # regime name, the two moves, and what the regime usually means
                   + t("2Y", "2 ans") + f" {data.fmt_move(two['1W'], 'rate')}, " + t("10Y", "10 ans")
                   + f" {data.fmt_move(ten['1W'], 'rate')} " + t("over 1W", "sur 1 semaine") + "). "
                   + L(an.REGIMES[reg]))
    # Rule 3: dollar, Brent and gold over the week.
    dxy, brent, gold = m.get("Dollar index (DXY)", {}), m.get("Brent", {}), m.get("Gold", {})
    if dxy:  # dollar available
        out.append(t("<b>Dollar</b> ", "<b>Dollar</b> ") + data.fmt_move(dxy.get("1W"), "price")
                   + t(" on the week; <b>Brent</b> ", " sur la semaine ; <b>Brent</b> ")
                   + data.fmt_move(brent.get("1W"), "price") + t(", <b>gold</b> ", ", <b>or</b> ")
                   + data.fmt_move(gold.get("1W"), "price") + ".")
    # Rule 4: the biggest move relative to its own volatility (largest |z-score|).
    zs = [(k, v.get("z1W")) for k, v in m.items() if v and np.isfinite(v.get("z1W", np.nan))]
    if zs:  # at least one z-score
        k, z = max(zs, key=lambda kv: abs(kv[1]))
        out.append(t(f"<b>Biggest move vs its own volatility this week: {name(k)}</b> ",  # name, move and size in typical weekly moves
                     f"<b>Plus grand mouvement de la semaine au regard de sa volatilité : {name(k)}</b> ")
                   + f"({data.fmt_move(m[k]['1W'], _kind(k))}, "
                   + t(f"{z:+.1f} typical weekly moves).", f"{z:+.1f} mouvements hebdomadaires typiques)."))
    return out  # list of HTML bullets


# Heatmap table: one row per instrument, one column per horizon.
def _heatmap(m: dict, mode: str) -> str:
    cols = ["1D", "1W", "1M", "3M", "YTD", "1Y"]
    rows, groups = [], {}  # table rows; row index → group title
    # For each asset-class group (with a group header row)...
    for group, entries in OVERVIEW.items():
        groups[len(rows)] = name(group)
        # ...for each instrument: name, last value, then one coloured cell per horizon.
        for e in entries:
            label, kind = e[0], e[4]
            mv = m.get(label) or {}  # moves of this instrument
            cells = [f'<span class="nm">{ui.esc(name(label))}</span>',  # name and last value
                     ui.fmt_rate(mv.get("last")) if kind == "rate" else ui.fmt_level(mv.get("last"))]
            for c in cols:
                # Colour by z-score, or (raw mode) by the move divided by a fixed typical move per unit.
                x, z = mv.get(c, np.nan), mv.get("z" + c, np.nan)
                if mode == "raw":  # raw mode: fixed typical move (2 % / 15 bp / 3 pts per week), scaled by √time
                    scale = {"price": 2.0, "rate": 15.0, "level": 3.0}[kind] * np.sqrt(
                        {"1D": 1, "1W": 5, "1M": 21, "3M": 63, "YTD": 200, "1Y": 252}[c] / 5)
                    z = x / scale if np.isfinite(x) else np.nan  # move in those fixed units
                # Cell background and tooltip.
                bg = ui.heat_colours(z)
                tip = "n/a" if not np.isfinite(z) else t(f"{z:+.1f} typical moves", f"{z:+.1f} mouvements typiques")  # tooltip text
                cells.append(f'<span style="display:block;margin:-.42rem -.65rem;padding:.42rem .65rem;'  # coloured cell with the move
                             f'background:{bg};color:{ui.text_on(bg)}" title="{tip}">{data.fmt_move(x, kind)}</span>')
            rows.append(cells)  # add the row
    return ui.html_table([t("Instrument", "Instrument"), t("Last", "Dernier")] + [h(c) for c in cols], rows,  # table HTML with group rows
                         groups=groups)


# 'If X moves, what happens to Y': betas of daily moves, scaled by the chosen shock.
def _sensitivity(series: dict):
    # Three inputs: which market moves, by how much, and over which history the betas are estimated.
    c1, c2, c3 = st.columns([1.3, 1, 1])
    dkey = c1.selectbox(t("If this moves…", "Si ce marché bouge…"), list(DRIVERS),  # market that moves
                        format_func=lambda k: L(DRIVERS[k][4]), key="ov_driver")
    dlabel, dkind, dshock, dunit, dname = DRIVERS[dkey]  # its settings
    dunit_txt = {"bp": t("bp", "pb"), "%": "%", "pts": "pts"}[dunit]  # unit in the current language
    shock = c2.number_input(t(f"…by ({dunit_txt})", f"…de ({dunit_txt})"), value=dshock,  # size of the shock
                            step=abs(dshock) / 5 if dshock else 1.0, key=f"ov_shock_{dkey}")
    wins = {"1y": (250, ("1 year", "1 an")), "6m": (126, ("6 months", "6 mois")), "3m": (63, ("3 months", "3 mois"))}  # estimation windows in trading days
    wkey = c3.selectbox(t("Estimated on", "Estimé sur"), list(wins), format_func=lambda k: L(wins[k][1]), key="ov_win")  # window chosen
    win, wlabel = wins[wkey][0], L(wins[wkey][1])  # its length and label
    # Daily moves of the driver and of every target, in their own units.
    kinds = {e[0]: e[4] for e in _entries()}
    x = data.daily_moves(series[dlabel], dkind)  # driver's daily moves
    ys = pd.DataFrame({tg: data.daily_moves(series[tg], kinds[tg]) for tg in TARGETS  # targets' daily moves (the driver excluded)
                       if tg != dlabel and not series[tg].empty})
    # Not enough data: say so.
    if x.dropna().empty or ys.empty:
        ui.insight("warn", t("Not enough data to estimate the sensitivities.",
                             "Pas assez de données pour estimer les sensibilités."))
        return  # stop
    # Beta, correlation and R² of each target against the driver.
    b = an.betas(x, ys, window=win).dropna()
    if b.empty:  # no overlapping data
        ui.insight("warn", t("Not enough overlapping data.", "Pas assez de données communes."))
        return  # stop
    # Expected move = beta × shock.
    b["impact"] = b["beta"] * shock
    unit = {k: UNIT[kinds[k]] for k in b.index}  # unit of each target
    # One panel per unit (prices in %, yields and spreads in bp, levels in points): never mixed scales.
    groups = [(u, L(tt)) for u, tt in (("%", ("Prices · % move", "Prix · variation en %")),
                                         (" bp", ("Yields & spreads · bp", "Taux et spreads · pb")),
                                         (" pts", ("Volatility · points", "Volatilité · points")))
              if (b.index.map(unit) == u).any()]
    counts = [int((b.index.map(unit) == u).sum()) for u, _ in groups]  # number of bars per panel (sets the panel heights)
    fig = make_subplots(rows=len(groups), cols=1, row_heights=counts, vertical_spacing=0.09,  # one panel per unit
                        subplot_titles=[tt for _, tt in groups])
    # Horizontal bars sorted by size of the impact, coloured up / down.
    for i, (u, _) in enumerate(groups, start=1):
        g = b[b.index.map(unit) == u]
        g = g.reindex(g["impact"].abs().sort_values(ascending=True).index)  # sorted by size of impact
        fig.add_trace(go.Bar(  # bars with impact label and correlation in the tooltip
            x=g["impact"], y=[name(k) for k in g.index], orientation="h",
            marker=dict(color=ui.bar_colours(g["impact"]), cornerradius=4), customdata=g[["corr"]].to_numpy(),
            text=[f"{v:+.2f}{u}" if u == "%" else f"{v:+.1f}{u}" for v in g["impact"]],
            textposition="outside", cliponaxis=False,
            hovertemplate="%{y}: %{text}<br>" + t("correlation", "corrélation") + " %{customdata[0]:.2f}<extra></extra>"),
            row=i, col=1)
        ui.pad_x(fig, g["impact"], row=i, col=1)  # labels never cut
    # Chart style, then the chart and its reading.
    ui.style(fig, height=110 + 34 * sum(counts) + 40 * len(groups), legend=False, hover="closest")
    fig.update_xaxes(showgrid=True, gridcolor=ui.GRID, zeroline=True, zerolinecolor=ui.AXIS)  # grid and zero line
    fig.update_annotations(font=dict(size=12, color=ui.INK), x=0, xanchor="left")  # panel titles on the left
    fig.update_layout(margin=dict(l=10, r=70, t=30, b=10), bargap=0.35)  # margins and bar spacing
    ui.chart(fig, key="ov_sens")  # draw it
    ui.note(t(f"Average same-day move of each asset when <b>{ui.esc(L(dname))}</b> moves by {shock:+g} {dunit}, "  # method and time-zone caveat
              f"from a regression of daily moves over the last {wlabel} (beta × shock); blue = rises, red = falls. "
              "European and Asian markets close before New York, so their same-day link to US moves is understated.",
              f"Variation moyenne le même jour de chaque actif quand <b>{ui.esc(L(dname))}</b> bouge de {shock:+g} "
              f"{dunit_txt}, estimée par régression des variations quotidiennes sur {wlabel} (bêta × choc) ; "
              "bleu = hausse, rouge = baisse. Les marchés européens et asiatiques ferment avant New York : leur lien "
              "le même jour avec les mouvements américains est sous-estimé."))
    # The four tightest links (highest |correlation|) for the text box.
    top = b.reindex(b["corr"].abs().sort_values(ascending=False).index).head(4)
    strong = int((b["corr"].abs() >= 0.4).sum())  # number of links with |correlation| ≥ 0.4
    items = ", ".join(f"<b>{ui.esc(name(k))} {v:+.2f}{unit[k]}</b>" if unit[k] == "%" else  # the four links in words
                      f"<b>{ui.esc(name(k))} {v:+.1f}{unit[k]}</b>" for k, v in top["impact"].items())
    ui.insight("link", t(f"Tightest links over the last {wlabel}: a {shock:+g} {dunit} move in {ui.esc(L(dname))} came "  # reading of the links
                         f"with {items}. "
                         + (f"{strong} of {len(b)} links have a correlation above 0.4; " if strong else
                            f"None of the {len(b)} links has a correlation above 0.4; ")
                         + "weaker links are tendencies, not forecasts.",
                         f"Liens les plus étroits sur {wlabel} : un mouvement de {shock:+g} {dunit_txt} sur "
                         f"{ui.esc(L(dname))} s'est accompagné de {items}. "
                         + (f"{strong} liens sur {len(b)} ont une corrélation supérieure à 0,4 ; " if strong else
                            f"Aucun des {len(b)} liens n'a une corrélation supérieure à 0,4 ; ")
                         + "les liens plus faibles sont des tendances, pas des prévisions."))


# Correlation matrix of daily moves, and the stock–bond correlation through time.
def _correlations(series: dict):
    kinds = {e[0]: e[4] for e in _entries()}
    # Daily moves of the correlation set (each in its own unit).
    dm = pd.DataFrame({k: data.daily_moves(series[k], kinds[k]) for k in CORR_SET if not series[k].empty})
    if dm.shape[1] < 3:  # too few series
        return
    c1, c2 = st.columns([2.2, 1])  # matrix left, stock–bond right
    with c1:
        # Last 3 months of daily moves → correlation matrix heatmap (−1 red, +1 blue).
        corr = dm.dropna(how="all").iloc[-63:].corr()
        labels = [name(k) for k in corr.columns]  # names in the current language
        fig = go.Figure(go.Heatmap(z=corr.values, x=labels, y=labels, zmin=-1, zmax=1, colorscale=ui.DIVERGING,  # matrix with values printed
                                   text=np.round(corr.values, 2), texttemplate="%{text:.2f}", textfont=dict(size=11),
                                   hovertemplate="%{y} / %{x} : %{z:.2f}<extra></extra>" if is_fr() else
                                   "%{y} vs %{x}: %{z:.2f}<extra></extra>", colorbar=dict(thickness=10, len=0.8)))
        ui.style(fig, height=440, legend=False, hover="closest")  # common style
        fig.update_yaxes(autorange="reversed", showgrid=False)  # first asset at the top
        fig.update_xaxes(tickangle=-35)  # slanted labels
        ui.chart(fig, key="ov_corr")  # draw it
        ui.note(t("Correlation of daily moves over the last 3 months (prices in %, yields and spreads in bp, VIX in "  # how to read it
                  "points): blue = move together, red = move in opposite directions.",
                  "Corrélation des variations quotidiennes sur 3 mois (prix en %, taux et spreads en pb, VIX en "
                  "points) : bleu = évoluent ensemble, rouge = évoluent en sens inverse."))
    with c2:
        # S&P 500 vs US 10Y: 6-month rolling correlation of daily moves.
        if "S&P 500" in dm and "US 10Y" in dm:
            pair = dm[["S&P 500", "US 10Y"]].dropna()
            roll = pair["S&P 500"].rolling(126).corr(pair["US 10Y"]).dropna()  # 126 trading days ≈ 6 months
            fig = go.Figure(go.Scatter(x=roll.index, y=roll.values, mode="lines",  # line chart
                                       line=dict(color=ui.ASSET["rates"][1], width=2),
                                       hovertemplate="%{x|%d %b %Y}: %{y:.2f}<extra></extra>"))
            fig.add_hline(y=0, line_color=ui.AXIS, line_width=1)  # zero line
            ui.style(fig, height=250, legend=False, hover="closest")  # common style
            fig.update_layout(title=dict(text=t("S&P 500 vs US 10Y yield, 6M rolling correlation",  # title and margins
                                                "S&P 500 et taux 10 ans US, corrélation glissante 6 mois"),
                                         font=dict(size=12, color=ui.INK), x=0, y=0.98),
                              margin=dict(l=10, r=10, t=34, b=10))
            ui.chart(fig, key="ov_stockbond")  # draw it
            # Explain the current sign: growth-driven market (positive) or inflation / rates-driven (negative).
            cur = roll.iloc[-1] if len(roll) else np.nan
            if np.isfinite(cur):  # a value exists
                if cur >= 0:
                    msg = t("Positive: equities and yields move together (a <b>growth-driven</b> market). When stocks "  # positive correlation reading
                            "drop, yields drop and bond prices rise: Treasuries hedge equities.",
                            "Positive : actions et taux évoluent ensemble (marché <b>guidé par la croissance</b>). "
                            "Quand les actions baissent, les taux baissent et les obligations montent : les "
                            "Treasuries couvrent les actions.")
                else:
                    msg = t("Negative: equities fall when yields rise, the signature of an <b>inflation / rates-driven</b> "  # negative correlation reading
                            "market. Stocks and bonds lose together: bonds stop hedging.",
                            "Négative : les actions baissent quand les taux montent, signature d'un marché <b>guidé par "
                            "l'inflation et les taux</b>. Actions et obligations perdent ensemble : les obligations "
                            "ne couvrent plus.")
                ui.insight("read", t(f"Current value {cur:+.2f}. ", f"Valeur actuelle {cur:+.2f}. ") + msg,  # current value and its reading
                           title=t("Stock–bond correlation", "Corrélation actions–obligations"))


# Draw the Overview page.
def render():
    entries = _entries()
    # Download every instrument of the catalogue and compute its moves.
    series = data.load_catalog(entries)
    m = {e[0]: data.moves(series[e[0]], e[4]) for e in entries}  # moves of every instrument
    # Latest data date across all instruments.
    asof = max((v["date"] for v in m.values() if v), default=None)
    ui.page_header(t("Cross-asset overview", "Vue d'ensemble multi-actifs"),  # title, purpose, latest data date
                   t("Where each market stands, what moved the most, and how the moves are connected. Each figure "
                     "carries its own date: sources close at different times.",
                     "Où en est chaque marché, ce qui a le plus bougé et comment ces mouvements sont liés. Chaque "
                     "chiffre porte sa propre date : les sources ne clôturent pas à la même heure."),
                   "cross", (t("Latest data point: ", "Dernière donnée : ") + fdate(asof)) if asof is not None else None)
    # Morning read box.
    bullets = _market_read(m)
    if bullets:  # at least one rule applied
        ui.insight("signal", "<ul>" + "".join(f"<li>{b}</li>" for b in bullets) + "</ul>",
                   title=t("Today's market read (automatic, rule-based)", "Lecture du marché (automatique, par règles)"),
                   accent=ui.ASSET["cross"][1])
    # KPI tiles, one section per asset class.
    for group, rows in OVERVIEW.items():
        ui.section(name(group))
        ui.kpi_grid([_card(e, series[e[0]]) for e in rows])  # tiles of this group
    ui.note(t("Big number = last close (yields and spreads in %); pill = change on the previous close (% for prices, "  # how to read a tile
              "bp for yields and spreads, points for volatility indices); line = last 3 months.",
              "Grand chiffre = dernière clôture (taux et spreads en %) ; pastille = variation sur la veille (% pour "
              "les prix, pb pour les taux et spreads, points pour les indices de volatilité) ; courbe = 3 derniers mois."))

    # Heatmap section, with the colour-mode switch.
    ui.section(t("What moved, and how unusual was it?", "Ce qui a bougé, et à quel point c'est inhabituel"),
               t("Each cell shows the change; its colour measures that change in <b>typical moves</b> (change ÷ the "
                 "asset's own daily volatility scaled to the window), so a 10 bp move in yields and a 2 % move in oil "
                 "can be compared.",
                 "Chaque case donne la variation ; sa couleur la mesure en <b>mouvements typiques</b> (variation ÷ "
                 "volatilité quotidienne propre à l'actif, ajustée à la période), pour comparer 10 pb sur un taux et "
                 "2 % sur le pétrole."))
    modes = {"z": ("Typical moves (z-score)", "Mouvements typiques (z-score)"), "raw": ("Raw change", "Variation brute")}  # the two colour modes
    mode = st.segmented_control(t("Colour by", "Couleur selon"), list(modes), format_func=lambda k: L(modes[k]),  # mode chosen (z-score by default)
                                default="z", key="ov_mode") or "z"
    ui.show(_heatmap(m, mode))  # the heatmap table
    ui.note(t("Blue = up, red = down; the darker the cell, the more unusual the move (full colour ≈ 2.5 typical "  # how to read it
              "moves). Hover a cell for its z-score.",
              "Bleu = hausse, rouge = baisse ; plus la case est foncée, plus le mouvement est inhabituel (couleur "
              "pleine ≈ 2,5 mouvements typiques). Survolez une case pour voir son z-score."))

    # Sensitivity section.
    ui.section(t("If one market moves, what happens to the others?", "Si un marché bouge, que font les autres ?"),
               t("Historical sensitivities estimated from daily data: the cross-asset links a salesperson is asked "
                 "about after every big move.",
                 "Sensibilités historiques estimées sur données quotidiennes : les liens entre classes d'actifs sur "
                 "lesquels un vendeur est interrogé après chaque grand mouvement."))
    _sensitivity(series)  # inputs, chart and reading
    # Correlations section, then the sources.
    ui.section(t("Correlations", "Corrélations"),
               t("Which assets currently move together, and whether bonds still hedge equities.",
                 "Quels actifs évoluent ensemble en ce moment, et si les obligations couvrent encore les actions."))
    _correlations(series)  # matrix and stock–bond correlation
    ui.source(t("Yahoo Finance (indices, FX, futures, volatility indices) · FRED (Treasury yields, ICE BofA spreads) · "  # sources
                "ECB (euro AAA curve) · Bank of England (gilt curve).",
                "Yahoo Finance (indices, change, futures, indices de volatilité) · FRED (taux des Treasuries, spreads "
                "ICE BofA) · BCE (courbe AAA de la zone euro) · Banque d'Angleterre (courbe des gilts)."))
