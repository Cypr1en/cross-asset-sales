"""Macro & central banks: who sets rates, what the market expects, what the data says."""

# Dates, NumPy / pandas, Plotly and Streamlit.
from datetime import date

import numpy as np  # NaN tests
import pandas as pd  # tables indexed by date
import plotly.graph_objects as go  # charts
import streamlit as st  # page layout and widgets

# Analytics (FOMC path), loaders, reference data, design system, language helpers.
from cas import analytics as an
from cas import data, reference, ui  # loaders, central-bank and indicator data, design system
from cas.i18n import L, fdate, fmonth, is_fr, t  # English / French helpers, dates

# Central-bank names by BIS country code, their colour slot, and the label / colour of each signal.
BANK_NAMES = {"US": "Fed", "XM": ("ECB", "BCE"), "GB": "BoE", "JP": ("BoJ", "BoJ"), "CH": ("SNB", "BNS")}
BANK_SLOT = {"US": 0, "XM": 1, "GB": 2, "JP": 3, "CH": 4}  # series-colour slot of each bank
SIGNAL_STYLE = {"hawkish": (("Hawkish", "Restrictif"), "d-dn"), "dovish": (("Dovish", "Accommodant"), "d-up"),  # label and colour of each signal
                "neutral": (("Neutral", "Neutre"), "d-fl")}


# Fixed colour per central bank, the same on every chart.
def _bank_colour(area: str) -> str:
    return ui.SERIES[BANK_SLOT[area]]


# Transform a raw series as the indicator table needs: YoY %, change, % change, or thousands.
def _transform(s: pd.Series, how: str) -> pd.Series:
    s = s.dropna()
    if how == "yoy":  # index → % change over 12 months
        return data.yoy(s, 12)
    if how == "diff":  # change from the previous print
        return s.diff()
    if how in ("mom", "qoq"):  # % change from the previous print
        return s.pct_change() * 100
    if how in ("bn", "level_k"):  # thousands → millions (or billions)
        return s / 1000
    return s  # level: unchanged


# Label of the period a print covers: quarter, week or month, from the spacing of the dates.
def _period(d: pd.Timestamp, s: pd.Series) -> str:
    gaps = s.dropna().index.to_series().diff().dt.days.median() if len(s.dropna()) > 3 else 30
    if gaps and gaps > 80:  # quarterly data
        return f"{d.year} T{(d.month - 1) // 3 + 1}" if is_fr() else f"{d.year} Q{(d.month - 1) // 3 + 1}"
    if gaps and gaps < 10:  # weekly data
        return t("w/e ", "sem. au ") + fdate(d)
    return fmonth(d)  # monthly data


# Indicator source: an ECB series ('ecb:flow/key') or a FRED series already downloaded.
def _series(source: str, fr: dict) -> pd.Series:
    if source.startswith("ecb:"):
        flow, key = source[4:].split("/", 1)
        return data.ecb_series(flow, key, "2015-01-01")  # ECB series since 2015
    return fr.get(source, pd.Series(dtype=float))  # FRED series (empty if missing)


# Live policy rates: Fed target range and ECB deposit rate from FRED, BoE / BoJ / SNB from the BIS.
def _live_policy(fr: dict, bis: pd.DataFrame) -> dict:
    """Current policy rate per bank (live data; the static text is the fallback)."""
    out = {}  # bank key → (rate text, date)
    lo, hi = data.last(fr.get("DFEDTARL")), data.last(fr.get("DFEDTARU"))  # Fed target range bounds
    if np.isfinite(lo) and np.isfinite(hi):  # both bounds available
        out["fed"] = (f"{lo:.2f} – {hi:.2f} %", fdate(fr["DFEDTARU"].index[-1]))  # range and its date
    dfr = data.last(fr.get("ECBDFR"))  # ECB deposit facility rate
    if np.isfinite(dfr):  # available
        out["ecb"] = (f"{dfr:.2f} %", fdate(fr["ECBDFR"].index[-1]))  # rate and its date
    for key, area in (("boe", "GB"), ("boj", "JP"), ("snb", "CH")):  # BoE, BoJ, SNB from the BIS
        if area in bis:  # country downloaded
            s = bis[area].dropna()  # its daily rates
            if len(s):  # not empty
                out[key] = (f"{s.iloc[-1]:.2f} %", fdate(s.index[-1]))  # latest rate and date
    return out  # live rates found


