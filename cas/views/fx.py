"""FX: spot, currency strength matrix, forwards and FX swaps (covered interest parity),
carry, rate differentials, and implied volatility (smile, risk reversal, butterfly)."""

# NumPy / pandas, Plotly and Streamlit.
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# FX maths (forwards, pips, smile), loaders, design system, language helpers, instrument lists.
from cas import analytics as an
from cas import data, ui
from cas.i18n import fdate, h, t
from cas.universe import CCY_RATE, FX_OPTION_PROXIES, FX_PAIRS, MATRIX_CCY, name

# Groups of pairs in the spot table.
GROUPS = {"G10 vs USD": ["EUR/USD", "GBP/USD", "USD/JPY", "USD/CHF", "AUD/USD", "USD/CAD", "NZD/USD"],
          "EUR crosses": ["EUR/GBP", "EUR/JPY", "EUR/CHF"],
          "Emerging markets": ["USD/CNH", "USD/MXN", "USD/BRL", "USD/ZAR", "USD/TRY", "USD/INR"]}
# Overnight risk-free rate series used for USD, EUR and GBP forwards; standard forward tenors.
RFR = {"USD": "SOFR", "EUR": "ECBESTRVOLWGTTRMDMNRT", "GBP": "IUDSOIA"}
TENORS = [("1W", 7), ("1M", 30), ("3M", 91), ("6M", 182), ("1Y", 365)]
# Currency held by each CurrencyShares ETF (its options give the FX implied vol).
ETF_CCY = {"FXE": ("EUR", ("euro", "de l'euro")), "FXY": ("JPY", ("yen", "du yen")),
           "FXB": ("GBP", ("pound", "de la livre sterling")), "FXA": ("AUD", ("Australian dollar", "du dollar australien"))}


# Short rate per currency: overnight risk-free rate where FRED has it, else the BIS policy rate.
def _rates(fr: dict, bis: pd.DataFrame) -> dict[str, tuple[float, str]]:
    """Short-term rate per currency: overnight RFR where free (USD, EUR, GBP), else BIS policy rate."""
    out = {}
    for ccy, area in CCY_RATE.items():
        if ccy in RFR and np.isfinite(data.last(fr.get(RFR[ccy]))):
            out[ccy] = (data.last(fr[RFR[ccy]]), {"USD": "SOFR", "EUR": "€STR", "GBP": "SONIA"}[ccy])
        elif area in bis and bis[area].dropna().size:
            out[ccy] = (float(bis[area].dropna().iloc[-1]), t("policy rate (BIS)", "taux directeur (BRI)"))
    return out


# Spot table by group: last, 1D to 1Y moves, 1M realised vol.
def _spot_table(px: pd.DataFrame):
    rows, groups = [], {}
    for g, pairs in GROUPS.items():
        groups[len(rows)] = name(g)
        for p in pairs:
            s = data.col(px, FX_PAIRS[p][0])
            m = data.moves(s, "price")
            if not m:
                rows.append([f'<span class="nm">{p}</span>', "n/a"] + [""] * 6)
                continue
            # 1-month realised volatility.
            vol = data.realised_vol(s).iloc[-1]
            rows.append([f'<span class="nm">{p}</span>', ui.fmt_level(m["last"])]
                        + [ui.delta_html(m[k] / 100) for k in ("1D", "1W", "1M", "YTD", "1Y")]
                        + [f"{vol:.1f}%" if np.isfinite(vol) else "n/a"])
    # Table and quoting convention note.
    ui.show(ui.html_table([t("Pair", "Paire"), t("Spot", "Spot"), h("1D"), h("1W"), h("1M"), "YTD", h("1Y"),
                           t("Vol 1M", "Vol 1M")], rows, groups=groups))
    ui.note(t("Quoted as units of the second currency per one unit of the first (EUR/USD 1.08 = $1.08 per euro); a positive "
              "change = the first currency strengthened.",
              "Cotation en unités de la seconde devise pour une unité de la première (EUR/USD 1.08 = 1.08 $ pour un "
              "euro) ; une variation positive = la première devise s'est appréciée."))


