"""Fixed income: bond maths (price, yield, duration, convexity, DV01), rate-shock scenarios,
bond ETFs with their measured duration, and government vs corporate yields."""

# NumPy / pandas, Plotly and Streamlit.
import numpy as np
import pandas as pd  # tables indexed by date
import plotly.graph_objects as go  # charts
import streamlit as st  # page layout and widgets

# Bond maths (analytics), loaders, design system, language helpers, instrument lists.
from cas import analytics as an
from cas import data, ui  # loaders and design system
from cas.i18n import h, t  # English / French helpers
from cas.universe import BOND_ETFS, OECD_10Y, name  # bond ETFs, OECD 10Y series, French names

# Treasury yield each bond ETF is regressed on to measure its duration.
ETF_TENOR = {"SHY": "DGS2", "IEI": "DGS5", "IEF": "DGS10", "TLT": "DGS20", "TIP": "DFII10", "LQD": "DGS10",
             "HYG": "DGS5", "EMB": "DGS10", "BNDX": "DGS10"}


# Display name of a yield series: 'UST 10Y' or 'TIPS 10Y'.
def _tenor_name(fid: str) -> str:
    if fid == "DFII10":
        return t("TIPS 10Y", "TIPS 10 ans")
    return t(f"UST {fid[3:]}Y", f"UST {fid[3:]} ans")  # DGS10 → UST 10Y