# One card per central bank: head, live rate, last decision, next meeting with a countdown, mandate, outlook.
def _bank_cards(live: dict):
    today = date.today()
    cols = st.columns(5)  # one column per bank
    for colw, cb in zip(cols, reference.CENTRAL_BANKS):
        # Next meeting date and days until it.
        nxt = next((m for m in cb["meetings"] if m >= today), None)
        days = (nxt - today).days if nxt else None  # countdown in days
        # Live rate if available, else the dated static value from reference.py.
        level, when = live.get(cb["key"], (cb["level"], t("static, ", "statique, ") + fdate(reference.AS_OF)))
        nxt_txt = (f"<b>{fdate(nxt)}</b> " + t(f"(in {days} days)", f"(dans {days} jours)") if nxt else  # next meeting text
                   t("see the bank's website", "voir le site de la banque"))

        # Bold label followed by a colon (French puts a space before it).
        def lab(k: str) -> str:
            return f"<b>{k}{' :' if is_fr() else ':'}</b>"

        ui.show(  # bank card HTML in its column
            f'<div class="cas-cb" style="border-top:3px solid {_bank_colour(cb["area"])}">'
            f'<div class="bank">{ui.esc(L(cb["bank"]))}</div>'
            f'<div class="gov">{ui.esc(cb["head"])} · {ui.esc(L(cb["head_role"]))}</div>'
            f'<div class="rate">{ui.esc(level)}</div>'
            f'<div class="cas-src">{ui.esc(L(cb["instrument"]))} · {ui.esc(when)}</div>'
            f'<div class="meta">{lab(t("Last decision", "Dernière décision"))} {ui.esc(L(cb["last"]))}<br>'
            f'{lab(t("Before", "Avant"))} {ui.esc(L(cb["before"]))}<br>'
            f'{lab(t("Next decision", "Prochaine décision"))} {nxt_txt}<br>'
            f'{lab(t("Mandate", "Mandat"))} {ui.esc(L(cb["mandate"]))}<br>'
            f'{lab(t("Outlook", "Perspectives"))} {ui.esc(L(cb["outlook"]))}</div></div>', colw)


# Policy rates since 2023, one line per central bank, labelled at its last value.
def _policy_history(bis: pd.DataFrame):
    keep = [a for a in BANK_NAMES if a in bis]
    if not keep:  # no BIS data
        ui.insight("warn", t("BIS policy-rate data unavailable right now.",  # say so
                             "Les taux directeurs de la BRI sont indisponibles pour le moment."))
        return  # stop
    fig = go.Figure()  # line chart
    for a in keep:  # each bank
        s = bis[a].dropna()  # its daily policy rate
        nm = L(BANK_NAMES[a])  # its name
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=nm, mode="lines",  # step line in the bank's colour
                                 line=dict(color=_bank_colour(a), width=2, shape="hv"),
                                 hovertemplate=f"{nm}: %{{y:.2f}}%<extra></extra>"))
        fig.add_annotation(x=s.index[-1], y=s.iloc[-1], text=f" {nm} {s.iloc[-1]:.2f}%", showarrow=False,  # name and level at the end of the line
                           xanchor="left", font=dict(size=11, color=ui.INK2))
    ui.style(fig, height=340, ysuffix="%")  # % axis
    fig.update_layout(margin=dict(l=10, r=110, t=36, b=10))  # room on the right for the labels
    ui.chart(fig, key="macro_policy")  # draw it
    ui.note(t("Official policy rate of each central bank since 2023 (daily, BIS); a step up is a hike, a step down a cut.",  # how to read it
              "Taux directeur officiel de chaque banque centrale depuis 2023 (quotidien, BRI) ; une marche vers le haut "
              "est une hausse, vers le bas une baisse."))