# Currency strength matrix: move of each currency against each other one over the chosen horizon.
def _matrix(px: pd.DataFrame):
    hz = ["1D", "1W", "1M", "3M", "YTD", "1Y"]
    hsel = st.segmented_control(t("Horizon", "Horizon"), hz, format_func=h, default="1M", key="fx_mx_h") or "1M"
    # Value of each currency in USD (inverting pairs quoted as USD/XXX).
    usd_per = {}
    for ccy, spec in MATRIX_CCY.items():
        if spec is None:
            continue
        s = data.col(px, spec[0])
        if not s.empty:
            usd_per[ccy] = 1 / s if spec[1] else s
    if not usd_per:
        return
    # each currency on its own dates: one gappy Yahoo series must not empty the others
    # Move of each currency vs USD (USD itself = 0).
    chg = {"USD": 0.0}
    for ccy, s in usd_per.items():
        m = data.moves(s.dropna(), "price")
        chg[ccy] = m.get(hsel, np.nan) / 100 if m else np.nan
    ccys = [c for c in MATRIX_CCY if c in chg and np.isfinite(chg[c])]
    if len(ccys) < 3:
        ui.insight("warn", t("Not enough currency prices for the matrix.", "Pas assez de cours de devises pour la matrice."))
        return
    # Cross move a vs b = (1 + move a) / (1 + move b) − 1, in %.
    z = np.array([[((1 + chg[a]) / (1 + chg[b]) - 1) * 100 if a != b else np.nan for b in ccys] for a in ccys])
    c1, c2 = st.columns([1.6, 1])
    with c1:
        # Heatmap, symmetric colour scale, value printed in each cell.
        lim = np.nanmax(np.abs(z)) or 1
        txt = np.where(np.isnan(z), "", np.vectorize(lambda v: f"{v:+.1f}%")(np.nan_to_num(z)))
        fig = go.Figure(go.Heatmap(z=z, x=ccys, y=ccys, zmin=-lim, zmax=lim, colorscale=ui.DIVERGING, text=txt,
                                   texttemplate="%{text}", hovertemplate="%{y} / %{x}: %{z:+.2f}%<extra></extra>",
                                   colorbar=dict(thickness=10, ticksuffix="%")))
        ui.style(fig, height=380, legend=False, hover="closest", xtitle=t("…against this currency", "…contre cette devise"))
        fig.update_yaxes(autorange="reversed", title_text=t("This currency…", "Cette devise…"), showgrid=False)
        ui.chart(fig, key="fx_matrix")
        ui.note(t(f"Change of each row currency against each column currency over {h(hsel)}: blue = the row currency gained.",
                  f"Variation de chaque devise en ligne contre chaque devise en colonne sur {h(hsel)} : bleu = la devise "
                  "en ligne s'est appréciée."))
    with c2:
        # Strength = average move against the seven others.
        strength = pd.Series({a: np.nanmean([v for v in z[i] if np.isfinite(v)]) for i, a in enumerate(ccys)}).sort_values()
        fig = go.Figure(go.Bar(x=strength.values, y=strength.index, orientation="h",
                               marker=dict(color=ui.bar_colours(strength.values), cornerradius=4),
                               text=[f"{v:+.2f}%" for v in strength.values], textposition="outside", cliponaxis=False,
                               hovertemplate="%{y}: %{x:+.2f}%<extra></extra>"))
        ui.style(fig, height=380, legend=False, hover="closest")
        fig.update_xaxes(showgrid=True, gridcolor=ui.GRID, ticksuffix="%", zeroline=True, zerolinecolor=ui.AXIS)
        fig.update_layout(margin=dict(l=10, r=60, t=10, b=10))
        ui.pad_x(fig, strength.values)
        ui.chart(fig, key="fx_strength")
        ui.note(t("Currency strength = average change against the seven others.",
                  "Force d'une devise = variation moyenne contre les sept autres."))