# Bond calculator: price ⇄ yield, durations, convexity, DV01, and the price–yield curve.
def _calculator(fr: dict):
    # Today's 10Y yield as the default coupon and yield.
    ten = data.last(fr.get("DGS10"))
    # Inputs: coupon, maturity, coupons per year, and whether the user types a yield or a price.
    c1, c2, c3, c4 = st.columns(4)
    coupon = c1.number_input(t("Coupon (% a year)", "Coupon (% par an)"), 0.0, 20.0,  # annual coupon in %
                             float(round(ten * 4) / 4) if np.isfinite(ten) else 4.0, 0.125, key="fi_cpn")
    mat = c2.number_input(t("Maturity (years)", "Maturité (années)"), 0.5, 50.0, 10.0, 0.5, key="fi_mat")  # maturity in years
    freq = c3.selectbox(t("Coupons per year", "Coupons par an"), [1, 2, 4], index=1, key="fi_freq",  # coupons per year (2 by default, US convention)
                        help=t("2 = US Treasuries and gilts, 1 = Bunds, OATs and most euro bonds",
                               "2 = Treasuries US et gilts, 1 = Bunds, OAT et la plupart des obligations en euros"))
    modes = {"y": t("Yield", "Taux"), "p": t("Price", "Prix")}  # the two input modes
    mode = c4.segmented_control(t("Input", "Saisie"), list(modes), format_func=modes.get, default="y", key="fi_mode") or "y"  # yield or price entered
    # Yield given: use it; price given: solve for the yield.
    if mode == "y":
        y = st.slider(t("Yield to maturity (%)", "Taux actuariel (%)"), 0.0, 15.0,
                      float(round(ten, 2)) if np.isfinite(ten) else 4.5, 0.01, key="fi_y") / 100
    else:
        p = st.slider(t("Price (per 100)", "Prix (pour 100)"), 50.0, 150.0, 100.0, 0.05, key="fi_p")  # price per 100
        y = an.bond_ytm(p, coupon / 100, mat, freq)  # yield that gives this price
    # Price, Macaulay and modified duration, convexity, DV01.
    r = an.bond_risk(y, coupon / 100, mat, freq)
    yrs = t(" y", " ans")  # unit for durations
    # Result tiles.
    ui.kpi_grid([ui.kpi(t("Price", "Prix"), f"{r['price']:.3f}", sub=t("per 100 nominal (dirty)", "prix plein pour 100 de nominal (coupon couru inclus)"),
                        asset="fi"),
                 ui.kpi(t("Yield to maturity", "Taux actuariel"), f"{y * 100:.3f}%",
                        sub=t(f"compounded {freq}× a year", f"composé {freq} fois par an"), asset="fi"),
                 ui.kpi(t("Macaulay duration", "Duration de Macaulay"), f"{r['macaulay']:.2f}{yrs}",
                        sub=t("average time to cash flows", "durée moyenne des flux"), asset="fi"),
                 ui.kpi(t("Modified duration", "Duration modifiée"), f"{r['modified']:.2f}",
                        sub=t("% price change per 1 % yield", "variation du prix en % pour 1 % de taux"), asset="fi"),
                 ui.kpi(t("Convexity", "Convexité"), f"{r['convexity']:.1f}",
                        sub=t("curvature of price vs yield", "courbure du prix en fonction du taux"), asset="fi"),
                 ui.kpi("DV01", f"{r['dv01'] * 100:.2f}",
                        sub=t("per 1 bp per 10,000 nominal", "pour 1 pb et 10,000 de nominal"), asset="fi")],
                min_width=160)
    ui.note(t("DV01 = price change for a 1 bp fall in yield; on 10 m of nominal multiply the figure shown by 1,000.",  # DV01 definition
              "DV01 = variation du prix pour une baisse de taux de 1 pb ; pour 10 M de nominal, multipliez le chiffre "
              "affiché par 1,000."))
    # Price–yield curve for ±4 % around today: exact price, duration-only and duration + convexity approximations.
    ys = np.linspace(max(-0.01, y - 0.04), y + 0.04, 121)
    exact = [an.bond_price(v, coupon / 100, mat, freq) for v in ys]  # exact price at each yield of the grid
    dy = ys - y  # yield change from today
    dur = r["price"] * (1 - r["modified"] * dy)  # duration-only approximation (tangent line)
    conv = r["price"] * (1 - r["modified"] * dy + 0.5 * r["convexity"] * dy ** 2)  # duration + convexity approximation
    fig = go.Figure()  # chart of the three curves
    fig.add_trace(go.Scatter(x=ys * 100, y=exact, name=t("Exact price", "Prix exact"),  # exact price
                             line=dict(color=ui.ASSET["fi"][1], width=2.6)))
    fig.add_trace(go.Scatter(x=ys * 100, y=dur, name=t("Duration only (straight line)", "Duration seule (droite)"),  # duration only
                             line=dict(color=ui.SERIES[1], width=1.8)))
    fig.add_trace(go.Scatter(x=ys * 100, y=conv, name=t("Duration + convexity", "Duration + convexité"),  # duration + convexity
                             line=dict(color=ui.SERIES[2], width=1.8)))
    fig.add_trace(go.Scatter(x=[y * 100], y=[r["price"]], mode="markers", name=t("Today", "Aujourd'hui"),  # today's point
                             marker=dict(size=11, color=ui.INK, line=dict(color=ui.SURFACE, width=2))))
    ui.style(fig, height=340, xtitle=t("yield (%)", "taux (%)"), ytitle=t("price", "prix"))  # axis titles
    ui.chart(fig, key="fi_px")  # draw it
    ui.note(t("Price of this bond for yields ±4 % around today: duration is the tangent; convexity bends the "  # how to read it
              "approximation towards the true curve.",
              "Prix de cette obligation pour des taux à ±4 % autour du niveau actuel : la duration est la tangente ; "
              "la convexité rapproche l'approximation de la vraie courbe."))
    # Asymmetry of a ±1 % move (convexity makes gains larger than losses).
    loss_up = an.bond_price(y + 0.01, coupon / 100, mat, freq) - r["price"]
    gain_dn = an.bond_price(y - 0.01, coupon / 100, mat, freq) - r["price"]  # price gain if the yield falls 1 %
    ui.insight("read", t(f"A 1 % rise in yield costs <b>{loss_up:.2f}</b> points; a 1 % fall gains <b>{gain_dn:+.2f}</b>. "  # loss vs gain: the convexity asymmetry
                         "The gain beats the loss: that asymmetry is positive convexity, which long-dated bonds have most. "
                         "Longer maturity and lower coupon = higher duration = more rate risk.",
                         f"Une hausse de taux de 1 % coûte <b>{loss_up:.2f}</b> points ; une baisse de 1 % rapporte "
                         f"<b>{gain_dn:+.2f}</b>. Le gain dépasse la perte : cette asymétrie est la convexité positive, "
                         "plus forte sur les obligations longues. Maturité plus longue et coupon plus faible = duration "
                         "plus élevée = plus de risque de taux."),
               title=t("Convexity in one sentence", "La convexité en une phrase"))


