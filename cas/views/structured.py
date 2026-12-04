"""Structured products: how the main payoffs work, what drives their coupon, and a live
Monte Carlo pricer fed with today's market (spot, volatility, rates, correlation)."""

# NumPy / pandas, Plotly and Streamlit.
import numpy as np
import pandas as pd  # tables
import plotly.graph_objects as go  # charts
import streamlit as st  # page layout and widgets

# Pricing engines (analytics), loaders, design system, language helpers.
from cas import analytics as an
from cas import data, ui  # loaders and design system
from cas.i18n import L, is_fr, t  # English / French helpers

# Underlyings: Yahoo ticker, currency, dividend yield assumption, volatility index.
UNDERLYINGS = {  # name: (Yahoo ticker, currency, dividend yield assumption %, implied-vol index or None)
    "Euro Stoxx 50": ("^STOXX50E", "EUR", 3.0, "^V2TX"),
    "S&P 500": ("^GSPC", "USD", 1.3, "^VIX"),
    "CAC 40": ("^FCHI", "EUR", 3.0, None),
    "Nikkei 225": ("^N225", "JPY", 1.8, None),
}
# Indices of the worst-of basket; flat issuer funding spread added to the discount rate.
WORST_OF = ["Euro Stoxx 50", "S&P 500", "Nikkei 225"]
FUNDING = 0.006  # flat issuer funding spread used by the vanilla-option products (60 bp)

# Display name of each product, in English and French.
PNAME = {"Autocall": ("Autocall", "Autocall"), "Phoenix": ("Phoenix", "Phoenix"), "Athena": ("Athena", "Athena"),
         "Reverse convertible": ("Reverse convertible", "Reverse convertible"), "Worst-of": ("Worst-of", "Worst-of"),
         "Digital": ("Digital", "Digitale"), "Capital protected": ("Capital protected", "Capital garanti"),
         "Credit-linked note": ("Credit-linked note", "Credit-linked note")}