# Forwards by covered interest parity: F = S × (1 + r_quote × d/360) / (1 + r_base × d/360).
def _forwards(px: pd.DataFrame, rates: dict):
    c1, c2 = st.columns([1, 2])
    # Pair, its spot and the two short rates.
    pair = c1.selectbox(t("Pair", "Paire"), list(FX_PAIRS), key="fx_fwd_pair")
    tk, base, quote = FX_PAIRS[pair]
    spot = data.last(data.col(px, tk))
    if not np.isfinite(spot) or base not in rates or quote not in rates:
        ui.insight("warn", t("Spot or interest rates unavailable for this pair.",
                             "Spot ou taux d'intérêt indisponibles pour cette paire."))
        return
    rb, rq = rates[base][0], rates[quote][0]
    # Rates used and their source.
    ui.show(ui.html_table(["", t("Rate", "Taux"), t("Source", "Source")],
                          [[base, f"{rb:.2f}%", ui.esc(rates[base][1])], [quote, f"{rq:.2f}%", ui.esc(rates[quote][1])]]), c1)
    # Pip size of the pair (0.0001, or 0.01 for yen pairs).
    pf = an.pip_factor(pair.replace("/", ""))
    rows = []
    # Outright forward and forward points for each tenor.
    for lab, d in TENORS:
        f = an.fx_forward(spot, rb, rq, d)
        rows.append([f"<b>{h(lab)}</b>", ui.fmt_level(spot), ui.fmt_level(f), f"{(f - spot) * pf:+,.1f}",
                     f"{(f / spot - 1) * 360 / d * 100:+.2f}%"])
    ui.show(ui.html_table([t("Tenor", "Échéance"), t("Spot", "Spot"), t("Outright forward", "Terme sec (outright)"),
                           t("Forward points (pips)", "Points de terme (pips)"),
                           t("Implied yield gap (ann.)", "Écart de taux implicite (ann.)")], rows), c2)
    c2.html('<div class="cas-note">' + t(
        f"Covered interest parity: forward = spot × (1 + r<sub>{quote}</sub> × t) / (1 + r<sub>{base}</sub> × t), "
        "money-market convention ACT/360; theoretical: it ignores the cross-currency basis and the bid/ask spread.",
        f"Parité des taux d'intérêt couverte : terme = spot × (1 + r<sub>{quote}</sub> × t) / (1 + r<sub>{base}</sub> × t), "
        "convention monétaire ACT/360 ; valeur théorique qui ignore la base de change (cross-currency basis) et la "
        "fourchette achat/vente.") + "</div>")
    # The higher-yielding currency trades at a forward discount.
    disc = rb > rq
    ui.insight("read", t(f"{base} pays {rb:.2f}% vs {rq:.2f}% for {quote}, so {base} trades at a forward "
                         f"<b>{'discount' if disc else 'premium'}</b>: the higher-yielding currency is cheaper forward, "
                         "which exactly offsets the interest gain (no free lunch). An <b>FX swap</b> = buy spot + sell "
                         "forward: the points are the price of borrowing one currency against the other.",
                         f"Le taux {base} ({rb:.2f}%) est {'supérieur' if disc else 'inférieur'} au taux {quote} "
                         f"({rq:.2f}%) : la devise {base} cote donc avec un <b>{'déport' if disc else 'report'}</b> à terme. La devise la mieux rémunérée est moins chère "
                         "à terme, ce qui compense exactement le gain d'intérêt (pas d'arbitrage). Un <b>swap de "
                         "change</b> = achat au comptant + vente à terme : les points sont le prix de l'emprunt d'une "
                         "devise contre l'autre."),
               title=t("Forward points", "Points de terme"))
    # What this means for hedging costs.
    ui.insight("sales", t("Hedging cost: a euro investor buying US assets and hedging the dollar sells USD forward. The "
                          "annualised forward points are the hedge cost (or gain): when US rates are above euro rates, "
                          "hedging USD back to EUR costs roughly the rate gap.",
                          "Coût de couverture : un investisseur en euros qui achète des actifs américains et couvre le "
                          "dollar vend des USD à terme. Les points de terme annualisés donnent le coût (ou le gain) de la "
                          "couverture : quand les taux US dépassent les taux européens, couvrir l'USD en EUR coûte "
                          "environ l'écart de taux."),
               title=t("Sales angle", "Angle commercial"))


