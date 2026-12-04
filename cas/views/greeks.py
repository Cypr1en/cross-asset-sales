"""Greeks & options: Black-Scholes Greeks you can move, scenario P&L, and the real S&P 500
volatility surface (smile, skew, term structure, implied vs realised)."""

# NumPy / pandas, Plotly and Streamlit.
import numpy as np
import pandas as pd  # tables
import plotly.graph_objects as go  # charts
import streamlit as st  # page layout and widgets
from plotly.subplots import make_subplots  # 2 × 2 grid of panels

# Black-Scholes (analytics), loaders, design system, language helpers.
from cas import analytics as an
from cas import data, ui  # loaders and design system
from cas.i18n import L, fdate, t  # English / French helpers, dates

# Plain-language meaning of each Greek (bilingual).
GREEK_TEXT = {
    "delta": ("change in option price for a 1-point move in the underlying (≈ hedge ratio, ≈ probability ITM for a call)",
              "variation du prix de l'option pour un mouvement de 1 point du sous-jacent (≈ ratio de couverture, "
              "≈ probabilité de finir dans la monnaie pour un call)"),
    "gamma": ("change in delta for a 1-point move: how fast the hedge must be adjusted; highest at the money near expiry",
              "variation du delta pour un mouvement de 1 point : vitesse à laquelle la couverture doit être ajustée ; "
              "maximal à la monnaie près de l'échéance"),
    "vega": ("change in price for +1 vol point; highest at the money and for long maturities",
             "variation du prix pour +1 point de volatilité ; maximal à la monnaie et pour les maturités longues"),
    "theta": ("change in price after one calendar day, all else equal: the cost of holding optionality",
              "variation du prix après un jour calendaire, toutes choses égales par ailleurs : le coût de détention "
              "de l'optionalité"),
    "rho": ("change in price for +1 % in interest rates; calls gain (forward rises), puts lose",
            "variation du prix pour +1 % de taux d'intérêt ; les calls gagnent (le forward monte), les puts perdent"),
}


# '1 day' / '30 days' in the current language.
def _days(n) -> str:
    return t(f"{n} day" + ("s" if n != 1 else ""), f"{n} jour" + ("s" if n > 1 else ""))


# Option inputs: call or put, spot, strike, days, implied vol, rate; defaults from live S&P 500, VIX and 3M bill.
def _setup(px: pd.DataFrame, fr: dict) -> dict:
    spot_live = data.last(data.col(px, "^GSPC"))
    vix = data.last(data.col(px, "^VIX"))  # latest VIX (default implied vol)
    r_live = data.last(fr.get("DGS3MO"))  # latest 3M T-bill (default rate)
    c = st.columns(6)  # six inputs side by side
    kind = c[0].segmented_control(t("Option", "Option"), ["call", "put"], default="call", key="gk_kind") or "call"  # call or put
    S = c[1].number_input(t("Spot (S&P 500)", "Spot (S&P 500)"), 100.0, 20000.0, float(round(spot_live)) if np.isfinite(spot_live) else 6000.0,  # spot, the S&P 500 by default
                          10.0, key="gk_S")
    k_pct = c[2].slider(t("Strike (% of spot)", "Strike (% du spot)"), 70, 130, 100, 1, key="gk_K")  # strike in % of spot
    days = c[3].slider(t("Days to expiry", "Jours jusqu'à l'échéance"), 1, 730, 90, 1, key="gk_T")  # days to expiry
    vol = c[4].number_input(t("Implied vol (%)", "Vol implicite (%)"), 1.0, 150.0,  # implied vol, the VIX by default
                            float(round(vix, 1)) if np.isfinite(vix) else 18.0, 0.5, key="gk_vol",
                            help=t("Default: VIX", "Par défaut : VIX"))
    r = c[5].number_input(t("Rate (%)", "Taux (%)"), -1.0, 15.0, float(round(r_live, 2)) if np.isfinite(r_live) else 4.0,  # rate, the 3M bill by default
                          0.05, key="gk_r", help=t("Default: US 3-month Treasury bill", "Par défaut : bon du Trésor US à 3 mois"))
    # All inputs in one dict (strike in points, time in years, vol and rate as decimals, dividend yield q).
    return dict(kind=kind, S=S, K=S * k_pct / 100, T=days / 365, days=days, vol=vol / 100, r=r / 100, q=0.013)