# For each product: how it works, who buys it, its risks, the market parameters that set its price.
PRODUCTS = {
    "Autocall": dict(
        what=("Pays a fixed coupon per period, but only when the note is called early. On each observation date "
              "(from year 1) the note is redeemed at 100 % + accumulated coupons if the index is at or above the "
              "autocall barrier, which <b>steps down</b> each year to make an early exit more likely. If never "
              "called, capital is protected down to the protection barrier, below which the investor takes the "
              "full loss.",
              "Verse un coupon fixe par période, mais seulement si le produit est rappelé par anticipation. À chaque "
              "date de constatation (à partir de la 1re année), il est remboursé à 100 % + coupons accumulés si "
              "l'indice est au niveau de la barrière de rappel ou au-dessus ; cette barrière <b>dégressive</b> baisse "
              "chaque année pour rendre la sortie anticipée plus probable. S'il n'est jamais rappelé, le capital est "
              "protégé jusqu'à la barrière de protection, sous laquelle l'investisseur subit toute la baisse."),
        who=("Investors with a moderately bullish or flat view who accept equity downside risk below the barrier "
             "in exchange for a coupon well above bond yields.",
             "Investisseurs modérément haussiers ou neutres, qui acceptent le risque de baisse des actions sous la "
             "barrière en échange d'un coupon bien supérieur aux rendements obligataires."),
        risks=[("Capital loss if the index ends below the protection barrier (loss = full index fall)",
                "Perte en capital si l'indice finit sous la barrière de protection (perte = toute la baisse de l'indice)"),
               ("Uncertain life: called early in good markets, longest when markets fall",
                "Durée incertaine : rappel rapide quand les marchés montent, durée maximale quand ils baissent"),
               ("Issuer credit risk (the note is an unsecured bond of the bank)",
                "Risque de crédit de l'émetteur (le produit est une obligation non garantie de la banque)"),
               ("Liquidity: secondary prices quoted by the issuer only",
                "Liquidité : prix sur le marché secondaire cotés par l'émetteur seulement")],
        params=("Coupon rises with <b>volatility</b> (the investor sells a down-and-in put), with <b>rates</b> "
                "(cheaper zero-coupon) and <b>dividends</b> (lower forward), and with the issuer's "
                "<b>funding spread</b>; it falls with a lower protection barrier.",
                "Le coupon monte avec la <b>volatilité</b> (l'investisseur vend un put down-and-in), avec les "
                "<b>taux</b> (zéro-coupon moins cher), avec les <b>dividendes</b> (forward plus bas) et avec le "
                "<b>spread de financement</b> de l'émetteur ; il baisse si la barrière de protection est plus basse.")),
    "Phoenix": dict(
        what=("Pays a <b>conditional coupon</b> on each date the index is above the coupon barrier (e.g. 70 %), "
              "with a <b>memory</b> effect: missed coupons are paid later if the index recovers. Called early at "
              "100 % if above the autocall barrier. At maturity, capital is protected down to the protection barrier.",
              "Verse un <b>coupon conditionnel</b> à chaque date où l'indice est au-dessus de la barrière de coupon "
              "(par exemple 70 %), avec un <b>effet mémoire</b> : les coupons manqués sont versés plus tard si "
              "l'indice remonte. Rappel anticipé à 100 % au-dessus de la barrière de rappel. À l'échéance, le capital "
              "est protégé jusqu'à la barrière de protection."),
        who=("Income-seeking investors (private banks, insurers' unit-linked) who want regular coupons even in "
             "moderately falling markets.",
             "Investisseurs en quête de revenus (banques privées, unités de compte des assureurs) qui veulent des "
             "coupons réguliers, même dans des marchés en baisse modérée."),
        risks=[("Coupons stop below the coupon barrier", "Plus de coupon sous la barrière de coupon"),
               ("Capital loss below the protection barrier", "Perte en capital sous la barrière de protection"),
               ("Issuer credit risk", "Risque de crédit de l'émetteur"),
               ("Early call caps the upside: reinvestment risk",
                "Le rappel anticipé plafonne le gain : risque de réinvestissement")],
        params=("The investor is short a down-and-in put and short digital options (coupon barrier). Higher vol, a "
                "lower forward (dividends) and higher rates → higher coupon; memory and a low coupon barrier cost "
                "coupon.",
                "L'investisseur est vendeur d'un put down-and-in et d'options digitales (barrière de coupon). Vol "
                "plus élevée, forward plus bas (dividendes) et taux plus hauts → coupon plus élevé ; l'effet mémoire "
                "et une barrière de coupon basse coûtent du coupon.")),
    "Athena": dict(
        what=("The classic French autocall: a fixed <b>snowball</b> coupon that accumulates and is paid only on "
              "early redemption (index ≥ 100 % of the initial level on an observation date) or at maturity if the "
              "final level is above 100 %. Capital protected at maturity down to the protection barrier.",
              "L'autocall classique du marché français : un coupon fixe <b>cumulatif</b> (effet boule de neige), "
              "versé seulement en cas de rappel anticipé (indice ≥ 100 % du niveau initial à une date de "
              "constatation) ou à l'échéance si le niveau final dépasse 100 %. Capital protégé à l'échéance jusqu'à "
              "la barrière de protection."),
        who=("Retail and private-banking clients with a flat-to-bullish view: the coupon is high because nothing is "
             "paid in falling markets.",
             "Clients particuliers et de banque privée neutres à haussiers : le coupon est élevé parce que rien "
             "n'est versé quand les marchés baissent."),
        risks=[("No coupon at all if the index stays below its initial level",
                "Aucun coupon si l'indice reste sous son niveau initial"),
               ("Capital loss below the barrier", "Perte en capital sous la barrière"),
               ("Issuer credit risk", "Risque de crédit de l'émetteur"),
               ("Long life in bear markets", "Durée longue en marché baissier")],
        params=("Same drivers as the autocall: vol, rates, dividends, funding spread, barrier levels.",
                "Mêmes déterminants que l'autocall : volatilité, taux, dividendes, spread de financement, niveaux "
                "des barrières.")),
    "Reverse convertible": dict(
        what=("Pays a <b>guaranteed coupon</b> whatever happens. At maturity the investor receives 100 % unless the "
              "index has fallen below the barrier: then the note pays the index performance (the investor 'buys' "
              "the index at the strike). Economically: a bond + a short put.",
              "Verse un <b>coupon garanti</b> quoi qu'il arrive. À l'échéance, l'investisseur reçoit 100 % sauf si "
              "l'indice est passé sous la barrière : le produit paie alors la performance de l'indice "
              "(l'investisseur « achète » l'indice au strike). Économiquement : une obligation + un put vendu."),
        who=("Investors who are ready to own the index at a lower level and want certain income meanwhile.",
             "Investisseurs prêts à détenir l'indice à un niveau plus bas et qui veulent un revenu certain en "
             "attendant."),
        risks=[("Full downside below the barrier", "Toute la baisse sous la barrière"),
               ("Upside capped at the coupon", "Gain plafonné au coupon"),
               ("Issuer credit risk", "Risque de crédit de l'émetteur")],
        params=("The coupon is the bond yield plus the put premium: it rises with vol and rates, and falls with a "
                "lower barrier.",
                "Le coupon = rendement obligataire + prime du put : il monte avec la volatilité et les taux, et "
                "baisse si la barrière est plus basse.")),
    "Worst-of": dict(
        what=("A Phoenix written on a <b>basket of three indices</b>: coupons, early call and capital protection all "
              "depend on the <b>worst-performing</b> index. Three ways to lose instead of one, so the coupon is "
              "much higher.",
              "Un Phoenix sur un <b>panier de trois indices</b> : coupons, rappel anticipé et protection du capital "
              "dépendent tous de l'indice <b>le moins performant</b>. Trois façons de perdre au lieu d'une, donc un "
              "coupon nettement plus élevé."),
        who=("Yield-seekers comfortable with the risk that any one of several markets falls sharply.",
             "Investisseurs en quête de rendement qui acceptent le risque qu'un seul des marchés chute fortement."),
        risks=[("The worst performer drives everything: diversification works against the investor",
                "Le moins performant décide de tout : la diversification joue contre l'investisseur"),
               ("Higher probability of capital loss than a single-index note",
                "Probabilité de perte en capital plus élevée qu'avec un seul indice"),
               ("Correlation risk", "Risque de corrélation"),
               ("Issuer credit risk", "Risque de crédit de l'émetteur")],
        params=("Lower <b>correlation</b> between the indices → a worse 'worst' → higher coupon. The bank is long "
                "correlation; desks hedge this 'correlation book' carefully.",
                "<b>Corrélation</b> plus faible entre les indices → un « pire » encore pire → coupon plus élevé. La "
                "banque est acheteuse de corrélation ; les desks couvrent ce « livre de corrélation » avec soin.")),
    "Digital": dict(
        what=("Capital-protected note paying a fixed coupon only if the index ends at or above a strike level at "
              "maturity (binary payoff); otherwise 100 % is returned without coupon.",
              "Produit à capital garanti qui verse un coupon fixe seulement si l'indice finit au niveau du strike ou "
              "au-dessus à l'échéance (gain binaire) ; sinon, 100 % est remboursé sans coupon."),
        who=("Cautious investors who want 100 % capital back plus a bet on the market not falling.",
             "Investisseurs prudents qui veulent récupérer 100 % du capital et parier sur un marché qui ne baisse pas."),
        risks=[("All-or-nothing coupon", "Coupon tout ou rien"),
               ("Issuer credit risk", "Risque de crédit de l'émetteur"),
               ("Opportunity cost: zero return if the condition fails",
                "Coût d'opportunité : rendement nul si la condition n'est pas remplie")],
        params=("Budget = 100 − fees − zero-coupon bond; the coupon = budget ÷ price of the digital. Higher rates "
                "→ bigger budget → higher coupon.",
                "Budget = 100 − frais − obligation zéro-coupon ; coupon = budget ÷ prix de la digitale. Taux plus "
                "élevés → budget plus grand → coupon plus élevé.")),
    "Capital protected": dict(
        what=("A zero-coupon bond guaranteeing the protected amount at maturity, plus a call option on the index. "
              "The <b>participation rate</b> is how much of the index rise the investor gets.",
              "Une obligation zéro-coupon qui garantit le montant protégé à l'échéance, plus une option d'achat "
              "(call) sur l'indice. Le <b>taux de participation</b> est la part de la hausse de l'indice que reçoit "
              "l'investisseur."),
        who=("Conservative investors (life insurance, retail) who want equity upside without capital risk.",
             "Investisseurs prudents (assurance vie, particuliers) qui veulent profiter de la hausse des actions "
             "sans risque sur le capital."),
        risks=[("Return can be zero (no rise in the index)", "Le rendement peut être nul (indice sans hausse)"),
               ("Issuer credit risk", "Risque de crédit de l'émetteur"),
               ("Participation is low when rates are low or vol is high",
                "Participation faible quand les taux sont bas ou la volatilité élevée")],
        params=("Higher <b>rates</b> → cheaper zero-coupon → more budget → higher participation. Higher <b>vol</b> "
                "→ dearer call → lower participation. A cap or a lower protection buys more participation.",
                "<b>Taux</b> plus élevés → zéro-coupon moins cher → plus de budget → participation plus forte. "
                "<b>Volatilité</b> plus élevée → call plus cher → participation plus faible. Un plafond (cap) ou une "
                "protection plus basse achètent de la participation.")),
    "Credit-linked note": dict(
        what=("A note that pays a coupon above the risk-free rate in exchange for taking the default risk of a "
              "reference entity: if it defaults, the note stops and repays only the recovery value. "
              "Economically: a bond + a sold CDS.",
              "Un titre qui verse un coupon supérieur au taux sans risque en échange du risque de défaut d'une "
              "entité de référence : en cas de défaut, le produit s'arrête et ne rembourse que la valeur de "
              "recouvrement. Économiquement : une obligation + un CDS vendu."),
        who=("Investors who want credit exposure to a name in a format (currency, maturity) not available in the "
             "bond market.",
             "Investisseurs qui veulent une exposition au crédit d'un émetteur dans un format (devise, maturité) "
             "absent du marché obligataire."),
        risks=[("Loss of (1 − recovery) on default of the reference entity",
                "Perte de (1 − taux de recouvrement) en cas de défaut de l'entité de référence"),
               ("Issuer credit risk on top", "Risque de crédit de l'émetteur en plus"),
               ("Liquidity", "Liquidité")],
        params=("Coupon ≈ risk-free rate + CDS spread of the reference entity (− fees). Default probability over the "
                "life ≈ 1 − exp(−spread ÷ (1 − recovery) × T).",
                "Coupon ≈ taux sans risque + spread CDS de l'entité de référence (− frais). Probabilité de défaut sur "
                "la durée ≈ 1 − exp(−spread ÷ (1 − recouvrement) × T).")),
}

# Data and model caveats by product (shown at the bottom of the page).
CAVEATS = {
    "_equity": ("Teaching pricer: lognormal model with flat volatility (no smile, no stochastic vol), constant "
                "dividends, European protection barrier, no quanto adjustment for the worst-of. Real desk prices "
                "differ, mainly through skew, which makes the down-and-in put the investor sells dearer.",
                "Pricer pédagogique : modèle lognormal à volatilité constante (ni smile, ni volatilité stochastique), "
                "dividendes constants, barrière de protection européenne, pas d'ajustement quanto pour le worst-of. "
                "Les prix réels d'un desk diffèrent, surtout à cause du skew, qui renchérit le put down-and-in vendu "
                "par l'investisseur."),
    "Digital": ("Black-Scholes with flat volatility. A digital is close to a tight call spread, so the volatility "
                "skew changes its price noticeably: real coupons differ from this flat-vol figure.",
                "Black-Scholes à volatilité constante. Une digitale ressemble à un call spread très serré : le skew de "
                "volatilité modifie donc nettement son prix, et les coupons réels diffèrent de ce chiffre."),
    "Capital protected": ("Black-Scholes with flat volatility and a flat issuer funding spread of 60 bp; real "
                          "participation also depends on the skew (for capped notes) and on the issuer's own curve.",
                          "Black-Scholes à volatilité constante et spread de financement de l'émetteur fixé à 60 bp ; "
                          "la participation réelle dépend aussi du skew (produits plafonnés) et de la courbe propre de "
                          "l'émetteur."),
    "Credit-linked note": ("Flat hazard rate and constant recovery; ignores the issuer's own default risk, the "
                           "correlation between issuer and reference entity, and the CDS–bond basis.",
                           "Intensité de défaut constante et taux de recouvrement fixe ; ignore le risque de défaut de "
                           "l'émetteur lui-même, la corrélation entre émetteur et entité de référence, et la base "
                           "CDS–obligation."),
}