# Parallel shift and twist applied to par Treasuries (2Y to 30Y).
def _scenario(fr: dict):
    bench = [(t("US 2Y", "US 2 ans"), "DGS2", 2), (t("US 5Y", "US 5 ans"), "DGS5", 5),
             (t("US 10Y", "US 10 ans"), "DGS10", 10), (t("US 30Y", "US 30 ans"), "DGS30", 30)]
    # Shock inputs: parallel shift and extra move of the 30Y vs the 2Y.
    c1, c2 = st.columns([1.2, 1])
    shift = c1.slider(t("Parallel shift of all yields (bp)", "Translation parallèle de tous les taux (pb)"), -200, 200, 50,  # parallel shift in bp
                      5, key="fi_shift")
    twist = c2.slider(t("Twist: extra move of the 30Y vs the 2Y (bp, + = steepener)",  # extra move of the 30Y vs the 2Y
                        "Torsion : mouvement additionnel du 30 ans par rapport au 2 ans (pb, + = pentification)"),
                      -100, 100, 0, 5, key="fi_twist")
    rows, bars = [], []  # table rows and chart bars
    # For each benchmark maturity...
    for nm, i, mat in bench:
        y0 = data.last(fr.get(i)) / 100
        if not np.isfinite(y0):  # no yield for this maturity
            continue  # skip it
        # ...yield change = shift + twist growing linearly from 0 at 2Y to the full twist at 30Y...
        dy = shift / 1e4 + twist * (mat - 2) / 28 / 1e4
        # ...risk measures of a par bond (coupon = yield)...
        r = an.bond_risk(y0, y0, mat, 2)  # par bond: coupon = yield
        # ...exact price change, duration-only and duration + convexity approximations.
        full = an.bond_price(y0 + dy, y0, mat, 2) / r["price"] - 1
        d_only = -r["modified"] * dy  # −D_mod × Δy
        dc = d_only + 0.5 * r["convexity"] * dy ** 2  # + ½ × convexity × Δy²
        rows.append([f"<b>{nm}</b>", f"{y0 * 100:.2f}%", f"{dy * 1e4:+.0f} bp", f"{r['modified']:.2f}",  # yield, shock, duration, three P&Ls, 1Y breakeven
                     ui.delta_html(full), ui.delta_html(d_only), ui.delta_html(dc), f"{y0 / r['modified'] * 1e4:.0f} bp"])
        bars.append((nm, full * 100))  # exact P&L in %
    # No Treasury yields: say so.
    if not rows:
        ui.insight("warn", t("Treasury yields unavailable.", "Taux des Treasuries indisponibles."))
        return  # stop
    # Table of the three estimates, then the bar chart of the exact P&L by maturity.
    ui.show(ui.html_table([t("Par bond", "Obligation au pair"), t("Yield", "Taux"), t("Shock", "Choc"),
                           t("Mod. dur.", "Dur. mod."), t("P&L exact", "P&L exact"), t("Duration only", "Duration seule"),
                           t("Dur. + convexity", "Dur. + convexité"), t("1Y breakeven rise", "Hausse d'équilibre 1 an")], rows))
    ui.note(t("Instant price change of a par Treasury for the chosen shock, three ways; 1Y breakeven = yield rise that would "  # how to read it
              "wipe out one year of coupon (yield ÷ duration).",
              "Variation instantanée du prix d'un Treasury au pair pour le choc choisi, calculée de trois façons ; "
              "hausse d'équilibre 1 an = hausse de taux qui effacerait un an de coupon (taux ÷ duration)."))
    fig = go.Figure(go.Bar(x=[b[0] for b in bars], y=[b[1] for b in bars],  # exact P&L by maturity
                           marker=dict(color=ui.bar_colours([v for _, v in bars]), cornerradius=4),
                           text=[f"{v:+.2f}%" for _, v in bars], textposition="outside", cliponaxis=False,
                           hovertemplate="%{x}: %{y:+.2f}%<extra></extra>"))
    ui.style(fig, height=280, legend=False, hover="closest", ysuffix="%")  # % axis
    fig.update_yaxes(zeroline=True, zerolinecolor=ui.AXIS)  # zero line
    ui.chart(fig, key="fi_scen")  # draw it
    ui.note(t("Exact P&L by maturity: the 30-year moves about four times as much as the 5-year for the same shock.",  # longer bonds move more
              "P&L exact par maturité : le 30 ans bouge environ quatre fois plus que le 5 ans pour le même choc."))