# Carry-to-risk vs USD: rate differential divided by realised vol.
def _carry(px: pd.DataFrame, rates: dict):
    if "USD" not in rates:
        return
    usd = rates["USD"][0]
    rows = []
    # For each currency: rate gap to USD, 1M realised vol and their ratio.
    for p in GROUPS["G10 vs USD"] + GROUPS["Emerging markets"]:
        tk, base, quote = FX_PAIRS[p]
        ccy = quote if base == "USD" else base
        if ccy not in rates:
            continue
        s = data.col(px, tk)
        vol = data.realised_vol(s).iloc[-1] if len(s) > 30 else np.nan
        diff = rates[ccy][0] - usd
        rows.append((ccy, diff, vol, diff / vol if vol and np.isfinite(vol) else np.nan))
    if not rows:
        return
    df = pd.DataFrame(rows, columns=["ccy", "diff", "vol", "ratio"]).dropna().sort_values("ratio", ascending=False)
    if df.empty:
        return
    c1, c2 = st.columns([1.3, 1])
    with c1:
        # Bars sorted by carry-to-risk.
        fig = go.Figure(go.Bar(x=df["ccy"], y=df["ratio"],
                               marker=dict(color=[ui.ASSET["fx"][1] if v >= 0 else ui.SERIES[7] for v in df["ratio"]],
                                           cornerradius=4),
                               text=[f"{v:+.2f}" for v in df["ratio"]], textposition="outside", cliponaxis=False,
                               customdata=np.c_[df["diff"], df["vol"]],
                               hovertemplate="%{x}: " + t("carry", "portage") + " %{customdata[0]:+.2f}% / vol "
                                             "%{customdata[1]:.1f}% = %{y:+.2f}<extra></extra>"))
        ui.style(fig, height=320, legend=False, hover="closest", ytitle=t("carry ÷ volatility", "portage ÷ volatilité"))
        fig.update_yaxes(zeroline=True, zerolinecolor=ui.AXIS)
        ui.chart(fig, key="fx_carry")
        ui.note(t("Carry-to-risk vs the dollar: (currency's short rate − USD rate) ÷ 1-month realised volatility of the pair.",
                  "Portage rapporté au risque face au dollar : (taux court de la devise − taux USD) ÷ volatilité "
                  "réalisée à 1 mois de la paire."))
    with c2:
        # Best and worst carry-to-risk.
        top, bottom = df.iloc[0], df.iloc[-1]
        ui.insight("sales", t(f"Best carry-to-risk: <b>{top['ccy']}</b> ({top['diff']:+.2f}% rate gap, {top['vol']:.1f}% vol). "
                              f"Cheapest funders: <b>{bottom['ccy']}</b>. A carry trade earns the rate gap as long as the "
                              "currency does not fall by more; it unwinds violently in risk-off episodes (August 2024 yen "
                              "squeeze).",
                              f"Meilleur portage rapporté au risque : <b>{top['ccy']}</b> (écart de taux {top['diff']:+.2f}%, "
                              f"vol {top['vol']:.1f}%). Devises de financement les moins chères : <b>{bottom['ccy']}</b>. "
                              "Un carry trade gagne l'écart de taux tant que la devise ne baisse pas davantage ; il se "
                              "dénoue brutalement en phase d'aversion au risque (débouclage sur le yen d'août 2024)."),
                   title=t("Carry trade", "Carry trade"))