# Number with a decimal comma in French.
def _num(x) -> str:
    """Plain number for widget labels and axis categories (decimal comma in French)."""
    s = f"{x:g}"  # shortest form: 5, 0.5
    return s.replace(".", ",") if is_fr() else s  # 0,5 in French


# '5y' / '5 ans' on chart axes.
def _years(x) -> str:
    return t(f"{_num(x)}y", f"{_num(x)} an" + ("s" if x >= 2 else ""))


# '5 years' / '5 ans' in sentences.
def _dur(T) -> str:
    """Maturity in words: 1 year / 0,5 an / 2 ans."""
    return t(f"{_num(T)} year" + ("s" if T > 1 else ""), f"{_num(T)} an" + ("s" if T >= 2 else ""))  # plural only from 2 in French, above 1 in English


# Hex colour → rgba with transparency (for shaded areas).
def _rgba(hex_colour: str, alpha: float) -> str:
    h = hex_colour.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"  # red, green, blue from the hex code, plus transparency


# Risk-neutral Monte Carlo paths of the underlyings' performance on the observation dates (cached).
@st.cache_data(show_spinner=False, max_entries=48)
def _paths(n_assets: int, vols: tuple, rho: float, r: float, q: tuple, T: float, freq: int, n_paths: int = 20000):
    return an.simulate_performance(n_assets, np.array(vols), rho, r, np.array(q), T, freq, n_paths=n_paths)


# Market inputs: spot, volatility, dividend, currency per underlying; correlation; rate curves.
def _market(px: pd.DataFrame, fr: dict, ecb: pd.DataFrame) -> dict:
    out = {}
    # For each underlying...
    for nm, (tk, ccy, dy, vix) in UNDERLYINGS.items():
        s = data.col(px, tk)
        if s.empty:  # no price
            continue  # skip this underlying
        # ...3-month realised vol...
        rv = float(np.log(s).diff().iloc[-63:].std() * np.sqrt(252) * 100)
        iv = np.nan  # no implied vol yet
        # ...implied vol from its volatility index (VIX, VSTOXX...) if it is recent...
        if vix:
            v = data.col(px, vix)
            # only a fresh vol index (VSTOXX on Yahoo sometimes stops updating)
            if not v.empty and (s.index[-1] - v.index[-1]).days <= 7:
                iv = float(v.iloc[-1])
        # ...else realised vol + 10 % (implied usually trades above realised).
        vol = iv if np.isfinite(iv) else rv * 1.1  # implied usually trades above realised
        out[nm] = dict(spot=float(s.iloc[-1]), date=s.index[-1], ccy=ccy, q=dy, vol=round(vol, 1),  # spot, date, currency, dividend, vol and where the vol comes from
                       vol_src=(t(f"implied ({vix.lstrip('^')} index)", f"implicite (indice {vix.lstrip('^')})")
                                if np.isfinite(iv) else t("3M realised × 1.1 (proxy)", "réalisée 3M × 1,1 (approximation)")))
    # Correlation of weekly returns of the three worst-of indices over one year.
    rets = pd.DataFrame({n: np.log(data.col(px, UNDERLYINGS[n][0])).resample("W-FRI").last().diff()
                         for n in WORST_OF if n in out}).dropna()
    if rets.shape[1] == 3 and len(rets) > 20:  # all three indices and enough weeks
        c = rets.iloc[-52:].corr().to_numpy()  # last 52 weeks
        out["_rho"] = float(c[np.triu_indices_from(c, 1)].mean())  # average of the three pairwise correlations
    # Rate curves: US Treasuries (FRED) and euro AAA (ECB).
    out["_curves"] = {"USD": {y: data.last(fr.get(i)) for y, i in ((1, "DGS1"), (2, "DGS2"), (3, "DGS3"), (5, "DGS5"),
                                                                       (7, "DGS7"), (10, "DGS10"))},
                      "EUR": {an.TENOR_YEARS[k]: data.last(data.col(ecb, k)) for k in ecb.columns}}
    return out  # market inputs


# Rate of the product's currency for its maturity, interpolated on the curve.
def _rate(mkt: dict, ccy: str, T: float) -> float:
    if ccy == "JPY":
        return 1.25  # no free JGB curve: rough 1-10y average, see the caveat
    # Curve points available; USD curve as a fallback.
    curve = {k: v for k, v in mkt["_curves"].get(ccy, {}).items() if np.isfinite(v)}
    if not curve:  # no point for this currency
        curve = {k: v for k, v in mkt["_curves"]["USD"].items() if np.isfinite(v)} or {1: 4.0}
    ks = sorted(curve)  # maturities in years
    return float(np.interp(T, ks, [curve[k] for k in ks]))  # linear interpolation at T


# Name of the curve used, for the term sheet.
def _rate_src(ccy: str) -> str:
    return {"USD": t("US Treasury curve", "courbe des bons du Trésor US"),
            "EUR": t("euro AAA curve (ECB)", "courbe AAA de la zone euro (BCE)"),
            "JPY": t("fixed assumption", "hypothèse fixe")}[ccy]


# Example term sheet table.
def _term_sheet(rows: list[tuple[str, str]]):
    ui.show(ui.html_table([t("Example term sheet", "Exemple de term sheet"), ""],
                          [[f"<b>{ui.esc(a)}</b>", b] for a, b in rows]))


# Payoff at maturity against the final level of the underlying, with barriers and the 'hold the index' line.
def _payoff_chart(x, y, barriers: list[tuple[float, str]], title: str, key: str):
    fig = go.Figure(go.Scatter(x=x * 100, y=y, mode="lines", line=dict(color=ui.ASSET["struct"][1], width=2.6),
                               name=t("Note", "Produit"),
                               hovertemplate=t("final level", "niveau final") + " %{x:.0f}% → "
                                             + t("redemption", "remboursement") + " %{y:.1f}%<extra></extra>"))
    fig.add_trace(go.Scatter(x=x * 100, y=x * 100, mode="lines", line=dict(color=ui.AXIS, width=1.4),  # grey line = holding the index
                             name=t("Index itself", "Indice seul"),
                             hovertemplate=t("index", "indice") + " %{y:.0f}%<extra></extra>"))
    for i, (b, lab) in enumerate(sorted(barriers)):  # one vertical line per barrier
        fig.add_vline(x=b * 100, line=dict(color=ui.MUTED, width=1), annotation_text=lab,  # with its label
                      annotation_position="top left" if i == 0 else "top right",
                      annotation_font=dict(size=10, color=ui.INK2))
    ui.style(fig, height=300, legend=False, hover="closest",  # axis titles
             xtitle=t("final level of the underlying (% of initial)", "niveau final du sous-jacent (% du niveau initial)"),
             ytitle=t("paid at maturity (% of nominal)", "versé à l'échéance (% du nominal)"))
    ui.chart(fig, key=key)  # draw it
    ui.note(title)  # sentence under the chart


# 0.6 → '60%'.
def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