# FOMC path implied by 30-day fed funds futures (CME FedWatch method).
def _fed_futures(fr: dict):
    # Futures curve of the ZQ contracts and today's effective fed funds rate.
    curve = data.futures_curve("ZQ", "CBT", n=15, months_ahead=0)
    effr = data.last(fr.get("DFF"))  # effective fed funds rate today
    # No futures: fall back on Treasury bills vs the policy rate, and say so.
    if curve.empty or not np.isfinite(effr):
        bills = {k: data.last(fr.get(k)) for k in ("DGS3MO", "DGS6MO", "DGS1")}
        items = ", ".join(f"{t('bill', 'bon')} {k[3:].replace('MO', 'M')} {v:.2f}% ({(v - effr) * 100:+.0f} bp)"  # bill yields and their gap to the EFFR
                          for k, v in bills.items() if np.isfinite(v) and np.isfinite(effr))
        ui.insight("warn", t("Fed funds futures are not available from Yahoo right now. Proxy: Treasury bills vs the "  # fallback reading
                             f"effective fed funds rate: {items}. A bill yield above the policy rate means the market "
                             "expects hikes over that horizon.",
                             "Les futures sur fed funds ne sont pas disponibles sur Yahoo pour le moment. Approximation : "
                             f"bons du Trésor contre le taux effectif des fed funds : {items}. Un rendement supérieur "
                             "au taux directeur signifie que le marché anticipe des hausses sur cet horizon."))
        return  # stop
    # Implied rate of each contract month = 100 − price.
    fut = {(m.year, m.month): 100 - p for m, p in zip(curve["month"], curve["price"])}
    meetings = [m for m in reference.CENTRAL_BANKS[0]["meetings"] if m >= date.today()]  # FOMC meetings from today
    # Meeting-by-meeting implied rate (see analytics.fomc_path).
    path = an.fomc_path(effr, meetings, fut)
    if path.empty:  # not enough contracts
        ui.insight("warn", t("Not enough futures contracts to build the meeting-by-meeting path.",
                             "Pas assez de contrats futures pour construire la trajectoire réunion par réunion."))
        return  # stop
    c1, c2 = st.columns([1.5, 1])  # chart left, table right
    # Left: path chart; right: table of implied rate, move and cumulative move per meeting.
    with c1:
        x = [pd.Timestamp(date.today())] + [pd.Timestamp(m) for m in path["meeting"]]
        y = [effr] + list(path["implied"])  # today's rate, then each implied rate
        fig = go.Figure(go.Scatter(x=x, y=y, mode="lines+markers", line=dict(color=ui.SERIES[0], width=2, shape="hv"),  # step chart of the path
                                   marker=dict(size=8, color=ui.SERIES[0], line=dict(color=ui.SURFACE, width=2)),
                                   name=t("Implied fed funds", "Fed funds implicite"),
                                   hovertemplate="%{x|%d %b %Y}: %{y:.3f}%<extra></extra>"))
        fig.add_hline(y=effr, line=dict(color=ui.AXIS, width=1), annotation_text=t("today", "aujourd'hui") + f" {effr:.2f}%",  # today's level
                      annotation_position="bottom right", annotation_font=dict(size=11, color=ui.INK2))
        ui.style(fig, height=300, legend=False, ysuffix="%", hover="closest")  # % axis
        ui.chart(fig, key="macro_fedpath")  # draw it
        ui.note(t("Effective fed funds rate the futures market expects after each FOMC decision (30-day fed funds "  # what it shows
                  "futures, CME FedWatch-style method).",
                  "Taux effectif des fed funds anticipé par le marché des futures après chaque décision du FOMC "
                  "(futures fed funds 30 jours, méthode de type CME FedWatch)."))
    with c2:
        rows = [[fdate(m), f"{r:.3f}%", ui.delta_html(mv, "bp"), ui.delta_html(cum, "bp"),  # meeting, implied rate, move, cumulative move, probability
                 ui.esc(an.move_probability(mv, short=True, fr=is_fr()))]
                for m, r, mv, cum in zip(path["meeting"], path["implied"], path["move_bp"], path["cum_bp"])]
        ui.show(ui.html_table([t("FOMC", "FOMC"), t("Implied", "Implicite"), t("Move", "Variation"),  # path table
                               t("Cumul.", "Cumul"), t("Priced", "Intégré")], rows))
    # Plain-language reading of the next meeting and of the next few.
    k = min(len(path) - 1, 3)
    first = path.iloc[0]  # next meeting
    ui.insight("read", t(f"For the next meeting ({fdate(first['meeting'], False)}) the market prices "  # reading of the next meeting and the year ahead
                         f"<b>{an.move_probability(first['move_bp'])}</b>; by {fmonth(path['meeting'].iloc[k])} it "
                         f"expects <b>{path['cum_bp'].iloc[k]:+.0f} bp</b> in total. Each 25 bp priced in moves the "
                         "2Y Treasury yield, the dollar and rate-sensitive equities.",
                         f"Pour la prochaine réunion ({fdate(first['meeting'], False)}), le marché intègre "
                         f"<b>{an.move_probability(first['move_bp'], fr=True)}</b> ; d'ici {fmonth(path['meeting'].iloc[k])}, "
                         f"il anticipe <b>{path['cum_bp'].iloc[k]:+.0f} bp</b> au total. Chaque tranche de 25 pb "
                         "intégrée fait bouger le taux 2 ans US, le dollar et les actions sensibles aux taux."),
               title=t("What the market expects from the Fed", "Ce que le marché attend de la Fed"))