# EUR/USD next to the US − euro 2Y yield gap (two panels, own scales).
def _differential(px: pd.DataFrame, fr: dict):
    eur = data.col(px, "EURUSD=X")
    ecb = data.ecb_curve(("2Y",))
    us2 = fr.get("DGS2", pd.Series(dtype=float))
    if eur.empty or ecb.empty or us2.empty:
        ui.insight("warn", t("Needs EUR/USD (Yahoo), the US 2Y (FRED) and the euro AAA 2Y (ECB).",
                             "Nécessite l'EUR/USD (Yahoo), le taux 2 ans US (FRED) et le 2 ans AAA de la zone euro (BCE)."))
        return
    gap_name = t("US 2Y − euro AAA 2Y (bp)", "2 ans US − 2 ans zone euro AAA (pb)")
    # Gap in bp, aligned with EUR/USD on common dates.
    diff = ((us2 - data.col(ecb, "2Y")) * 100).dropna()
    df = pd.concat([eur.rename("EUR/USD"), diff.rename(gap_name)], axis=1).dropna().iloc[-504:]
    if len(df) < 30:
        return
    fig = ui.small_multiples({c: df[c] for c in df.columns},
                             colours={"EUR/USD": ui.ASSET["fx"][1], gap_name: ui.ASSET["rates"][1]}, cols=2, height_per_row=230)
    ui.chart(fig, key="fx_diff")
    # Correlation of daily changes (a wider US gap should weaken the euro: negative sign).
    corr = df["EUR/USD"].pct_change().corr(df[gap_name].diff())
    ui.note(t(f"EUR/USD next to the 2-year rate gap between the US and the euro area, two years of daily data; correlation "
              f"of daily changes {corr:.2f}.",
              f"EUR/USD à côté de l'écart de taux à 2 ans entre les États-Unis et la zone euro, deux ans de données "
              f"quotidiennes ; corrélation des variations quotidiennes {corr:.2f}."))
    if corr < -0.1:
        now_en, now_fr = (f"The two years shown confirm it (correlation {corr:.2f}).",
                          f"Les deux années affichées le confirment (corrélation {corr:.2f}).")
    else:
        now_en, now_fr = (f"Over the two years shown the link is weak (correlation {corr:.2f}): other drivers dominated "
                          "(risk appetite, energy prices, trade and fiscal news), and the euro AAA curve is an average "
                          "of AAA sovereigns, not the Schatz.",
                          f"Sur les deux années affichées, le lien est faible (corrélation {corr:.2f}) : d'autres moteurs "
                          "ont dominé (appétit pour le risque, prix de l'énergie, actualité commerciale et budgétaire), "
                          "et la courbe AAA de la zone euro est une moyenne des souverains AAA, pas le Schatz.")
    ui.insight("link", t("In theory a wider US–euro 2Y gap makes dollar deposits more attractive, so EUR/USD tends to fall "
                         "when the gap widens (negative correlation); the 2-year point captures expected central-bank "
                         "moves. " + now_en,
                         "En théorie, un écart de taux 2 ans plus large entre les États-Unis et la zone euro rend les "
                         "dépôts en dollars plus attractifs : l'EUR/USD tend à baisser quand l'écart s'élargit "
                         "(corrélation négative) ; le point 2 ans reflète les décisions attendues des banques "
                         "centrales. " + now_fr),
               title=t("Rates drive currencies", "Les taux guident les devises"))