# Autocall, Phoenix, Athena, worst-of: inputs, Monte Carlo fair coupon, payoff, call probabilities, sensitivities.
def _autocall_family(product: str, mkt: dict):
    worst = product == "Worst-of"
    # One underlying, or the three indices of the worst-of basket.
    names = WORST_OF if worst else [st.selectbox(t("Underlying", "Sous-jacent"), [n for n in UNDERLYINGS if n in mkt],
                                                 key="sp_und")]
    # No prices: say so.
    if any(n not in mkt for n in names):
        ui.insight("warn", t("Underlying prices unavailable.", "Cours des sous-jacents indisponibles."))
        return names  # stop
    ccy = mkt[names[0]]["ccy"] if not worst else "EUR"  # currency of the product (euro for the worst-of)
    # Product inputs: maturity, observation frequency, protection barrier, fees.
    c = st.columns(4)
    T = c[0].select_slider(t("Maturity (years)", "Maturité (années)"), [1, 2, 3, 4, 5, 6, 8, 10], value=5, key="sp_T")  # maturity
    freq = c[1].selectbox(t("Observation", "Constatation"), [4, 2, 1], key="sp_freq",  # observations per year
                          format_func=lambda f: {4: t("Quarterly", "Trimestrielle"), 2: t("Semi-annual", "Semestrielle"),
                                                 1: t("Annual", "Annuelle")}[f])
    prot = c[2].slider(t("Protection barrier (%)", "Barrière de protection (%)"), 40, 100, 60, 5, key="sp_prot") / 100  # capital protection barrier
    fees = c[3].slider(t("Fees / margin (%)", "Frais / marge (%)"), 0.0, 5.0, 2.0, 0.25, key="sp_fees")  # fees and margin taken at issue
    # Autocall barrier, step-down (autocall) or coupon barrier and memory (Phoenix, worst-of), funding spread.
    c = st.columns(4)
    ac = c[0].slider(t("Autocall barrier (%)", "Barrière de rappel (%)"), 70, 120, 100, 5, key="sp_ac") / 100  # autocall barrier
    step = 0.0  # no step-down by default
    cb = ac  # coupon barrier = autocall barrier by default
    if product == "Autocall":  # step-down only for the autocall
        step = c[1].slider(t("Step-down per year (pts)", "Dégressivité par an (pts)"), 0, 10, 5, 1, key="sp_step") / 100  # barrier falls by this much each year
    if product in ("Phoenix", "Worst-of"):  # coupon barrier for conditional-coupon products
        cb = c[1].slider(t("Coupon barrier (%)", "Barrière de coupon (%)"), 40, 100, 70, 5, key="sp_cb") / 100  # coupon barrier
    memory = product in ("Phoenix", "Worst-of") and c[2].toggle(t("Memory coupon", "Effet mémoire"), True, key="sp_mem")  # memory switch (on by default)
    fund = c[3].slider(t("Issuer funding spread (bp)", "Spread de financement de l'émetteur (pb)"), 0, 200, 60, 10,  # issuer funding spread over the government curve
                       key="sp_fund") / 1e4
    # Volatility of each underlying (pre-filled from the market) and the basket correlation.
    vols = []
    vcols = st.columns(4)  # one vol input per underlying (+ correlation)
    for i, n in enumerate(names):  # each underlying
        vols.append(vcols[i].number_input(f"Vol {n} (%)", 5.0, 80.0, float(mkt[n]["vol"]), 0.5, key=f"sp_vol_{n}",  # vol in decimals
                                          help=t("Default: ", "Par défaut : ") + mkt[n]["vol_src"]) / 100)
    rho = 1.0  # single underlying: correlation irrelevant
    if worst:  # basket: correlation input
        rho = vcols[-1].slider(t("Correlation", "Corrélation"), -0.2, 1.0, float(round(mkt.get("_rho", 0.6), 2)), 0.05,  # default = measured average correlation
                               key="sp_rho",
                               help=t("Default: average pairwise correlation of weekly returns over the last year",
                                      "Par défaut : corrélation moyenne deux à deux des rendements hebdomadaires sur "
                                      "un an"))
    # Rate of the currency, dividend yields, simulated paths.
    r = _rate(mkt, ccy, T) / 100
    q = tuple(UNDERLYINGS[n][2] / 100 for n in names)  # dividend yields in decimals
    times, perf = _paths(len(names), tuple(vols), rho, r, q, float(T), freq)  # 20,000 cached paths
    # Autocall barrier on each date (with the step-down, floored at the protection barrier).
    first_call = freq
    years_idx = np.floor((np.arange(1, len(times) + 1) - 1) / freq)  # years elapsed at each observation
    # Autocall: step-down, floored at protection; others: flat.
    barriers = np.maximum(ac - step * np.maximum(years_idx, 0), prot) if product == "Autocall" else np.full(len(times), ac)
    # Phoenix pays conditional coupons; Athena accumulates them until the call.
    kind = "phoenix" if product in ("Phoenix", "Worst-of") else "athena"
    # Expected discounted cash flows per unit of coupon, discounted at rate + funding spread.
    eng = an.autocall_engine(perf, times, r + fund, kind, barriers, cb, prot, first_call=first_call, memory=memory)
    # Coupon that makes the note worth 100 − fees at issue.
    target = 100 - fees
    cpn = an.fair_coupon(eng, target)  # fair coupon, % a year
    # Result tiles: coupon, expected life, probabilities of call and of capital loss.
    ui.kpi_grid([
        ui.kpi(t("Fair coupon", "Coupon théorique"), f"{cpn:.2f}%",
               sub=t("per year, paid as per the product rules", "par an, versé selon les règles du produit"), asset="struct"),
        ui.kpi(t("Probability of early call", "Probabilité de rappel anticipé"),
               f"{eng['call_prob'][:-1].sum() * 100:.0f}%", sub=t("before maturity", "avant l'échéance"), asset="struct"),
        ui.kpi(t("Expected life", "Durée de vie espérée"), f"{eng['expected_life']:.1f} " + t("y", "ans"),
               sub=t(f"of {T} years maximum", f"sur {T} ans maximum"), asset="struct"),
        ui.kpi(t("Probability of capital loss", "Probabilité de perte en capital"), f"{eng['loss_prob'] * 100:.1f}%",
               sub=t("final level below protection", "niveau final sous la protection") if not worst else
               t("worst below protection at maturity", "le pire sous la protection à l'échéance"), asset="struct"),
        ui.kpi(t("Average loss if loss", "Perte moyenne en cas de perte"), f"{eng['loss_given_loss']:.0f}%",
               sub=t("of nominal", "du nominal"), asset="struct"),
    ], min_width=170)
    ui.note(t(f"Monte Carlo, 20,000 risk-neutral paths: coupon that makes the note worth {target:.2f}% of nominal "  # method
              f"(issue price 100 % − fees), discounting at the {ccy} rate {r * 100:.2f}% ({_rate_src(ccy)}) + funding "
              f"{fund * 1e4:.0f} bp.",
              f"Monte Carlo, 20,000 trajectoires risque neutre : coupon qui fait valoir le produit {target:.2f}% du "
              f"nominal (prix d'émission 100 % − frais), actualisé au taux {ccy} {r * 100:.2f}% ({_rate_src(ccy)}) + "
              f"financement {fund * 1e4:.0f} bp."))
    # Payoff at maturity (left) and call / coupon probability on each date (right).
    g1, g2 = st.columns(2)
    with g1:  # payoff column
        x = np.linspace(0, 1.6, 321)
        if kind == "athena":  # Athena: coupons paid only above the final barrier
            y = np.where(x >= barriers[-1], 100 + cpn * T, np.where(x >= prot, 100, 100 * x))  # redemption by final level
            bars = [(prot, t("protection", "protection") + f" {_pct(prot)}"),  # barrier lines
                    (barriers[-1], t("final barrier", "barrière finale") + f" {_pct(barriers[-1])}")]
        else:
            y = np.where(x >= prot, 100, 100 * x) + np.where(x >= cb, cpn / freq, 0)  # Phoenix: protection plus the last coupon if above its barrier
            bars = ([(prot, t("protection", "protection") + f" {_pct(prot)}"),  # one or two barrier lines
                     (cb, t("coupon", "coupon") + f" {_pct(cb)}")] if abs(cb - prot) > 0.04 else
                    [(prot, t("barrier", "barrière") + f" {_pct(prot)}")])
        _payoff_chart(x, y, bars,  # draw it
                      t("Redemption at maturity if the note was never called"
                        + (" (worst of the three indices)" if worst else "") + "; grey line = the index itself.",
                        "Remboursement à l'échéance si le produit n'a jamais été rappelé"
                        + (" (le pire des trois indices)" if worst else "") + " ; ligne grise = l'indice lui-même."),
                      f"sp_pay_{product}")
    with g2:  # probability column
        lab = [_years(x) for x in times]  # date labels
        fig = go.Figure(go.Bar(x=lab, y=eng["call_prob"] * 100, marker=dict(color=ui.ASSET["struct"][1], cornerradius=3),  # call probability by date
                               name=t("Called on this date", "Rappel à cette date"),
                               hovertemplate="%{x} : %{y:.1f}%<extra></extra>" if is_fr()
                               else "%{x}: %{y:.1f}%<extra></extra>"))
        if kind == "phoenix":  # add the coupon probability line
            fig.add_trace(go.Scatter(x=lab, y=eng["coupon_prob"] * 100, mode="lines+markers",  # coupon probability
                                     name=t("Coupon paid", "Coupon versé"), line=dict(color=ui.SERIES[0], width=2)))
        ui.style(fig, height=300, ysuffix="%", hover="x unified", legend=kind == "phoenix")  # % axis
        ui.chart(fig, key=f"sp_call_{product}")  # draw it
        ui.note(t("Probability that the note is called on each observation date"  # what it shows
                  + (" and that a coupon is paid there." if kind == "phoenix" else "."),
                  "Probabilité que le produit soit rappelé à chaque date de constatation"
                  + (" et qu'un coupon y soit versé." if kind == "phoenix" else ".")))
    # Term sheet.
    obs = {4: t("quarterly", "trimestrielle"), 2: t("semi-annual", "semestrielle"), 1: t("annual", "annuelle")}[freq]
    if kind == "phoenix":  # conditional coupon text
        coupon_txt = t(f"{cpn:.2f}% a year, paid if {'the worst' if worst else 'the index'} ≥ {_pct(cb)}"
                       + (" with memory" if memory else ""),
                       f"{cpn:.2f}% par an, versé si " + ("le pire indice" if worst else "l'indice") + f" ≥ {_pct(cb)}"
                       + (" avec effet mémoire" if memory else ""))
    else:
        coupon_txt = t(f"{cpn:.2f}% a year, accumulated, paid on call", f"{cpn:.2f}% par an, cumulé, versé au rappel")  # accumulated coupon text
    _term_sheet([(t("Underlying", "Sous-jacent"), " / ".join(names) + (" (worst-of)" if worst else "")),  # underlying, strike, barriers, coupon, observations, maturity, redemption
                 (t("Initial level (strike)", "Niveau initial (strike)"),
                  " · ".join(f"{mkt[n]['spot']:,.2f}" for n in names) + " = 100 %"),
                 (t("Currency / issue price", "Devise / prix d'émission"), f"{ccy} · 100 %"),
                 (t("Maturity", "Maturité"), _dur(T)),
                 (t("Observation", "Constatation"), t(f"{obs}, first call after 1 year",
                                                      f"{obs}, premier rappel possible après 1 an")),
                 (t("Autocall barrier", "Barrière de rappel"),
                  _pct(ac) + (t(f", stepping down {_pct(step)} a year (floor {_pct(prot)})",
                                f", en baisse de {_pct(step)} par an (plancher {_pct(prot)})") if step else "")),
                 (t("Coupon", "Coupon"), coupon_txt),
                 (t("Protection barrier", "Barrière de protection"),
                  t(f"{_pct(prot)} at maturity (European)", f"{_pct(prot)} à l'échéance (européenne)")),
                 (t("Market inputs", "Données de marché"),
                  f"vol {' / '.join(f'{v * 100:.1f}%' for v in vols)}, " + t("rate", "taux") + f" {r * 100:.2f}%"
                  + ((", " + t("correlation", "corrélation") + f" {rho:.2f}") if worst else ""))])
    # What drives the coupon: volatility (left), and correlation or rate (right).
    ui.section(t("What drives the coupon", "Ce qui détermine le coupon"),
               t("Fair coupon recomputed for other volatilities" + (" and correlations." if worst else " and rates."),
                 "Coupon théorique recalculé pour d'autres volatilités"
                 + (" et corrélations." if worst else " et d'autres taux.")))
    s1, s2 = st.columns(2)  # vol left, correlation or rate right
    with s1:
        # Re-price with the volatilities scaled from 60 % to 140 %.
        vgrid = np.array([0.6, 0.8, 1.0, 1.2, 1.4])
        cps = []  # coupon for each vol scale
        for k in vgrid:  # each scale
            t2, p2 = _paths(len(names), tuple(v * k for v in vols), rho, r, q, float(T), freq, 8000)  # 8,000 paths: enough for a sensitivity
            e2 = an.autocall_engine(p2, t2, r + fund, kind, barriers, cb, prot, first_call=first_call, memory=memory)  # re-price
            cps.append(an.fair_coupon(e2, target))  # fair coupon
        fig = go.Figure(go.Scatter(x=vgrid * vols[0] * 100, y=cps, mode="lines+markers",  # coupon against vol
                                   line=dict(color=ui.ASSET["vol"][1], width=2.4), marker=dict(size=8),
                                   hovertemplate="vol %{x:.1f}% → coupon %{y:.2f}%<extra></extra>"))
        ui.style(fig, height=260, legend=False, hover="closest",  # axis titles
                 xtitle=t(f"volatility of {names[0]} (%)", f"volatilité : {names[0]} (%)"),
                 ytitle=t("fair coupon (% a year)", "coupon théorique (% par an)"))
        ui.chart(fig, key=f"sp_vol_{product}")  # draw it
        ui.note(t("Higher volatility → the put the investor sells is worth more → higher coupon (and more risk)."  # why vol raises the coupon
                  + (" All three vols move together." if worst else ""),
                  "Volatilité plus élevée → le put vendu par l'investisseur vaut plus cher → coupon plus élevé (et "
                  "plus de risque)." + (" Les trois volatilités varient ensemble." if worst else "")))
    with s2:
        # Worst-of: correlation grid; otherwise: rate ±2 %.
        if worst:
            grid = [0.2, 0.4, 0.6, 0.8, 0.95]
            xs, title = grid, t("correlation between the three indices", "corrélation entre les trois indices")  # correlation axis
        else:
            grid = [r - 0.02, r - 0.01, r, r + 0.01, r + 0.02]  # rate ±1 and ±2 points
            xs, title = [g * 100 for g in grid], t(f"{ccy} interest rate (%)", f"taux d'intérêt {ccy} (%)")  # rate axis in %
        cps = []  # coupon for each point
        for g in grid:  # each point
            rr, rh = (r, g) if worst else (g, rho)  # vary correlation (worst-of) or rate
            t2, p2 = _paths(len(names), tuple(vols), rh, rr, q, float(T), freq, 8000)  # 8,000 paths
            e2 = an.autocall_engine(p2, t2, rr + fund, kind, barriers, cb, prot, first_call=first_call, memory=memory)  # re-price
            cps.append(an.fair_coupon(e2, target))  # fair coupon
        fig = go.Figure(go.Scatter(x=xs, y=cps, mode="lines+markers", line=dict(color=ui.ASSET["rates"][1], width=2.4),  # coupon against correlation or rate
                                   marker=dict(size=8), hovertemplate="%{x:.2f} → coupon %{y:.2f}%<extra></extra>"))
        ui.style(fig, height=260, legend=False, hover="closest", xtitle=title,  # axis titles
                 ytitle=t("fair coupon (% a year)", "coupon théorique (% par an)"))
        ui.chart(fig, key=f"sp_r_{product}")  # draw it
        ui.note(t("Lower correlation → the worst performer is likely worse → higher coupon." if worst else  # why it moves the coupon
                  "Higher rates → cheaper zero-coupon bond and a higher forward → higher coupon.",
                  "Corrélation plus faible → le moins performant risque d'être encore plus bas → coupon plus élevé."
                  if worst else "Taux plus élevés → zéro-coupon moins cher et forward plus haut → coupon plus élevé."))
    return names  # underlyings used (for the caveats)