# Price and Greeks tiles, with dollar amounts on 1 million of notional.
def _cards(p: dict):
    # Black-Scholes price and Greeks of the option.
    g = an.bs_greeks(p["S"], p["K"], p["T"], p["r"], p["q"], p["vol"], p["kind"])
    # Number of index units in 1 million dollars of notional.
    notional = 1_000_000
    units = notional / p["S"]  # index units in 1 m$
    # Dollar amount per 1 million of notional.
    def usd(x, per):
        return t(f"${x:,.0f} per $1m {per[0]}", f"{x:,.0f} $ pour 1 M$ {per[1]}")

    cards = [ui.kpi(t("Price", "Prix"), f"{float(g['price']):,.2f}",  # price, delta, gamma, vega, theta, rho tiles
                    sub=t(f"{float(g['price']) / p['S'] * 100:.2f}% of spot", f"{float(g['price']) / p['S'] * 100:.2f}% du spot"),
                    asset="deriv"),
             ui.kpi("Delta", f"{float(g['delta']):+.3f}",
                    sub=t(f"cash delta ${float(g['delta']) * notional:,.0f} per $1m",
                          f"delta cash {float(g['delta']) * notional:,.0f} $ pour 1 M$"),
                    asset="deriv", title=L(GREEK_TEXT["delta"])),
             ui.kpi("Gamma", f"{float(g['gamma']):.5f}",
                    sub=t(f"Δ delta for a 1 % move: {float(g['gamma']) * p['S'] * 0.01:+.3f}",
                          f"Δ delta pour un mouvement de 1 % : {float(g['gamma']) * p['S'] * 0.01:+.3f}"), asset="deriv",
                    title=L(GREEK_TEXT["gamma"])),
             ui.kpi("Vega", f"{float(g['vega']):,.2f}", sub=usd(float(g['vega']) * units, ("per vol pt", "par point de vol")),
                    asset="deriv", title=L(GREEK_TEXT["vega"])),
             ui.kpi("Theta", f"{float(g['theta']):,.2f}", sub=usd(float(g['theta']) * units, ("per day", "par jour")),
                    asset="deriv", title=L(GREEK_TEXT["theta"])),
             ui.kpi("Rho", f"{float(g['rho']):,.2f}", sub=usd(float(g['rho']) * units, ("per 1 %", "pour 1 %")),
                    asset="deriv", title=L(GREEK_TEXT["rho"]))]
    ui.kpi_grid(cards, min_width=160)  # show them
    ui.note(t("Black-Scholes values for one option on one unit of the index (dividend yield 1.3 %); $ figures scale "  # units of each figure
              "the position to $1 m of underlying. Hover a card for the definition.",
              "Valeurs Black-Scholes pour une option sur une unité de l'indice (rendement du dividende 1.3 %) ; les "
              "montants en $ ramènent la position à 1 M$ de sous-jacent. Survolez une carte pour la définition."))
    # Table of what each Greek measures, in an expander.
    rows = [[f"<b>{k.capitalize()}</b>", ui.esc(L(v))] for k, v in GREEK_TEXT.items()]
    with st.expander(t("What each Greek measures", "Ce que mesure chaque grecque")):  # collapsible table
        ui.show(ui.html_table([t("Greek", "Grecque"), t("Meaning", "Signification")], rows, wrap_cols=(1,)))