# FX implied vol from CurrencyShares ETF options (live quotes only).
def _implied_vol(px: pd.DataFrame, rates: dict):
    labels = {"EUR/USD": "EUR/USD", "USD/JPY (via JPY/USD)": t("USD/JPY (via JPY/USD)", "USD/JPY (via JPY/USD)"),
              "GBP/USD": "GBP/USD", "AUD/USD": "AUD/USD"}
    pair = st.selectbox(t("Pair (via CurrencyShares ETF options)", "Paire (via les options sur ETF CurrencyShares)"),
                        list(FX_OPTION_PROXIES), format_func=labels.get, key="fx_vol_pair")
    etf = FX_OPTION_PROXIES[pair]
    with st.spinner(t("Downloading the option chain…", "Téléchargement de la chaîne d'options…")):
        # Option chain of the ETF, its spot, USD rate and the foreign rate (the ETF holds the foreign currency).
        chain = data.option_chain(etf)
    spot = data.last(data.col(px, etf))
    r = rates.get("USD", (4.0, ""))[0] / 100
    fccy, cname = ETF_CCY[etf]
    q = rates.get(fccy, (0.0, ""))[0] / 100  # the ETF holds the foreign currency: its rate acts as a dividend
    # Clean smile: implied vol by delta for each expiry, ATM, 25Δ risk reversal and butterfly.
    pts, summ = an.smile_from_chain(chain, spot, r, q, max_wing=2.5)
    if summ.empty:
        ui.insight("warn", t(f"No usable option prices for {etf} right now.",
                             f"Aucun prix d'option exploitable pour {etf} pour le moment."))
        return
    # Only live quotes are used: if the market is closed, say so rather than show stale numbers.
    live = "quoted" in chain and bool(chain["quoted"].any())
    if not live or len(summ) < 2:
        ui.insight("warn", t(
            f"Not enough reliable {etf} option quotes right now"
            + (" (US options market closed: no live bid/ask)" if not live else "")
            + ". The smile, risk reversals and term structure are shown during US trading hours (15:30-22:00 Paris), "
              "when dealers quote both sides; last-trade prices on these thin ETF options give misleading vols.",
            f"Pas assez de cotations fiables sur les options {etf} pour le moment"
            + (" (marché d'options américain fermé : pas de cotation achat/vente)" if not live else "")
            + ". Le smile, les risk reversals et la structure par terme s'affichent pendant la séance américaine "
              "(15 h 30-22 h, heure de Paris), quand les teneurs de marché cotent des deux côtés ; les derniers prix "
              "traités sur ces options peu liquides donnent des vols trompeuses."))
        return
    # Summary table by expiry.
    sm = summ.sort_values("days")
    tab = [[fdate(e), f"{d}", f"{a:.2f}", (f"{rr:+.2f}" if np.isfinite(rr) else "n/a"),
            (f"{bf:+.2f}" if np.isfinite(bf) else "n/a")]
           for e, d, a, rr, bf in zip(sm["expiry"], sm["days"], sm["atm"], sm["rr25"], sm["bf25"])]
    ui.show(ui.html_table([t("Expiry", "Échéance"), t("Days", "Jours"), t("ATM vol", "Vol ATM"),
                           t("25Δ risk reversal", "Risk reversal 25Δ"), t("25Δ butterfly", "Butterfly 25Δ")], tab))
    ui.note(t(f"From {etf} option mid prices (Black-Scholes implied vols, in vol points). Risk reversal = 25-delta call vol − "
              "25-delta put vol; butterfly = their average − ATM vol.",
              f"À partir des prix médians des options sur {etf} (volatilités implicites Black-Scholes, en points de vol). "
              "Risk reversal = vol du call 25 delta − vol du put 25 delta ; butterfly = leur moyenne − vol ATM."))
    g1, g2 = st.columns(2)
    with g1:
        # Smile of the second expiry, by delta.
        e = sm.iloc[min(1, len(sm) - 1)]
        p = pts[pts["expiry"] == e["expiry"]]
        fig = go.Figure(go.Scatter(x=p["delta"] * 100, y=p["iv"], mode="lines+markers",
                                   line=dict(color=ui.ASSET["fx"][1], width=2), marker=dict(size=6), customdata=p["strike"],
                                   hovertemplate="delta %{x:.0f} · strike %{customdata:.2f} · vol %{y:.2f}<extra></extra>"))
        ui.style(fig, height=280, legend=False, hover="closest",
                 xtitle=t("call delta (OTM puts on the left, OTM calls on the right)",
                          "delta du call (puts hors de la monnaie à gauche, calls à droite)"),
                 ytitle=t("implied vol (%)", "vol implicite (%)"))
        fig.update_xaxes(autorange="reversed")
        ui.chart(fig, key="fx_smile")
        ui.note(t(f"Volatility smile for the {fdate(e['expiry'])} expiry, by call delta (25 = OTM call, 75 = OTM put).",
                  f"Smile de volatilité pour l'échéance du {fdate(e['expiry'])}, par delta du call (25 = call hors de la "
                  "monnaie, 75 = put hors de la monnaie)."))
    with g2:
        # ATM term structure vs the pair's realised vol.
        fig = go.Figure(go.Scatter(x=sm["days"], y=sm["atm"], mode="lines+markers", line=dict(color=ui.ASSET["fx"][1], width=2),
                                   marker=dict(size=7), hovertemplate="%{x} " + t("days", "jours") + " : %{y:.2f}%<extra></extra>"))
        rv = data.realised_vol(data.col(px, FX_PAIRS.get(pair.split(" ")[0], ("EURUSD=X",))[0])).iloc[-1]
        if np.isfinite(rv):
            fig.add_hline(y=rv, line=dict(color=ui.AXIS, width=1.5),
                          annotation_text=t("1M realised", "Réalisée 1M") + f" {rv:.1f}%", annotation_position="top left",
                          annotation_font=dict(size=11, color=ui.INK2))
        ui.style(fig, height=280, legend=False, hover="closest", xtitle=t("days to expiry", "jours jusqu'à l'échéance"),
                 ytitle=t("ATM implied vol (%)", "vol implicite ATM (%)"))
        ui.chart(fig, key="fx_term")
        ui.note(t("ATM implied vol by maturity (vol term structure) against the pair's realised volatility.",
                  "Volatilité implicite ATM par maturité (structure par terme) face à la volatilité réalisée de la paire."))
    # Reading of the risk reversal (which side is dearer).
    rr = sm["rr25"].dropna()
    if len(rr):
        strong = rr.iloc[0] > 0
        ui.insight("read", t(f"The 25Δ risk reversal is {rr.iloc[0]:+.2f} vol: the market pays more for "
                             + (f"calls, i.e. protection against a <b>stronger {cname[0]}</b>" if strong else
                                f"puts, i.e. protection against a <b>weaker {cname[0]}</b>")
                             + ". Risk reversals show the direction the market fears; butterflies how much it pays for "
                               "large moves in either direction (fat tails).",
                             f"Le risk reversal 25Δ vaut {rr.iloc[0]:+.2f} vol : le marché paie plus cher les "
                             + (f"calls, c'est-à-dire la protection contre une <b>hausse {cname[1]}</b>" if strong else
                                f"puts, c'est-à-dire la protection contre une <b>baisse {cname[1]}</b>")
                             + ". Le risk reversal montre la direction que craint le marché ; le butterfly, ce qu'il paie "
                               "pour de grands mouvements dans les deux sens (queues épaisses)."),
                   title=t("Skew", "Skew"))
    # What free data cannot provide (interbank vol surfaces).
    ui.insight("warn", t("Interbank FX vol surfaces (ATM, RR, BF by tenor) are dealer data. These figures come from US-listed "
                         "CurrencyShares ETF options: same underlying exposure, thinner liquidity, so treat them as "
                         "indicative.",
                         "Les surfaces de volatilité de change interbancaires (ATM, RR, BF par échéance) sont des données de "
                         "banques. Ces chiffres viennent des options sur les ETF CurrencyShares cotés aux États-Unis : même "
                         "exposition, liquidité plus faible, donc des valeurs indicatives."))