# Underlying selector shared by the single-underlying products.
def _underlying(mkt: dict, key: str, col) -> str:
    return col.selectbox(t("Underlying", "Sous-jacent"), [n for n in UNDERLYINGS if n in mkt], key=key)


# Reverse convertible: high coupon, capital at risk below the barrier at maturity.
def _reverse_convertible(mkt: dict):
    # Inputs: underlying, maturity, barrier, fees, vol.
    c = st.columns(5)
    nm = _underlying(mkt, "rc_und", c[0])  # underlying
    T = c[1].select_slider(t("Maturity (years)", "Maturité (années)"), [0.5, 1, 2, 3], value=1, key="rc_T", format_func=_num)  # maturity
    barrier = c[2].slider(t("Barrier (% of initial, at maturity)", "Barrière (% du niveau initial, à l'échéance)"),  # barrier at maturity
                          50, 100, 70, 5, key="rc_bar") / 100
    fees = c[3].slider(t("Fees (%)", "Frais (%)"), 0.0, 3.0, 1.0, 0.25, key="rc_fees")  # fees
    vol = c[4].number_input("Vol (%)", 5.0, 80.0, float(mkt[nm]["vol"]), 0.5, key="rc_vol",  # vol, pre-filled from the market
                            help=t("Default: ", "Par défaut : ") + mkt[nm]["vol_src"]) / 100
    # Currency rate, dividend, simulated paths.
    ccy = mkt[nm]["ccy"]
    r = _rate(mkt, ccy, T) / 100  # rate for the maturity
    q = UNDERLYINGS[nm][2] / 100  # dividend yield
    freq = 4 if T >= 1 else 2  # quarterly coupons, semi-annual under one year
    times, perf = _paths(1, (vol,), 1.0, r, (q,), float(T), freq)  # one underlying
    # Fair coupon by Monte Carlo, and the price of the ATM put for comparison.
    eng = an.reverse_convertible(perf, times, r + FUNDING, 1.0, barrier)
    cpn = an.fair_coupon(eng, 100 - fees)  # coupon that values the note at 100 − fees
    put = an.bs_price(1.0, 1.0, T, r, q, vol, "put") * 100  # ATM put in % of nominal
    # Coupon, loss probability, average loss, rate, ATM put.
    ui.kpi_grid([ui.kpi(t("Fair coupon", "Coupon théorique"), f"{cpn:.2f}%", sub=t("per year, guaranteed", "par an, garanti"),
                        asset="struct"),
                 ui.kpi(t("Probability of loss", "Probabilité de perte"), f"{eng['loss_prob'] * 100:.1f}%",
                        sub=t("final level below the barrier", "niveau final sous la barrière"), asset="struct"),
                 ui.kpi(t("Average loss if loss", "Perte moyenne en cas de perte"), f"{eng['loss_given_loss']:.0f}%",
                        sub=t("of nominal", "du nominal"), asset="struct"),
                 ui.kpi(t(f"{ccy} rate", f"Taux {ccy}"), f"{r * 100:.2f}%",
                        sub=t(f"{_years(T)} point, {_rate_src(ccy)}", f"point {_years(T)}, {_rate_src(ccy)}"), asset="rates"),
                 ui.kpi(t("ATM put (no barrier)", "Put ATM (sans barrière)"), f"{put:.2f}%",
                        sub=t("Black-Scholes value, for comparison", "valeur Black-Scholes, pour comparaison"),
                        asset="deriv")],
                min_width=170)
    ui.note(t("Coupon that values the note at issue price − fees: the bond part pays the rate, the sold put the rest "  # method
              "(funding spread 60 bp).",
              "Coupon qui valorise le produit au prix d'émission − frais : la partie obligataire paie le taux, le put "
              "vendu le reste (spread de financement 60 bp)."))
    # Payoff and term sheet.
    x = np.linspace(0, 1.6, 321)
    y = np.where(x >= barrier, 100, 100 * x) + cpn * T  # redemption plus all coupons
    _payoff_chart(x, y, [(barrier, t("barrier", "barrière") + f" {_pct(barrier)}")],  # draw it
                  t("Total paid over the life (capital + all coupons) vs the final level of the index.",
                    "Total versé sur la durée de vie (capital + tous les coupons) selon le niveau final de l'indice."),
                  "rc_pay")
    _term_sheet([(t("Underlying", "Sous-jacent"), nm),  # term sheet
                 ("Strike", f"{mkt[nm]['spot']:,.2f} (100 %)"),
                 (t("Coupon", "Coupon"), t(f"{cpn:.2f}% a year, paid whatever happens",
                                           f"{cpn:.2f}% par an, versé quoi qu'il arrive")),
                 (t("Barrier", "Barrière"), t(f"{_pct(barrier)}, at maturity only", f"{_pct(barrier)}, à l'échéance seulement")),
                 (t("Maturity", "Maturité"), _dur(T)),
                 (t("Redemption", "Remboursement"),
                  t(f"100 % if final ≥ {_pct(barrier)}, else final level ÷ initial × 100 %",
                    f"100 % si niveau final ≥ {_pct(barrier)}, sinon niveau final ÷ niveau initial × 100 %"))])
    return [nm]  # underlying used