# Market expectations from short yields: 1-2 year yields vs the policy rate (US and euro area).
def _proxy_table(fr: dict):
    ecb_curve = data.ecb_curve(("1Y", "2Y"))
    rows = []  # one row per market rate
    effr, dfr = data.last(fr.get("DFF")), data.last(fr.get("ECBDFR"))  # US and euro policy rates
    # For each market rate: the gap to the policy rate, and whether it points to hikes or cuts.
    for label, y, base, bank in (
            (t("US 1Y Treasury bill", "Bon du Trésor US 1 an"), data.last(fr.get("DGS1")), effr, t("Fed (EFFR)", "Fed (EFFR)")),
            (t("US 2Y Treasury", "Treasury US 2 ans"), data.last(fr.get("DGS2")), effr, t("Fed (EFFR)", "Fed (EFFR)")),
            (t("Euro AAA 1Y", "Zone euro AAA 1 an"), data.last(data.col(ecb_curve, "1Y")), dfr,
             t("ECB (deposit rate)", "BCE (taux de dépôt)")),
            (t("Euro AAA 2Y", "Zone euro AAA 2 ans"), data.last(data.col(ecb_curve, "2Y")), dfr,
             t("ECB (deposit rate)", "BCE (taux de dépôt)"))):
        if np.isfinite(y) and np.isfinite(base):  # both available
            gap = (y - base) * 100  # gap in bp
            lean = (t("hikes", "des hausses") if gap > 10 else t("cuts", "des baisses") if gap < -10 else  # >10 bp: hikes; <−10 bp: cuts; else no clear move
                    t("no clear move", "aucun mouvement net"))
            rows.append([ui.esc(label), ui.fmt_rate(y), ui.esc(bank), ui.fmt_rate(base), ui.delta_html(gap, "bp"),  # market rate, policy rate, gap, reading
                         t("market leans to ", "le marché penche pour ") + f"<b>{lean}</b>"])
    if rows:  # at least one row
        ui.show(ui.html_table([t("Market rate", "Taux de marché"), t("Yield", "Rendement"),  # table
                               t("Policy rate", "Taux directeur"), t("Level", "Niveau"), t("Gap", "Écart"),
                               t("Reading", "Lecture")], rows))
        ui.note(t("A 1-2 year yield above the policy rate means the market expects the policy rate to be higher on "  # how to read it
                  "average over that horizon (term premium aside); below means cuts are priced.",
                  "Un taux à 1-2 ans supérieur au taux directeur signifie que le marché l'attend plus haut en moyenne "
                  "sur cet horizon (hors prime de terme) ; inférieur, des baisses sont intégrées."))