# Price, delta, gamma, vega against the spot for three maturities, plus the payoff at expiry.
def _profiles(p: dict):
    S0, K = p["S"], p["K"]
    # Spot grid from −30 % to +30 %.
    spots = np.linspace(S0 * 0.7, S0 * 1.3, 241)
    # Three maturities (chosen, a quarter of it, 1 day), without duplicates.
    mats = [(p["T"], _days(p["days"])), (max(p["T"] / 4, 2 / 365), _days(max(p["days"] // 4, 2))), (2 / 365, _days(2))]
    mats = list({lab: (T, lab) for T, lab in mats}.values())  # drop duplicate maturities
    fig = make_subplots(rows=2, cols=2, subplot_titles=[t("Price", "Prix"), "Delta", "Gamma", "Vega"],  # 2 × 2 panels
                        horizontal_spacing=0.08, vertical_spacing=0.14)
    colours = [ui.ASSET["deriv"][1], ui.SERIES[0], ui.SERIES[6]]  # one colour per maturity
    # One line per maturity on each of the four panels.
    for (T, lab), col in zip(mats, colours):
        g = an.bs_greeks(spots, K, T, p["r"], p["q"], p["vol"], p["kind"])
        for i, (key, gname) in enumerate(zip(["price", "delta", "gamma", "vega"],  # each of the four panels
                                             [t("price", "prix"), "delta", "gamma", "vega"])):
            fig.add_trace(go.Scatter(x=spots, y=g[key], name=lab, legendgroup=lab, showlegend=i == 0,  # this Greek against spot
                                     line=dict(color=col, width=2),
                                     hovertemplate=f"{lab} · spot %{{x:,.0f}}: %{{y:.4f}}<extra>{gname}</extra>"),
                          row=i // 2 + 1, col=i % 2 + 1)
    # Payoff at expiry on the price panel.
    payoff = np.maximum(spots - K, 0) if p["kind"] == "call" else np.maximum(K - spots, 0)
    fig.add_trace(go.Scatter(x=spots, y=payoff, name=t("Payoff at expiry", "Gain à l'échéance"), line=dict(color=ui.AXIS, width=1.5)),  # payoff at expiry, grey line
                  row=1, col=1)
    # Strike line on every panel.
    for r_ in (1, 2):
        for c_ in (1, 2):
            fig.add_vline(x=K, line=dict(color=ui.MUTED, width=1), row=r_, col=c_)
    ui.style(fig, height=580, hover="x unified")  # common style
    fig.update_annotations(font=dict(size=12, color=ui.INK))  # panel titles
    fig.update_layout(margin=dict(l=10, r=10, t=30, b=10),  # margins and legend
                      legend=dict(orientation="h", yanchor="top", y=-0.07, xanchor="left", x=0))
    ui.chart(fig, key="gk_profiles")  # draw it
    ui.note(t("Each Greek against the spot for three maturities (vertical line = strike): as expiry nears, delta "  # how to read it
              "becomes a step and gamma a spike at the strike, while vega fades.",
              "Chaque grecque en fonction du spot pour trois maturités (ligne verticale = strike) : à l'approche de "
              "l'échéance, le delta devient une marche et le gamma un pic au strike, tandis que le vega s'éteint."))


# Time decay (left) and value against implied vol (right).
def _time_and_vol(p: dict):
    c1, c2 = st.columns(2)
    with c1:
        # Value of ATM, OTM and ITM options as the days to expiry run down.
        days = np.arange(p["days"], 0, -1)
        fig = go.Figure()  # time-decay chart
        call = p["kind"] == "call"  # in / out of the money depends on call or put
        for mny, lab, col in ((1.0, t("At the money", "À la monnaie"), ui.ASSET["deriv"][1]),  # ATM, 10 % ITM, 10 % OTM
                              (0.9 if call else 1.1, t("In the money (10 %)", "Dans la monnaie (10 %)"), ui.SERIES[0]),
                              (1.1 if call else 0.9, t("Out of the money (10 %)", "Hors de la monnaie (10 %)"),
                               ui.SERIES[6])):
            v = an.bs_price(p["S"], p["S"] * mny, days / 365, p["r"], p["q"], p["vol"], p["kind"])  # value on each remaining day
            fig.add_trace(go.Scatter(x=days, y=v, name=lab, line=dict(color=col, width=2),  # one line per option
                                     hovertemplate=f"{lab} : %{{y:,.2f}}<extra></extra>"))
        ui.style(fig, height=320, xtitle=t("days to expiry", "jours jusqu'à l'échéance"),  # axis titles
                 ytitle=t("option value", "valeur de l'option"), hover="x unified")
        fig.update_xaxes(autorange="reversed")  # time runs left to right towards expiry
        ui.chart(fig, key="gk_theta")  # draw it
        ui.note(t("Value of three options as time passes with spot and vol unchanged: the at-the-money option loses "  # theta accelerates near expiry
                  "value fastest in the last weeks (theta accelerates).",
                  "Valeur de trois options avec le temps, spot et volatilité inchangés : l'option à la monnaie perd "
                  "de la valeur le plus vite dans les dernières semaines (le theta s'accélère)."))
    with c2:
        # Option value against implied vol for the chosen maturity and for one year.
        vols = np.linspace(0.05, 0.6, 111)
        fig = go.Figure()  # value-vs-vol chart
        for T, lab, col in ((p["T"], _days(p["days"]), ui.ASSET["deriv"][1]), (1.0, t("1 year", "1 an"), ui.SERIES[0])):  # chosen maturity and one year
            v = an.bs_price(p["S"], p["K"], T, p["r"], p["q"], vols, p["kind"])  # value at each vol from 5 % to 60 %
            fig.add_trace(go.Scatter(x=vols * 100, y=v, name=lab, line=dict(color=col, width=2)))  # one line per maturity
        fig.add_vline(x=p["vol"] * 100, line=dict(color=ui.MUTED, width=1), annotation_text=t("current vol", "vol actuelle"),  # current vol
                      annotation_font=dict(size=10, color=ui.INK2))
        ui.style(fig, height=320, xtitle=t("implied volatility (%)", "volatilité implicite (%)"),  # axis titles
                 ytitle=t("option value", "valeur de l'option"), hover="x unified")
        ui.chart(fig, key="gk_volchart")  # draw it
        ui.note(t("Option value against implied volatility: almost a straight line at the money (vega), steeper for "  # how to read it
                  "longer maturities.",
                  "Valeur de l'option en fonction de la volatilité implicite : presque une droite à la monnaie (vega), "
                  "plus pentue pour les maturités longues."))


# Scenario: spot, vol, rate and time move together; exact P&L vs the Greek explanation.
def _scenario(p: dict):
    c = st.columns(4)
    # Shock inputs.
    ds = c[0].slider(t("Spot move (%)", "Variation du spot (%)"), -25, 25, -5, 1, key="gk_ds") / 100
    dv = c[1].slider(t("Vol move (pts)", "Variation de la vol (pts)"), -15, 25, 5, 1, key="gk_dv") / 100  # vol shock in points
    dr = c[2].slider(t("Rate move (bp)", "Variation des taux (pb)"), -150, 150, 0, 25, key="gk_dr") / 1e4  # rate shock in bp
    dt = c[3].slider(t("Days passed", "Jours écoulés"), 0, max(1, p["days"] - 1), min(7, p["days"] - 1), 1, key="gk_dt")  # days passed
    # Greeks today, then the option after the shocks.
    g = {k: float(v) for k, v in an.bs_greeks(p["S"], p["K"], p["T"], p["r"], p["q"], p["vol"], p["kind"]).items()}
    S1, v1, r1, T1 = p["S"] * (1 + ds), max(p["vol"] + dv, 0.01), p["r"] + dr, max(p["T"] - dt / 365, 1 / 365)  # spot, vol, rate, time after the shocks (floors keep them valid)
    # Exact P&L = new price − today's price.
    full = float(an.bs_price(S1, p["K"], T1, r1, p["q"], v1, p["kind"])) - g["price"]
    dS = p["S"] * ds  # spot move in points
    # Taylor expansion: delta, gamma, vega, theta, rho contributions; the rest is unexplained (higher orders).
    parts = {"Delta": g["delta"] * dS, "Gamma": 0.5 * g["gamma"] * dS ** 2, "Vega": g["vega"] * dv * 100,
             "Theta": g["theta"] * dt, "Rho": g["rho"] * dr * 100}
    approx = sum(parts.values())  # sum of the Greek terms
    parts[t("Unexplained", "Non expliqué")] = full - approx  # difference = higher-order effects
    c1, c2 = st.columns([1.2, 1])  # waterfall left, grid right
    with c1:
        # Waterfall from each Greek to the total P&L.
        fig = go.Figure(go.Waterfall(x=list(parts) + [t("Total P&L", "P&L total")], y=list(parts.values()) + [full],
                                     measure=["relative"] * len(parts) + ["total"],
                                     increasing=dict(marker=dict(color=ui.SERIES[0])),
                                     decreasing=dict(marker=dict(color=ui.SERIES[7])),
                                     totals=dict(marker=dict(color=ui.INK2)), connector=dict(line=dict(color=ui.AXIS)),
                                     text=[f"{v:+,.2f}" for v in list(parts.values()) + [full]], textposition="outside",
                                     hovertemplate="%{x}: %{y:+,.2f}<extra></extra>"))
        ui.style(fig, height=330, legend=False, hover="closest",  # axis title
                 ytitle=t("P&L per option (index points)", "P&L par option (points d'indice)"))
        ui.chart(fig, key="gk_waterfall")  # draw it
        ui.note(t("P&L of a long option explained Greek by Greek (Taylor expansion) vs exact repricing; "  # how to read it
                  "'unexplained' = higher-order effects (vanna, volga, larger moves).",
                  "P&L d'une option achetée expliqué grecque par grecque (développement de Taylor) face à la "
                  "revalorisation exacte ; « non expliqué » = effets d'ordre supérieur (vanna, volga, grands "
                  "mouvements)."))
    with c2:
        # P&L grid for spot moves × vol moves after the chosen days.
        shocks_s = np.linspace(-0.2, 0.2, 9)
        shocks_v = np.linspace(-0.1, 0.1, 9)  # vol shocks −10 to +10 points
        z = np.array([[float(an.bs_price(p["S"] * (1 + a), p["K"], T1, r1, p["q"], max(p["vol"] + b, 0.01), p["kind"]))  # exact P&L for each spot × vol pair
                       - g["price"] for a in shocks_s] for b in shocks_v])
        lim = np.abs(z).max() or 1  # symmetric colour scale
        fig = go.Figure(go.Heatmap(z=z, x=[f"{a:+.0%}" for a in shocks_s], y=[f"{b * 100:+.0f}" for b in shocks_v],  # grid with values printed
                                   colorscale=ui.DIVERGING, zmin=-lim, zmax=lim,
                                   text=np.round(z, 0), texttemplate="%{text:,.0f}", textfont=dict(size=10),
                                   hovertemplate="spot %{x}, vol %{y} pts: %{z:+,.1f}<extra></extra>",
                                   colorbar=dict(thickness=10)))
        ui.style(fig, height=330, legend=False, hover="closest", xtitle=t("spot move", "variation du spot"),  # axis titles
                 ytitle=t("vol move (pts)", "variation de la vol (pts)"))
        ui.chart(fig, key="gk_grid")  # draw it
        ui.note(t(f"P&L of the long option for spot and vol shocks after {_days(dt)} (blue = gain, red = loss).",  # how to read it
                  f"P&L de l'option achetée pour des chocs de spot et de volatilité après {_days(dt)} (bleu = gain, "
                  "rouge = perte)."))
    # How well the Greeks explain the exact P&L.
    ui.insight("read", t(f"Exact P&L {full:+,.2f} vs Greeks {approx:+,.2f}. For a long option, gamma is always a gain "
                         "and theta always a cost: owning options means paying time decay to profit from large moves. "
                         "Short-option positions (autocalls, covered calls) are the mirror image.",
                         f"P&L exact {full:+,.2f} contre {approx:+,.2f} par les grecques. Pour une option achetée, le "
                         "gamma est toujours un gain et le theta toujours un coût : détenir des options, c'est payer "
                         "l'érosion du temps pour profiter des grands mouvements. Les positions vendeuses d'options "
                         "(autocalls, covered calls) en sont le miroir."),
               title=t("Gamma vs theta", "Gamma contre theta"))


# Real volatility surface from live SPY option quotes.
def _surface(px: pd.DataFrame, fr: dict):
    # SPY chain, spot, 3M rate (4 % if missing).
    chain = data.option_chain("SPY")
    spot = data.last(data.col(px, "SPY"))  # SPY price
    r = data.last(fr.get("DGS3MO"))  # 3M T-bill
    r = r / 100 if np.isfinite(r) else 0.04  # decimal, 4 % if missing
    # Clean smile and summary by expiry (dividend yield about 1.3 %).
    pts, summ = an.smile_from_chain(chain, spot, r, 0.013)
    # No chain: say so.
    if summ.empty:
        ui.insight("warn", t("The SPY option chain is unavailable from Yahoo right now.",
                             "La chaîne d'options SPY est indisponible sur Yahoo pour le moment."))
        return  # stop
    c1, c2 = st.columns(2)  # smile left, term structure right
    with c1:
        fig = go.Figure()  # smile chart
        # Smile of the first, middle and last expiries, by strike in % of spot.
        exps = summ.sort_values("days")["expiry"].tolist()
        picks = [exps[0], exps[len(exps) // 2], exps[-1]] if len(exps) >= 3 else exps  # first, middle and last expiries
        for e, col in zip(dict.fromkeys(picks), [ui.SERIES[0], ui.ASSET["deriv"][1], ui.SERIES[6]]):  # one line per expiry
            d = pts[(pts["expiry"] == e) & pts["moneyness"].between(0.75, 1.2)]  # strikes between 75 % and 120 % of spot
            fig.add_trace(go.Scatter(x=d["moneyness"] * 100, y=d["iv"], mode="lines", name=fdate(e),  # vol by strike
                                     line=dict(color=col, width=2),
                                     hovertemplate="strike %{x:.0f}% " + t("of spot", "du spot") + " : %{y:.1f}%<extra></extra>"))
        fig.add_vline(x=100, line=dict(color=ui.MUTED, width=1))  # at the money
        ui.style(fig, height=330, xtitle=t("strike (% of spot)", "strike (% du spot)"),  # axis titles
                 ytitle=t("implied vol (%)", "vol implicite (%)"), hover="x unified")
        ui.chart(fig, key="gk_smile")  # draw it
        ui.note(t("SPY implied volatility by strike for three expiries (out-of-the-money options): the downward slope "  # the downward slope is the equity skew
                  "is the equity skew.",
                  "Volatilité implicite du SPY par strike pour trois échéances (options hors de la monnaie) : la pente "
                  "descendante est le skew actions."))
    with c2:
        # Term structure of ATM, 25Δ put and 25Δ call vols.
        sm = summ.sort_values("days")
        fig = go.Figure()  # term-structure chart
        fig.add_trace(go.Scatter(x=sm["days"], y=sm["atm"], name=t("ATM vol", "Vol ATM"), mode="lines+markers",  # ATM vol
                                 line=dict(color=ui.ASSET["deriv"][1], width=2.4)))
        fig.add_trace(go.Scatter(x=sm["days"], y=sm["p25"], name=t("25Δ put vol", "Vol put 25Δ"), mode="lines+markers",  # 25Δ put vol
                                 line=dict(color=ui.SERIES[6], width=1.8)))
        fig.add_trace(go.Scatter(x=sm["days"], y=sm["c25"], name=t("25Δ call vol", "Vol call 25Δ"), mode="lines+markers",  # 25Δ call vol
                                 line=dict(color=ui.SERIES[0], width=1.8)))
        ui.style(fig, height=330, xtitle=t("days to expiry", "jours jusqu'à l'échéance"),  # axis titles
                 ytitle=t("implied vol (%)", "vol implicite (%)"), hover="x unified")
        ui.chart(fig, key="gk_term")  # draw it
        ui.note(t("Term structure: at-the-money, 25-delta put and 25-delta call implied vol by maturity.",  # what it shows
                  "Structure par terme : volatilité implicite à la monnaie, du put 25 delta et du call 25 delta par "
                  "maturité."))
    # Tiles: ATM vol vs VIX vs realised vol, 25Δ skew, SKEW index.
    first = sm.iloc[min(1, len(sm) - 1)]
    spx, vix = data.col(px, "^GSPC"), data.last(data.col(px, "^VIX"))  # S&P 500 closes and latest VIX
    rv = data.realised_vol(spx).iloc[-1] if len(spx) > 30 else np.nan  # 1M realised vol
    skew_idx = data.last(data.col(px, "^SKEW"))  # Cboe SKEW index
    ui.kpi_grid([ui.kpi(t("ATM vol · ", "Vol ATM · ") + _days(int(first["days"])), f"{first['atm']:.1f}%",  # ATM vol, risk reversal, VIX vs realised, SKEW
                        sub=t("SPY options", "options sur SPY"), asset="deriv"),
                 ui.kpi(t("25Δ risk reversal", "Risk reversal 25Δ"), f"{first['rr25']:+.1f} pts",
                        sub=t("call vol − put vol", "vol du call − vol du put"), asset="deriv"),
                 ui.kpi(t("25Δ butterfly", "Butterfly 25Δ"), f"{first['bf25']:+.1f} pts",
                        sub=t("wings vs ATM (tails)", "ailes contre ATM (queues)"), asset="deriv"),
                 ui.kpi(t("Realised vol 1M", "Vol réalisée 1M"), f"{rv:.1f}%" if np.isfinite(rv) else "n/a",
                        sub=t("S&P 500, 21 days", "S&P 500, 21 jours"), asset="vol"),
                 ui.kpi(t("VIX − realised", "VIX − réalisée"),
                        f"{vix - rv:+.1f} pts" if np.isfinite(vix) and np.isfinite(rv) else "n/a",
                        sub=t("variance risk premium", "prime de risque de variance"), asset="vol"),
                 ui.kpi("Cboe SKEW", f"{skew_idx:.0f}" if np.isfinite(skew_idx) else "n/a",
                        sub=t("> 140 = heavy tail hedging", "> 140 = forte demande de couverture des extrêmes"),
                        asset="vol")], min_width=160)
    # Why equity skew is negative.
    ui.insight("link", t("Equity skew is negative (puts dearer than calls) because markets fall faster than they rise "
                         "and investors buy crash protection. Sellers of downside (autocall and Phoenix investors via "
                         "their protection barrier) are paid this skew: a steeper skew means better coupons, but it "
                         "also measures how much the market fears a crash.",
                         "Le skew actions est négatif (puts plus chers que les calls) parce que les marchés baissent "
                         "plus vite qu'ils ne montent et que les investisseurs achètent des protections contre un "
                         "krach. Les vendeurs de baisse (investisseurs en autocall et Phoenix via leur barrière de "
                         "protection) sont rémunérés par ce skew : un skew plus pentu donne de meilleurs coupons, mais "
                         "il mesure aussi à quel point le marché craint un krach."),
               title=t("Smile, skew and structured products", "Smile, skew et produits structurés"))


# Draw the Greeks & options page.
def render():
    # S&P 500, VIX, SKEW, SPY and the 3M bill rate.
    with st.spinner(t("Loading market data…", "Chargement des données de marché…")):
        px = data.prices(("^GSPC", "^VIX", "^SKEW", "SPY"), "1y")
        fr = data.fred(("DGS3MO",), start="2025-01-01")  # 3M T-bill
    ui.page_header(t("Greeks & options", "Grecques et options"),  # title and purpose
                   t("Move the inputs and watch the Greeks react, simulate a market shock on an option position, and "
                     "read the real S&P 500 volatility surface.",
                     "Modifiez les paramètres et observez la réaction des grecques, simulez un choc de marché sur une "
                     "position optionnelle et lisez la vraie surface de volatilité du S&P 500."), "deriv")
    # Sections: inputs and Greeks, profiles, time and vol, scenario, real surface.
    ui.section(t("Your option", "Votre option"),
               t("Defaults: an S&P 500 option at today's spot, VIX as volatility, the 3M T-bill as rate.",
                 "Par défaut : une option sur le S&P 500 au spot du jour, le VIX comme volatilité, le bon du Trésor à "
                 "3 mois comme taux."))
    p = _setup(px, fr)  # inputs → option parameters
    _cards(p)  # price and Greeks tiles
    ui.section(t("How the Greeks change with spot and time", "Comment les grecques varient avec le spot et le temps"))  # profiles
    _profiles(p)  # Greeks against spot
    _time_and_vol(p)  # time decay and vol
    ui.section(t("Scenario: spot, vol, rates and time move together",  # scenario
                 "Scénario : spot, volatilité, taux et temps bougent ensemble"),
               t("P&L of a long option, exact and explained.", "P&L d'une option achetée, exact et expliqué."))
    _scenario(p)  # waterfall and grid
    ui.section(t("The real volatility surface", "La vraie surface de volatilité"),  # real surface
               t("Implied vs realised volatility, smile, skew and term structure from listed SPY options.",
                 "Volatilité implicite contre réalisée, smile, skew et structure par terme à partir des options "
                 "cotées sur le SPY."))
    with st.spinner(t("Downloading the SPY option chain…", "Téléchargement de la chaîne d'options SPY…")):  # loading message
        _surface(px, fr)  # SPY smile, term structure, tiles
    ui.source(t("Yahoo Finance (S&P 500, VIX, SKEW, SPY option chain) · FRED (3M Treasury bill).",  # sources
                "Yahoo Finance (S&P 500, VIX, SKEW, chaîne d'options SPY) · FRED (bon du Trésor à 3 mois)."))