# Digital: fixed coupon paid if the final level is above a condition, capital protected.
def _digital(mkt: dict):
    c = st.columns(5)
    nm = _underlying(mkt, "dg_und", c[0])  # underlying
    T = c[1].select_slider(t("Maturity (years)", "Maturité (années)"), [1, 2, 3, 4, 5, 6, 8], value=4, key="dg_T")  # maturity
    k = c[2].slider(t("Coupon condition: final ≥ (% of initial)", "Condition de coupon : final ≥ (% du niveau initial)"),  # coupon condition
                    60, 130, 100, 5, key="dg_k") / 100
    fees = c[3].slider(t("Fees (%)", "Frais (%)"), 0.0, 4.0, 1.5, 0.25, key="dg_fees")  # fees
    vol = c[4].number_input("Vol (%)", 5.0, 80.0, float(mkt[nm]["vol"]), 0.5, key="dg_vol",  # vol, pre-filled from the market
                            help=t("Default: ", "Par défaut : ") + mkt[nm]["vol_src"]) / 100
    # Rate, dividend, issuer discount factor.
    r = _rate(mkt, mkt[nm]["ccy"], T) / 100
    q = UNDERLYINGS[nm][2] / 100  # dividend yield
    df_issuer = np.exp(-(r + FUNDING) * T)  # discount at government rate + funding spread
    # Risk-neutral probability of finishing above the condition = N(d2).
    _, d2, _, _ = an._d1d2(1.0, k, T, r, q, vol)
    prob = float(an.norm_cdf(d2))  # N(d2)
    # Budget = 100 − fees − zero-coupon bond; coupon = budget / (discount × probability).
    budget = 100 - fees - 100 * df_issuer
    coupon_total = budget / (df_issuer * prob) if prob > 0 else np.nan  # coupon paid once at maturity
    ui.kpi_grid([ui.kpi(t("Fair digital coupon", "Coupon digital théorique"), f"{coupon_total:.2f}%",  # coupon, probability, zero-coupon, budget
                        sub=t(f"paid once at maturity ({coupon_total / T:.2f}% a year)",
                              f"versé une fois à l'échéance ({coupon_total / T:.2f}% par an)"), asset="struct"),
                 ui.kpi(t("Risk-neutral probability", "Probabilité risque neutre"), f"{prob * 100:.0f}%",
                        sub=t(f"final ≥ {_pct(k)} (N(d2))", f"final ≥ {_pct(k)} (N(d2))"), asset="struct"),
                 ui.kpi(t("Zero-coupon bond", "Obligation zéro-coupon"), f"{100 * df_issuer:.2f}%",
                        sub=t(f"{_dur(T)} at {(r + FUNDING) * 100:.2f}%", f"{_dur(T)} à {(r + FUNDING) * 100:.2f}%"),
                        asset="fi"),
                 ui.kpi(t("Option budget", "Budget optionnel"), f"{budget:.2f}%",
                        sub=t("100 − fees − zero-coupon", "100 − frais − zéro-coupon"), asset="struct")], min_width=170)
    ui.note(t("Budget left after buying the zero-coupon bond (issuer rate = government rate + 60 bp funding), spent on a "  # method
              "digital paying the coupon if the condition holds.",
              "Budget restant après l'achat de l'obligation zéro-coupon (taux émetteur = taux d'État + 60 bp de "
              "financement), dépensé dans une digitale qui paie le coupon si la condition est remplie."))
    # Payoff and term sheet.
    x = np.linspace(0, 1.6, 321)
    _payoff_chart(x, np.where(x >= k, 100 + coupon_total, 100), [(k, t("condition", "condition") + f" {_pct(k)}")],  # 100 % always, plus the coupon above the condition
                  t("Paid at maturity: 100 % always, plus the coupon if the final level is at or above the condition.",
                    "Versé à l'échéance : toujours 100 %, plus le coupon si le niveau final atteint ou dépasse la "
                    "condition."),
                  "dg_pay")
    _term_sheet([(t("Underlying", "Sous-jacent"), nm),  # term sheet
                 (t("Capital protection", "Protection du capital"), t("100 % at maturity", "100 % à l'échéance")),
                 (t("Maturity", "Maturité"), _dur(T)),
                 (t("Coupon", "Coupon"),
                  t(f"{coupon_total:.2f}% if final level ≥ {_pct(k)} of {mkt[nm]['spot']:,.2f}, else 0",
                    f"{coupon_total:.2f}% si niveau final ≥ {_pct(k)} de {mkt[nm]['spot']:,.2f}, sinon 0"))])
    return [nm]  # underlying used