# Indicator table and history charts for one region.
def _indicators(fr: dict, region: tuple):
    rows, hist = [], {}
    bank = "Fed" if region == reference.US else t("ECB", "BCE")  # bank named in the readings
    # For each indicator of the region...
    for _key, reg, label, source, how, unit, family in reference.INDICATORS:
        if reg != region:
            continue
        # ...transform the series, then read the latest print, the previous one and the 12-period average...
        s = _transform(_series(source, fr), how).dropna()
        if s.empty:  # no data
            rows.append([f'<span class="nm">{ui.esc(L(label))}</span>', "n/a", "n/a", "", "", "",
                         f'<span class="mut">{t("not available", "indisponible")}</span>'])
            continue  # next indicator
        latest, prev = float(s.iloc[-1]), float(s.iloc[-2]) if len(s) > 1 else np.nan  # last and previous prints
        avg = float(s.iloc[-13:-1].mean()) if len(s) > 13 else np.nan  # average of the 12 prints before the latest
        # ...get the hawkish / dovish reading...
        sig, text = reference.read_indicator(family, latest, prev, bank)
        lab, cls = SIGNAL_STYLE[sig]  # signal label and colour
        # ...round the change so tiny moves show as 0...
        dec = 0 if family in ("payrolls", "claims") else 1
        chg = latest - prev if np.isfinite(prev) else np.nan  # change from the previous print
        if np.isfinite(chg) and abs(chg) < 0.5 * 10 ** -dec:  # smaller than the last decimal shown
            chg = 0.0  # show 0
        # ...and build the table row (label, values, change, signal, reading).
        rows.append([f'<span class="nm">{ui.esc(L(label))}</span><br><span class="mut">{ui.esc(L(unit))}</span>',
                     f"<b>{latest:,.{dec}f}</b>", f"{prev:,.{dec}f}" if np.isfinite(prev) else "n/a",
                     (f'<span class="{ui.delta_class(chg)}">{chg:+,.{dec}f}</span>' if np.isfinite(chg) else "n/a"),
                     f"{avg:,.{dec}f}" if np.isfinite(avg) else "n/a", _period(s.index[-1], s),
                     f'<span class="cas-pill {cls}">{L(lab)}</span> {ui.esc(text)}'])
        # Keep five years of history for the small-multiples chart.
        hist[L(label)] = s.loc[s.index >= s.index[-1] - pd.DateOffset(years=5)]
    # Indicator table, then the history charts.
    ui.show(ui.html_table([t("Indicator", "Indicateur"), t("Latest", "Dernier"), t("Previous", "Précédent"),
                           t("Change", "Variation"), t("12-period avg", "Moy. 12 périodes"), t("Period", "Période"),
                           t(f"Reading for the {bank}", f"Lecture pour la {bank}")], rows, wrap_cols=(6,)))
    ui.note(t("Latest print vs the previous one and vs its 12-period average; the signal says whether the print argues "  # how to read the table
              f"for higher (hawkish) or lower (dovish) {bank} rates. Consensus forecasts are not freely available, so "
              "surprises vs consensus cannot be shown.",
              "Dernière publication comparée à la précédente et à sa moyenne sur 12 périodes ; le signal indique si "
              f"elle plaide pour des taux plus hauts (restrictif) ou plus bas (accommodant) à la {bank}. Les prévisions "
              "du consensus ne sont pas disponibles gratuitement : les surprises par rapport au consensus ne peuvent "
              "pas être affichées."))
    if hist:  # at least one history
        fig = ui.small_multiples(hist, colours={k: ui.ASSET["macro"][1] for k in hist}, cols=3, height_per_row=170)  # one panel per indicator
        ui.chart(fig, key=f"macro_hist_{region[0]}")  # draw it
        ui.note(t("Five years of each indicator, in its own units, to judge whether the latest print is unusual.",  # what it shows
                  "Cinq ans de chaque indicateur, dans ses propres unités, pour juger si la dernière publication est "
                  "inhabituelle."))