# Draw the FX page.
def render():
    # Every pair, the dollar index and the option ETFs; overnight rates, US 2Y and BIS policy rates.
    tickers = tuple(v[0] for v in FX_PAIRS.values()) + ("DX-Y.NYB",) + tuple(FX_OPTION_PROXIES.values())
    with st.spinner(t("Loading FX data…", "Chargement des données de change…")):
        px = data.prices(tickers, "2y")
        fr = data.fred(tuple(RFR.values()) + ("DGS2",), start="2024-01-01")
        bis = data.policy_rates()
    # Short rate per currency.
    rates = _rates(fr, bis)
    ui.page_header(t("FX", "Change"),
                   t("Spot moves and currency strength, forwards and FX swaps from interest-rate differentials, carry, the "
                     "link with rates, and what options say about expected volatility.",
                     "Mouvements au comptant et force des devises, terme et swaps de change à partir des écarts de taux, "
                     "portage, lien avec les taux et ce que disent les options sur la volatilité attendue."), "fx",
                   (t("Spot to ", "Cours au ") + fdate(px.index[-1])) if not px.empty else None)
    # No prices: say so and stop.
    if px.empty:
        ui.insight("warn", t("Yahoo Finance prices unavailable right now.", "Cours Yahoo Finance indisponibles pour le moment."))
        return
    # Sections: spot, strength matrix, forwards, carry, rate differentials, implied vol.
    ui.section(t("Spot", "Comptant"))
    _spot_table(px)
    ui.section(t("Currency strength matrix", "Matrice de force des devises"))
    _matrix(px)
    ui.section(t("Forwards and FX swaps", "Change à terme et swaps de change"),
               t("Outright forwards and forward points from today's short rates.",
                 "Cours à terme et points de terme à partir des taux courts du jour."))
    _forwards(px, rates)
    ui.section(t("Carry", "Portage"))
    _carry(px, rates)
    ui.section(t("Rate differentials and the euro", "Écarts de taux et euro"))
    _differential(px, fr)
    ui.section(t("Implied volatility: smile, risk reversals, butterflies, term structure",
                 "Volatilité implicite : smile, risk reversals, butterflies, structure par terme"))
    _implied_vol(px, rates)
    ui.source(t("Yahoo Finance (spot, CurrencyShares ETF options) · FRED (SOFR, €STR, SONIA, US 2Y) · BIS (policy rates) · "
                "ECB (euro AAA 2Y).",
                "Yahoo Finance (comptant, options sur ETF CurrencyShares) · FRED (SOFR, €STR, SONIA, 2 ans US) · BRI "
                "(taux directeurs) · BCE (2 ans AAA de la zone euro)."))