# Bond ETFs: moves, and the duration measured by regressing daily returns on daily yield changes.
def _etfs(fr: dict, px: pd.DataFrame):
    rows = []
    for tk, desc, _ in BOND_ETFS:
        s = data.col(px, tk)  # ETF closes
        m = data.moves(s, "price")  # its moves
        y = fr.get(ETF_TENOR[tk], pd.Series(dtype=float))  # Treasury yield of the matching maturity
        dur, r2 = np.nan, np.nan  # n/a unless enough data
        # Duration = −cov(return, Δyield) / var(Δyield); R² says how much of the ETF is pure rate risk.
        if len(s) > 60 and not y.empty:
            df = pd.concat([np.log(s).diff().rename("r") * 100, y.diff().rename("dy")], axis=1).dropna().iloc[-252:]
            if len(df) > 40 and df["dy"].var() > 0:  # enough days and a moving yield
                dur = -np.cov(df["r"], df["dy"])[0, 1] / df["dy"].var()  # duration = −cov / var
                r2 = df["r"].corr(df["dy"]) ** 2  # R² of the regression
        rows.append([f'<span class="nm">{tk}</span> <span class="mut">{ui.esc(name(desc))}</span>',  # ticker, description, moves, measured and stated duration, R²
                     ui.fmt_level(m["last"]) if m else "n/a", ui.delta_html(m["1M"] / 100) if m else "n/a",
                     ui.delta_html(m["YTD"] / 100) if m else "n/a",
                     f"{dur:.1f}" if np.isfinite(dur) else "n/a", f"{r2:.2f}" if np.isfinite(r2) else "n/a",
                     _tenor_name(ETF_TENOR[tk])])
    ui.show(ui.html_table([t("Bond ETF", "ETF obligataire"), t("Price", "Cours"), h("1M"), "YTD",  # ETF table
                           t("Measured duration", "Duration mesurée"), "R²", t("vs yield", "contre le taux")], rows))
    ui.note(t("Measured duration = −(ETF daily return in %) ÷ (daily change of the matching Treasury yield in %), regressed "  # method
              "over one year; R² shows how much of the ETF's moves rates explain.",
              "Duration mesurée = −(rendement quotidien de l'ETF en %) ÷ (variation quotidienne du taux Treasury "
              "correspondant en %), par régression sur un an ; le R² indique la part des mouvements de l'ETF expliquée "
              "par les taux."))
    ui.insight("read", t("Treasury ETFs have a high R²: they are pure rate risk. High yield (HYG) shows a low or even "  # what R² says
                         "negative measured duration: its price follows equities and credit spreads more than rates.",
                         "Les ETF de Treasuries ont un R² élevé : c'est du risque de taux pur. Le high yield (HYG) affiche "
                         "une duration mesurée faible, voire négative : son prix suit davantage les actions et les spreads "
                         "de crédit que les taux."),
               title=t("Reading the table", "Lire le tableau"))


# Government 10Y vs IG and HY corporate yields over three years.
def _govt_vs_corp(fr: dict):
    cols = {t("US Treasury 10Y", "Treasury US 10 ans"): fr.get("DGS10"),
            t("US IG corporates (yield)", "Entreprises US IG (rendement)"): fr.get("BAMLC0A0CMEY"),
            t("US high yield (yield)", "High yield US (rendement)"): fr.get("BAMLH0A0HYM2EY")}
    df = pd.DataFrame(cols).dropna(how="all").ffill()  # three yields, gaps filled
    if df.empty:  # no data
        ui.insight("warn", t("Government and corporate yields unavailable (FRED).",  # say so
                             "Rendements souverains et d'entreprises indisponibles (FRED)."))
        return  # stop
    df = df.loc[df.index >= df.index[-1] - pd.DateOffset(years=3)].dropna()  # last three years
    if df.empty:
        return  # nothing left
    # Darker colour for high yield.
    dark = "#9c2f5e" if ui.mode() == "classic" else "#ff4fa0"
    fig = ui.line_fig(df, colours=[ui.ASSET["rates"][1], ui.ASSET["credit"][1], dark], height=320, ysuffix="%")  # three lines
    ui.chart(fig, key="fi_gvc")  # draw it
    ui.note(t("All-in yields: government 10Y vs the average yield of US investment-grade and high-yield bonds.",  # what all-in yields are
              "Rendements totaux : taux souverain à 10 ans contre rendement moyen des obligations d'entreprises "
              "américaines investment grade et high yield."))
    # What these yields mean for an income-seeking client.
    last = df.iloc[-1]
    ui.insight("sales", t(f"Today an IG portfolio yields {last.iloc[1]:.2f}% and high yield {last.iloc[2]:.2f}% vs "  # income angle
                          f"{last.iloc[0]:.2f}% for the 10Y Treasury. All-in yields matter for insurers and yield-seeking "
                          "clients even when spreads are tight.",
                          f"Aujourd'hui, un portefeuille IG rapporte {last.iloc[1]:.2f}% et le high yield "
                          f"{last.iloc[2]:.2f}%, contre {last.iloc[0]:.2f}% pour le Treasury 10 ans. Le rendement total "
                          "compte pour les assureurs et les clients en quête de rendement, même quand les spreads sont "
                          "serrés."),
               title=t("Sales angle", "Angle commercial"))