# Safe havens and energy: Brent, gold, VIX, Swiss franc, yen and TTF gas over one month.
def _geopolitics():
    entries = [(("Brent", "Brent"), "BZ=F", "price", "commo"), (("Gold", "Or"), "GC=F", "price", "commo"),
               (("VIX", "VIX"), "^VIX", "level", "vol"), (("USD/CHF", "USD/CHF"), "USDCHF=X", "price", "fx"),
               (("USD/JPY", "USD/JPY"), "USDJPY=X", "price", "fx"), (("TTF gas", "Gaz TTF"), "TTF=F", "price", "commo")]
    px = data.prices(tuple(tk for _, tk, _, _ in entries), "1y")  # one year of prices
    cards = []  # tiles
    # One KPI tile per market.
    for label, tk, kind, asset in entries:
        s = data.col(px, tk)
        m = data.moves(s, kind)  # moves of this market
        if not m:  # no data
            continue  # next market
        cards.append(ui.kpi(L(label), ui.fmt_level(m["last"]), m["1M"] / 100 if kind == "price" else m["1M"],  # tile with the 1-month move
                            "pct" if kind == "price" else "pts",
                            sub=t("1M change · ", "Variation sur 1 mois · ") + fdate(m["date"], False),
                            asset=asset, spark=s))
    if cards:  # at least one tile
        ui.kpi_grid(cards, min_width=170)  # show them
        ui.note(t("Safe havens and energy over one month: gold, CHF and JPY up with VIX and oil up is the usual "  # usual risk-off pattern
                  "risk-off signature of a geopolitical shock.",
                  "Valeurs refuges et énergie sur un mois : or, CHF et JPY en hausse avec le VIX et le pétrole, c'est "
                  "la signature habituelle d'un choc géopolitique."))
    # How geopolitical shocks usually move markets.
    ui.insight("signal", t(
        "<ul><li><b>Middle East conflict and energy shock</b>: cited by the Bank of England for its hike to 4.00 % "
        "(5 Nov 2026) and by the ECB, which sees upside risks to inflation from energy prices (29 Oct 2026).</li>"
        "<li><b>Transmission</b>: oil and gas → headline inflation → hawkish central banks (BoE hike, ECB hike debate, "
        "Fed hike in September) → higher front-end yields and a bear-flattening bias.</li>"
        "<li><b>What to watch</b>: Brent and TTF, shipping routes, gold and CHF as fear gauges, breakevens.</li></ul>",
        "<ul><li><b>Conflit au Moyen-Orient et choc énergétique</b> : cités par la Banque d'Angleterre pour sa hausse "
        "à 4,00 % (5 nov. 2026) et par la BCE, qui voit des risques haussiers sur l'inflation liés à l'énergie "
        "(29 oct. 2026).</li>"
        "<li><b>Transmission</b> : pétrole et gaz → inflation globale → banques centrales restrictives (hausse de la "
        "BoE, débat sur une hausse à la BCE, hausse de la Fed en septembre) → taux courts plus élevés et biais "
        "d'aplatissement baissier.</li>"
        "<li><b>À surveiller</b> : Brent et TTF, routes maritimes, or et CHF comme baromètres de la peur, inflation "
        "anticipée.</li></ul>"),
        title=t("Geopolitical backdrop (curated, ", "Contexte géopolitique (sélection au ") + fdate(reference.AS_OF) + ")",
        accent=ui.ASSET["commo"][1])
    # Recent geopolitical headlines from the news feeds, if any.
    try:
        df = data.headlines()
    except Exception:
        df = pd.DataFrame()  # no headlines
    if not df.empty:  # headlines available
        geo = [r for _, r in df.iterrows()  # headlines classified in the geopolitics theme
               if any(th["key"] == "geo" for th in reference.classify(r["title"], r["summary"], r["source"])["themes"])]
        if geo:  # at least one
            items = "".join(f'<li><a href="{ui.esc(r["link"])}" target="_blank" rel="noopener">{ui.esc(r["title"])}</a> '  # up to six linked titles
                            f'<span class="mut">· {ui.esc(r["source"])}</span></li>' for r in geo[:6])
            ui.insight("read", f"<ul>{items}</ul>",  # list of headlines
                       title=t("Latest geopolitical headlines (News page rules)",
                               "Derniers titres géopolitiques (règles de la page Actualités)"))