# Capital-protected note: zero-coupon bond + call option, participation = option budget / call price.
def _capital_protected(mkt: dict):
    c = st.columns(5)
    nm = _underlying(mkt, "cp_und", c[0])  # underlying
    T = c[1].select_slider(t("Maturity (years)", "Maturité (années)"), [2, 3, 4, 5, 6, 8, 10], value=6, key="cp_T")  # maturity
    prot = c[2].slider(t("Protection (%)", "Protection (%)"), 80, 100, 100, 5, key="cp_prot") / 100  # protection level
    cap = c[3].slider(t("Cap on performance (%; 0 = none)", "Plafond de performance (% ; 0 = aucun)"), 0, 100, 0, 5,  # cap on the performance (0 = none)
                      key="cp_cap") / 100
    vol = c[4].number_input("Vol (%)", 5.0, 80.0, float(mkt[nm]["vol"]), 0.5, key="cp_vol",  # vol, pre-filled from the market
                            help=t("Default: ", "Par défaut : ") + mkt[nm]["vol_src"]) / 100
    # Rate, dividend, fixed fees of 1.5 %.
    r = _rate(mkt, mkt[nm]["ccy"], T) / 100
    q = UNDERLYINGS[nm][2] / 100  # dividend yield
    fees = 1.5  # fees in %
    # Zero-coupon bond that returns the protected amount, and what is left for the call.
    zc = 100 * prot * np.exp(-(r + FUNDING) * T)
    budget = 100 - fees - zc  # left for the option
    # ATM call, minus an out-of-the-money call if the performance is capped (call spread).
    call = an.bs_price(1.0, 1.0, T, r, q, vol, "call") * 100
    if cap > 0:  # capped: sell a call at 1 + cap
        call -= an.bs_price(1.0, 1.0 + cap, T, r, q, vol, "call") * 100
    # Participation = budget / option price.
    part = budget / call if call > 0 else np.nan
    ui.kpi_grid([ui.kpi(t("Participation", "Participation"), f"{part * 100:.0f}%",  # participation, zero-coupon, budget, call price
                        sub=t("share of the index rise paid", "part de la hausse de l'indice versée"), asset="struct"),
                 ui.kpi(t("Zero-coupon cost", "Coût du zéro-coupon"), f"{zc:.2f}%",
                        sub=t(f"guarantees {_pct(prot)} in {_dur(T)}", f"garantit {_pct(prot)} dans {_dur(T)}"), asset="fi"),
                 ui.kpi(t("Option budget", "Budget optionnel"), f"{budget:.2f}%",
                        sub=t("after 1.5 % fees", "après 1.5 % de frais"), asset="struct"),
                 ui.kpi(t("Call price", "Prix du call"), f"{call:.2f}%",
                        sub=(t(f"ATM call spread capped at +{_pct(cap)}", f"call spread ATM plafonné à +{_pct(cap)}")
                             if cap else t("ATM call", "call ATM")), asset="deriv")], min_width=170)
    ui.note(t("Participation = option budget ÷ price of the at-the-money call (Black-Scholes with today's rate and "  # method
              "the volatility above).",
              "Participation = budget optionnel ÷ prix du call à la monnaie (Black-Scholes avec le taux du jour et la "
              "volatilité ci-dessus)."))
    # Payoff: protection + participation × (capped) performance.
    x = np.linspace(0, 2.0, 401)
    perf = np.maximum(x - 1, 0)  # index rise only
    if cap > 0:  # capped
        perf = np.minimum(perf, cap)  # rise limited to the cap
    _payoff_chart(x, 100 * prot + 100 * part * perf, [(1.0, t("initial level", "niveau initial"))],  # protection + participation × performance
                  t("Paid at maturity: the protected amount plus participation × the index rise.",
                    "Versé à l'échéance : le montant protégé plus participation × hausse de l'indice."), "cp_pay")
    ui.insight("link", t(f"With the {T}-year rate at {r * 100:.2f}%, the zero-coupon costs {zc:.1f}% and leaves "  # why rates set the participation
                         f"{budget:.1f}% for options. When rates were near zero (2020-21) the same note offered "
                         "almost no participation: capital-protected notes are a rates product as much as an "
                         "equity one.",
                         f"Avec un taux à {T} ans de {r * 100:.2f}%, le zéro-coupon coûte {zc:.1f}% et laisse "
                         f"{budget:.1f}% pour les options. Quand les taux étaient proches de zéro (2020-2021), le même "
                         "produit n'offrait presque aucune participation : un produit à capital garanti est autant un "
                         "produit de taux qu'un produit actions."),
               title=t("Why rates matter", "Pourquoi les taux comptent"))
    return [nm]  # underlying used