# 10Y sovereign yields since 2019 (OECD monthly averages).
def _sovereign_history(fr: dict):
    df = pd.DataFrame({name(nm): fr[i] for nm, i in OECD_10Y if not fr[i].empty}).dropna(how="all")
    if df.empty:  # no OECD data
        return  # stop
    fig = ui.line_fig(df, height=360, ysuffix="%")  # one line per country
    ui.chart(fig, key="fi_sov")  # draw it
    ui.note(t("10-year government bond yields, monthly averages since 2019 (OECD): the 2022 jump marks the end of zero "  # what the chart shows
              "rates; Japan and Switzerland stay lowest.",
              "Taux des emprunts d'État à 10 ans, moyennes mensuelles depuis 2019 (OCDE) : le bond de 2022 marque la "
              "fin des taux zéro ; le Japon et la Suisse restent les plus bas."))


# Draw the Fixed income page.
def render():
    # FRED yields and bond ETF prices.
    ids = ("DGS2", "DGS5", "DGS10", "DGS20", "DGS30", "DFII10", "BAMLC0A0CMEY", "BAMLH0A0HYM2EY") + tuple(
        i for _, i in OECD_10Y)
    with st.spinner(t("Loading bond data…", "Chargement des données obligataires…")):  # loading message
        fr = data.fred(ids, start="2019-01-01")  # yields since 2019
        px = data.prices(tuple(tk for tk, _, _ in BOND_ETFS), "2y")  # bond ETFs, two years
    ui.page_header(t("Fixed income", "Obligations"),  # title and purpose
                   t("Bond maths you can play with (price, yield, duration, convexity, DV01), what a rate shock does to a "
                     "portfolio, bond ETFs and how government and corporate yields compare.",
                     "Les mathématiques obligataires en interactif (prix, taux, duration, convexité, DV01), l'effet d'un "
                     "choc de taux sur un portefeuille, les ETF obligataires et la comparaison des rendements souverains "
                     "et d'entreprises."), "fi")
    # Sections: calculator, rate shock, bond ETFs, government vs corporate, sovereign history.
    ui.section(t("Bond calculator", "Calculateur obligataire"),
               t("Defaults to a par bond at today's US 10Y yield; change any input.",
                 "Par défaut, une obligation au pair au taux 10 ans US du jour ; modifiez n'importe quel paramètre."))
    _calculator(fr)  # inputs, tiles, price–yield chart
    ui.section(t("Rate shock on benchmark Treasuries", "Choc de taux sur les Treasuries de référence"),  # rate shock
               t("Parallel shift plus an optional steepening or flattening twist.",
                 "Translation parallèle, plus une torsion facultative (pentification ou aplatissement)."))
    _scenario(fr)  # sliders, table, chart
    ui.section(t("Bond ETFs and their measured rate sensitivity", "ETF obligataires et leur sensibilité mesurée aux taux"))  # bond ETFs
    _etfs(fr, px)  # ETF table
    ui.section(t("Government vs corporate yields", "Rendements souverains et d'entreprises"))  # government vs corporate
    _govt_vs_corp(fr)  # chart and sales angle
    ui.section(t("Sovereign 10Y yields since 2019", "Taux souverains à 10 ans depuis 2019"))  # sovereign history
    _sovereign_history(fr)  # chart
    ui.source(t("FRED (Treasury yields, ICE BofA effective yields, OECD 10Y yields) · Yahoo Finance (bond ETFs). Bond maths: "  # sources
                "cas/analytics.py.",
                "FRED (taux des Treasuries, rendements effectifs ICE BofA, taux 10 ans OCDE) · Yahoo Finance (ETF "
                "obligataires). Calculs obligataires : cas/analytics.py."))