# Draw the Macro & central banks page.
def render():
    # FRED series needed: policy rates, bills, 2Y, plus every US / euro indicator from reference.py.
    ids = ("DFEDTARU", "DFEDTARL", "DFF", "ECBDFR", "DGS3MO", "DGS6MO", "DGS1", "DGS2") + tuple(
        i[3] for i in reference.INDICATORS if not i[3].startswith("ecb:"))
    # Download FRED and BIS data.
    with st.spinner(t("Loading macro data…", "Chargement des données macro…")):
        fr = data.fred(ids, start="2015-01-01")
        bis = data.policy_rates()  # BIS policy rates
    ui.page_header(t("Macro & central banks", "Macro et banques centrales"),  # title, purpose, data date
                   t("Who sets the price of money, what the market expects them to do next, and what the latest data "
                     "says. Rates and futures are live; governors, decisions and calendars are dated reference data.",
                     "Qui fixe le prix de l'argent, ce que le marché attend de la suite et ce que disent les dernières "
                     "données. Taux et futures sont en direct ; gouverneurs, décisions et calendriers sont des données "
                     "de référence datées."),
                   "macro", t("Reference data checked on ", "Données de référence vérifiées le ") + fdate(reference.AS_OF))
    # Sections: central banks, policy rates, market expectations, indicators, revised-data note, geopolitics.
    ui.section(t("The five central banks that matter most for a cross-asset desk",
                 "Les cinq banques centrales qui comptent le plus pour un desk multi-actifs"))
    _bank_cards(_live_policy(fr, bis))  # five bank cards with live rates
    ui.note(t("Policy rate (live from FRED/BIS when available), last decision, next decision date and mandate.",  # what the cards show
              "Taux directeur (en direct via FRED/BRI quand disponible), dernière décision, date de la prochaine "
              "décision et mandat."))
    ui.section(t("Policy rates since 2023", "Taux directeurs depuis 2023"))  # policy rates
    _policy_history(bis)  # chart since 2023
    ui.section(t("Market expectations", "Anticipations du marché"),  # market expectations
               t("Futures and short-dated yields tell you what is priced in: a decision is only a surprise if it "
                 "differs from this.",
                 "Les futures et les taux courts indiquent ce qui est intégré dans les prix : une décision n'est une "
                 "surprise que si elle s'en écarte."))
    _fed_futures(fr)  # FOMC path
    _proxy_table(fr)  # short yields vs policy rates
    ui.section(t("Economic indicators", "Indicateurs économiques"),  # indicators
               t("The prints that move rate expectations, with what each one means in plain language.",
                 "Les publications qui font bouger les anticipations de taux, avec leur signification en clair."))
    # Region switch for the indicators.
    regions = {"us": reference.US, "ea": reference.EA}
    rkey = st.segmented_control(t("Region", "Région"), list(regions), format_func=lambda k: L(regions[k]),  # US or euro area
                                default="us", key="macro_region") or "us"
    _indicators(fr, regions[rkey])  # table and histories
    ui.insight("link", t("Inflation up → central bank more hawkish → front-end yields and the currency up → equities "  # how macro prints travel to markets
                         "(especially long-duration growth stocks) and gold under pressure. Growth down → the reverse: "
                         "bonds rally, curve steepens, credit spreads widen.",
                         "Inflation en hausse → banque centrale plus restrictive → taux courts et devise en hausse → "
                         "actions (surtout les valeurs de croissance) et or sous pression. Croissance en baisse → "
                         "l'inverse : les obligations montent, la courbe se pentifie, les spreads de crédit s'écartent."),
               title=t("How a print travels across assets", "Comment une publication se transmet aux autres actifs"))
    # Revised-data caveat (look-ahead bias).
    ui.insight("warn", t("Indicator histories are the latest revised values from FRED and the ECB, not the first "
                         "prints the market saw on release day. They describe the economy well but must not be used "
                         "to test what investors knew at the time (look-ahead bias); for that, use ALFRED vintages.",
                         "Les historiques d'indicateurs sont les dernières valeurs révisées de FRED et de la BCE, pas "
                         "les premières publications vues par le marché le jour de leur sortie. Ils décrivent bien "
                         "l'économie, mais ne doivent pas servir à tester ce que savaient les investisseurs à l'époque "
                         "(biais d'anticipation) ; pour cela, il faut les vintages ALFRED."),
               title=t("Revised data", "Données révisées"))
    ui.section(t("Geopolitics", "Géopolitique"),  # geopolitics
               t("Risk events change the price of safety: watch safe havens and energy together.",
                 "Les événements de risque changent le prix de la sécurité : surveillez ensemble valeurs refuges et énergie."))
    _geopolitics()  # tiles and headlines
    ui.source(t("FRED (Fed, BEA, BLS, Census, U. Michigan, Philadelphia Fed, Eurostat, OECD) · ECB (euro area "  # sources
                "unemployment) · BIS policy rates · Yahoo Finance (fed funds futures, markets) · central bank press "
                "releases for the reference data.",
                "FRED (Fed, BEA, BLS, Census, U. Michigan, Fed de Philadelphie, Eurostat, OCDE) · BCE (chômage de la "
                "zone euro) · taux directeurs de la BRI · Yahoo Finance (futures fed funds, marchés) · communiqués des "
                "banques centrales pour les données de référence."))