# Credit-linked note: coupon for taking the default risk of a reference entity.
def _cln(fr: dict, mkt: dict):
    # BBB spread as the default reference spread.
    bbb = data.last(fr.get("BAMLC0A4CBBB"))
    c = st.columns(5)  # five inputs
    T = c[0].select_slider(t("Maturity (years)", "Maturité (années)"), [1, 2, 3, 5, 7, 10], value=5, key="cln_T")  # maturity
    spread = c[1].number_input(t("Reference entity CDS spread (bp)", "Spread CDS de l'entité de référence (pb)"),  # CDS spread, the BBB spread by default
                               10.0, 2000.0, float(round(bbb * 100)) if np.isfinite(bbb) else 150.0, 5.0, key="cln_s",
                               help=t("Default: US BBB corporate spread (ICE BofA OAS)",
                                      "Par défaut : spread des entreprises US notées BBB (ICE BofA OAS)"))
    rec = c[2].slider(t("Recovery rate", "Taux de recouvrement"), 0.0, 0.8, 0.4, 0.05, key="cln_rec")  # recovery rate
    fees = c[3].slider(t("Fees (%)", "Frais (%)"), 0.0, 3.0, 1.0, 0.25, key="cln_fees")  # fees
    ccy = c[4].selectbox(t("Currency", "Devise"), ["USD", "EUR"], key="cln_ccy")  # currency
    # Rate of the chosen currency.
    r = _rate(mkt, ccy, T) / 100
    # Solve the coupon by bisection so that the expected discounted cash flows equal 100 − fees.
    lo, hi = 0.0, 0.5
    for _ in range(60):  # 60 halvings
        mid = (lo + hi) / 2
        if an.cln_value(mid, spread, rec, r, T)["value"] < 100 - fees:  # note worth less than the target: raise the coupon
            lo = mid  # coupon too low
        else:
            hi = mid  # coupon too high
    cpn = (lo + hi) / 2  # fair coupon as a decimal
    # Value, default probability and survival curve at the fair coupon.
    v = an.cln_value(cpn, spread, rec, r, T)
    ui.kpi_grid([ui.kpi(t("Fair coupon", "Coupon théorique"), f"{cpn * 100:.2f}%",  # coupon, default probability, expected loss, hazard rate
                        sub=t(f"= {ccy} rate {r * 100:.2f}% + credit, − fees",
                              f"= taux {ccy} {r * 100:.2f}% + crédit, − frais"), asset="struct"),
                 ui.kpi(t("Default probability", "Probabilité de défaut"), f"{v['pd'] * 100:.1f}%",
                        sub=t(f"over {_dur(T)} (risk-neutral)", f"sur {_dur(T)} (risque neutre)"),
                        asset="credit"),
                 ui.kpi(t("Expected loss", "Perte attendue"), f"{v['expected_loss']:.1f}%",
                        sub=t("probability × (1 − recovery)", "probabilité × (1 − recouvrement)"), asset="credit"),
                 ui.kpi(t("Hazard rate", "Intensité de défaut"), f"{v['hazard'] * 100:.2f}%",
                        sub=t("spread ÷ (1 − recovery)", "spread ÷ (1 − recouvrement)"), asset="credit")],
                min_width=170)
    ui.note(t("Coupon solved so that the expected discounted cash flows (coupons and principal if no default, "  # method
              "recovery on default) equal the issue price minus fees.",
              "Coupon calculé pour que les flux actualisés attendus (coupons et capital sans défaut, recouvrement en "
              "cas de défaut) égalent le prix d'émission moins les frais."))
    # Survival probability over the life of the note.
    colour = ui.ASSET["credit"][1]
    fig = go.Figure(go.Scatter(x=np.r_[0, v["times"]], y=np.r_[100, v["survival"] * 100], mode="lines",  # survival curve from 100 %
                               line=dict(color=colour, width=2.4), fill="tozeroy", fillcolor=_rgba(colour, 0.08),
                               hovertemplate=t("year", "année") + " %{x:.2f} : %{y:.1f}%<extra></extra>"))
    ui.style(fig, height=260, legend=False, hover="closest", xtitle=t("years", "années"),  # axis titles
             ytitle=t("survival probability (%)", "probabilité de survie (%)"))
    fig.update_yaxes(range=[max(0, 100 - v["pd"] * 300), 100.5])  # zoom on the relevant range
    ui.chart(fig, key="cln_surv")  # draw it
    ui.note(t("Probability that the reference entity has not defaulted yet, with a flat hazard rate.",  # what it shows
              "Probabilité que l'entité de référence n'ait pas encore fait défaut, avec une intensité de défaut "
              "constante."))
    # Term sheet.
    _term_sheet([(t("Reference entity", "Entité de référence"),
                  t("a BBB-rated corporate (example)", "une entreprise notée BBB (exemple)")),
                 (t("Maturity", "Maturité"), _dur(T)),
                 (t("Coupon", "Coupon"), t(f"{cpn * 100:.2f}% a year, quarterly, until maturity or a credit event",
                                           f"{cpn * 100:.2f}% par an, trimestriel, jusqu'à l'échéance ou un "
                                           "événement de crédit")),
                 (t("Credit event", "Événement de crédit"),
                  t("bankruptcy, failure to pay, restructuring (ISDA definitions)",
                    "faillite, défaut de paiement, restructuration (définitions ISDA)")),
                 (t("On a credit event", "En cas d'événement de crédit"),
                  t(f"note terminates, pays the recovery value (assumed {_pct(rec)})",
                    f"le produit s'arrête et verse la valeur de recouvrement (hypothèse {_pct(rec)})"))])


# Draw the Structured products page.
def render():
    # Index levels and volatility indices, Treasury curve and BBB spread, euro AAA curve.
    with st.spinner(t("Loading market data…", "Chargement des données de marché…")):
        px = data.prices(tuple(v[0] for v in UNDERLYINGS.values()) + tuple(v[3] for v in UNDERLYINGS.values() if v[3]),
                         "2y")
        fr = data.fred(("DGS1", "DGS2", "DGS3", "DGS5", "DGS7", "DGS10", "BAMLC0A4CBBB"), start="2025-01-01")  # Treasury curve points and BBB spread
        ecb = data.ecb_curve(("1Y", "2Y", "5Y", "7Y", "10Y"))  # euro AAA curve points
    # Market inputs used by every pricer.
    mkt = _market(px, fr, ecb)
    ui.page_header(t("Structured products", "Produits structurés"),  # title, purpose, data date
                   t("The payoffs a cross-asset sales desk distributes, how each one is built from bonds and options, "
                     "and a live pricer fed with today's spot, volatility, rates and correlation.",
                     "Les produits que distribue un desk de vente cross-asset, comment chacun se construit avec des "
                     "obligations et des options, et un pricer alimenté par le spot, la volatilité, les taux et la "
                     "corrélation du jour."), "struct")
    # Product picker, then its explanation in four boxes.
    product = st.pills(t("Product", "Produit"), list(PRODUCTS), format_func=lambda p: L(PNAME[p]), default="Phoenix",
                       key="sp_product") or "Phoenix"
    info = PRODUCTS[product]  # texts of the chosen product
    pname = L(PNAME[product])  # its name
    c1, c2 = st.columns([1, 1.15])  # two columns of boxes
    with c1:  # left column
        ui.insight("signal", L(info["what"]), title=t(f"{pname}: how it works", f"{pname} : fonctionnement"),  # how it works
                   accent=ui.ASSET["struct"][1])
        ui.insight("sales", L(info["who"]), title=t("Who buys it, and why", "Qui l'achète, et pourquoi"))  # who buys it
    with c2:  # right column
        ui.insight("read", "<ul>" + "".join(f"<li>{ui.esc(L(x))}</li>" for x in info["risks"]) + "</ul>",  # risks
                   title=t("Risks", "Risques"))
        ui.insight("link", L(info["params"]), title=t("Market parameters that set the price",  # market parameters
                                                      "Paramètres de marché qui fixent le prix"))
    # Pricer section.
    ui.section(t(f"Price a {pname.lower() if product != 'Credit-linked note' else pname} with today's market",
                 f"Pricer : {pname} avec le marché du jour"))
    # No market data: say so and stop.
    if not {k for k in mkt if not k.startswith("_")}:
        ui.insight("warn", t("Market data unavailable: the pricer needs index levels from Yahoo Finance.",
                             "Données de marché indisponibles : le pricer a besoin des niveaux d'indices de Yahoo "
                             "Finance."))
        return  # stop
    # Call the pricer of the chosen product.
    used = []
    if product in ("Autocall", "Phoenix", "Athena", "Worst-of"):  # autocall family
        used = _autocall_family(product, mkt)
    elif product == "Reverse convertible":  # reverse convertible
        used = _reverse_convertible(mkt)  # its pricer
    elif product == "Digital":  # digital
        used = _digital(mkt)  # its pricer
    elif product == "Capital protected":  # capital protected
        used = _capital_protected(mkt)  # its pricer
    else:
        _cln(fr, mkt)  # credit-linked note
    # Caveats of the product (currency, yen rate), then the sources.
    caveat = L(CAVEATS.get(product, CAVEATS["_equity"]))
    if product == "Worst-of":  # currency note for the worst-of
        caveat += t(" The worst-of is priced in euros with the euro curve for all three indices.",
                    " Le worst-of est valorisé en euros avec la courbe euro pour les trois indices.")
    elif any(mkt.get(n, {}).get("ccy") == "JPY" for n in used or []):  # yen rate note
        caveat += t(" Yen rate fixed at 1.25 % (no free JGB curve).", " Taux du yen fixé à 1.25 % (pas de courbe JGB "
                                                                      "gratuite).")
    ui.insight("warn", caveat)  # model and data limits
    ui.source(t("Yahoo Finance (index levels, VIX/VSTOXX) · FRED (US Treasury curve, BBB spread) · ECB (euro AAA curve).",  # sources
                "Yahoo Finance (niveaux d'indices, VIX/VSTOXX) · FRED (courbe des bons du Trésor US, spread BBB) · BCE "
                "(courbe AAA de la zone euro)."))
