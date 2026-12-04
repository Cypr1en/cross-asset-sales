"""Equity: indices, sectors and styles, single stocks, valuation, earnings, volatility, correlation."""

# NumPy / pandas, Plotly and Streamlit.
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Loaders, design system, language helpers, instrument lists.
from cas import data, ui
from cas.i18n import fdate, h, is_fr, t
from cas.universe import CYCLICAL, EQUITY_INDICES, MEGA_CAPS, STYLES, US_SECTORS, name

# VIX term structure: Cboe implied-vol indices from 9 days to 1 year.
VIX_TERM = [("9D", "^VIX9D"), ("1M", "^VIX"), ("3M", "^VIX3M"), ("6M", "^VIX6M"), ("1Y", "^VIX1Y")]


# French labels for the VIX tenors (9D → 9J, 1Y → 1A).
def _vix_label(lab: str) -> str:
    return {"9D": "9J", "1Y": "1A"}.get(lab, lab) if is_fr() else lab


# Global index table: last level, 1D to 1Y moves, 1M realised vol, distance from the 52-week high.
def _index_table(px: pd.DataFrame):
    rows, groups = [], {}
    # One group of rows per region.
    for region, items in EQUITY_INDICES.items():
        groups[len(rows)] = name(region)
        for nm, tk in items:
            s = data.col(px, tk)
            m = data.moves(s, "price")
            # The DAX is a total-return index: say so in its name.
            label = nm + (t(" (total return)", " (dividendes réinvestis)") if tk == "^GDAXI" else "")
            # No data: an n/a row.
            if not m:
                rows.append([f'<span class="nm">{label}</span>'] + ["n/a"] * 8)
                continue
            # 52-week high and 1-month realised vol.
            hi = s.iloc[-252:].max()
            vol = data.realised_vol(s).iloc[-1]
            rows.append([f'<span class="nm">{label}</span>', ui.fmt_level(m["last"])]
                        + [ui.delta_html(m[k] / 100, "pct") for k in ("1D", "1W", "1M", "YTD", "1Y")]
                        + [f"{vol:.1f}%" if np.isfinite(vol) else "n/a", f"{(m['last'] / hi - 1) * 100:+.1f}%"])
    # Index table and its note.
    ui.show(ui.html_table([t("Index", "Indice"), t("Last", "Dernier"), h("1D"), h("1W"), h("1M"), "YTD", h("1Y"),
                           t("Vol 1M", "Vol 1M"), t("vs 52W high", "vs plus haut 52 sem.")], rows, groups=groups))
    ui.note(t("Price indices in local currency (no dividends), except the DAX, which is a total-return index. Vol 1M = "
              "annualised standard deviation of the last 21 daily returns; 'vs 52W high' = drawdown from the 1-year high.",
              "Indices de prix en devise locale (hors dividendes), sauf le DAX, indice de performance (dividendes "
              "réinvestis). Vol 1M = écart-type annualisé des 21 derniers rendements quotidiens ; « vs plus haut "
              "52 sem. » = repli par rapport au plus haut sur un an."))


# Compare indices: each in its own panel (real levels), then the % return over the period.
def _compare(px: pd.DataFrame):
    names = {nm: tk for items in EQUITY_INDICES.values() for nm, tk in items}
    c1, c2 = st.columns([3, 1])
    # Indices to compare and period.
    pick = c1.multiselect(t("Indices", "Indices"), list(names), default=["S&P 500", "Euro Stoxx 50", "CAC 40", "Nikkei 225"],
                          key="eq_pick", max_selections=6)
    periods = ["3M", "6M", "1Y", "2Y"]
    per = c2.segmented_control(t("Period", "Période"), periods, format_func=h, default="1Y", key="eq_per") or "1Y"
    # Start date of the chosen period.
    start = px.index[-1] - pd.DateOffset(months={"3M": 3, "6M": 6, "1Y": 12, "2Y": 24}[per])
    series = {nm: data.col(px, names[nm]).loc[start:] for nm in pick}
    series = {k: v for k, v in series.items() if len(v) > 1}
    if not series:
        return
    # Small multiples: no rebasing, no dual axis.
    fig = ui.small_multiples(series, colours={nm: ui.SERIES[i % 8] for i, nm in enumerate(pick)},
                             cols=min(3, len(series)))
    ui.chart(fig, key="eq_cmp")
    ui.note(t("Each index in its own panel and its own points, so levels stay real (no rebasing to 100).",
              "Chaque indice dans son propre graphique et ses propres points : les niveaux restent réels (pas de base 100)."))
    # Price return of each index over the period, as a sorted bar chart.
    perf = pd.Series({nm: (s.iloc[-1] / s.iloc[0] - 1) * 100 for nm, s in series.items()}).sort_values()
    fig = go.Figure(go.Bar(x=perf.values, y=perf.index, orientation="h",
                           marker=dict(color=[ui.SERIES[pick.index(nm) % 8] for nm in perf.index], cornerradius=4),
                           text=[f"{v:+.1f}%" for v in perf.values], textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: %{x:+.2f}%<extra></extra>"))
    ui.style(fig, height=70 + 32 * len(perf), legend=False, hover="closest")
    fig.update_xaxes(showgrid=True, gridcolor=ui.GRID, ticksuffix="%", zeroline=True, zerolinecolor=ui.AXIS)
    fig.update_layout(margin=dict(l=10, r=60, t=10, b=10))
    ui.pad_x(fig, perf.values)
    ui.chart(fig, key="eq_perf")
    ui.note(t(f"Price return over the selected period ({h(per)}), same colours as the panels above.",
              f"Performance sur la période choisie ({h(per)}), mêmes couleurs que les graphiques ci-dessus."))


# US sectors: % move over the chosen horizon, cyclicals vs defensives.
def _sectors(px: pd.DataFrame):
    hz = ["1D", "1W", "1M", "3M", "YTD", "1Y"]
    hsel = st.segmented_control(t("Horizon", "Horizon"), hz, format_func=h, default="1M", key="eq_sec_h") or "1M"
    perf = {}
    # Move of each sector ETF over the chosen horizon.
    for nm, tk in US_SECTORS:
        m = data.moves(data.col(px, tk), "price")
        if m:
            perf[nm] = m[hsel]
    if not perf:
        ui.insight("warn", t("Sector ETF prices unavailable.", "Prix des ETF sectoriels indisponibles."))
        return
    s = pd.Series(perf).sort_values()
    c1, c2 = st.columns([1.6, 1])
    with c1:
        # Cyclical sectors in the equity colour, defensives in a second colour.
        colours = [ui.ASSET["equity"][1] if nm in CYCLICAL else ui.SERIES[2] for nm in s.index]
        fig = go.Figure(go.Bar(x=s.values, y=[name(nm) for nm in s.index], orientation="h",
                               marker=dict(color=colours, cornerradius=4), text=[f"{v:+.1f}%" for v in s.values],
                               textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x:+.2f}%<extra></extra>"))
        ui.style(fig, height=380, legend=False, hover="closest")
        fig.update_xaxes(showgrid=True, gridcolor=ui.GRID, ticksuffix="%", zeroline=True, zerolinecolor=ui.AXIS)
        fig.update_layout(margin=dict(l=10, r=60, t=10, b=10))
        ui.pad_x(fig, s.values)
        ui.chart(fig, key="eq_sectors")
        ui.note(t(f"US sector ETFs (SPDR), price return over {h(hsel)}: blue = cyclical sectors, green = defensive sectors.",
                  f"ETF sectoriels américains (SPDR), performance sur {h(hsel)} : bleu = secteurs cycliques, "
                  "vert = secteurs défensifs."))
    with c2:
        # Average move of cyclicals vs defensives, and what the gap says about risk appetite.
        cyc = s[[nm in CYCLICAL for nm in s.index]].mean()
        dfn = s[[nm not in CYCLICAL for nm in s.index]].mean()
        gap = cyc - dfn
        mood = (t("risk appetite: cyclicals lead", "appétit pour le risque : les cycliques mènent") if gap > 1 else
                t("defensive rotation: investors seek safety", "rotation défensive : les investisseurs cherchent la sécurité")
                if gap < -1 else t("no clear rotation", "pas de rotation nette"))
        ui.insight("read", t(f"Cyclicals {cyc:+.1f}% vs defensives {dfn:+.1f}% over {h(hsel)} → <b>{mood}</b>. Cyclicals "
                             "(tech, financials, energy, industrials) need growth; defensives (staples, utilities, health "
                             "care) hold up in slowdowns.",
                             f"Cycliques {cyc:+.1f}% contre défensives {dfn:+.1f}% sur {h(hsel)} → <b>{mood}</b>. Les "
                             "cycliques (tech, finance, énergie, industrie) ont besoin de croissance ; les défensives "
                             "(consommation de base, services aux collectivités, santé) résistent dans les ralentissements."),
                   title=t("Rotation", "Rotation"))
        # Style and factor ETFs: 1M and YTD moves.
        rows = []
        for nm, tk in STYLES:
            m = data.moves(data.col(px, tk), "price")
            if m:
                rows.append([ui.esc(name(nm)), ui.delta_html(m["1M"] / 100), ui.delta_html(m["YTD"] / 100)])
        if rows:
            ui.show(ui.html_table([t("Style / factor ETF", "ETF de style / facteur"), h("1M"), "YTD"], rows))
            ui.note(t("Factor ETFs (iShares and others): growth vs value and small vs large are the classic style bets.",
                      "ETF factoriels : croissance contre value et petites contre grandes capitalisations sont les "
                      "paris de style classiques."))


# S&P 500 map: 500 stocks, tile size = market cap, colour = 1-day move.
def _constituents():
    with st.spinner(t("Downloading the 500 stocks (about 30 s the first time)…",
                      "Téléchargement des 500 actions (environ 30 s la première fois)…")):
        # Member list (Wikipedia), then 1-day moves and market caps of every member (cached).
        cons = data.sp500_constituents()
        if cons.empty:
            ui.insight("warn", t("The S&P 500 member list (Wikipedia) is unavailable right now.",
                                 "La liste des membres du S&P 500 (Wikipédia) est indisponible pour le moment."))
            return
        moves = data.constituent_moves(tuple(cons["ticker"]))
        caps = data.market_caps(tuple(cons["ticker"]))
    # One table with name, sector, move and market cap.
    df = cons.set_index("ticker").join(moves).join(caps.rename("cap")).dropna(subset=["chg"])
    if df.empty:
        ui.insight("warn", t("No constituent prices downloaded.", "Aucun cours de constituant téléchargé."))
        return
    # Missing caps get the median cap so the tile still shows.
    df["cap"] = df["cap"].fillna(df["cap"].median())
    df["chg_pct"] = df["chg"] * 100
    # Sector totals and cap-weighted sector moves for the treemap.
    sec = df.groupby("sector")["cap"].sum()
    sec_chg = df.groupby("sector")[["chg_pct", "cap"]].apply(
        lambda g: np.average(g["chg_pct"], weights=g["cap"])).reindex(sec.index)
    # Treemap: sectors, then stocks inside each sector.
    fig = go.Figure(go.Treemap(
        labels=list(df.index) + list(sec.index), parents=list(df["sector"]) + [""] * len(sec),
        values=list(df["cap"]) + list(sec.values), branchvalues="total",
        customdata=[[n, float(c)] for n, c in zip(df["name"], df["chg_pct"])]
        + [[n, float(c)] for n, c in zip(sec.index, sec_chg.values)],
        marker=dict(colors=list(df["chg_pct"].clip(-3, 3)) + list(sec_chg.clip(-3, 3)), colorscale=ui.DIVERGING,
                    cmid=0, cmin=-3, cmax=3, line=dict(color=ui.SURFACE, width=1)),
        texttemplate="<b>%{label}</b><br>%{customdata[1]:+.1f}%",
        hovertemplate="%{customdata[0]}<br>%{customdata[1]:+.2f}%<extra></extra>"))
    ui.style(fig, height=620, legend=False, hover="closest", margin=dict(l=0, r=0, t=10, b=0))
    ui.chart(fig, key="eq_treemap")
    ui.note(t(f"S&P 500 members on {fdate(df['date'].max())}: tile size = market cap, colour = daily change "
              "(blue up, red down, saturated at ±3 %). Sector names as published by S&P (GICS, in English).",
              f"Membres du S&P 500 au {fdate(df['date'].max())} : taille = capitalisation, couleur = variation du jour "
              "(bleu hausse, rouge baisse, saturée à ±3 %). Noms de secteurs tels que publiés par S&P (GICS, en anglais)."))
    # Top 10 and bottom 10 stocks of the day.
    c1, c2 = st.columns(2)
    for colw, title, part in ((c1, t("Top 10 today", "Top 10 du jour"), df.nlargest(10, "chg")),
                              (c2, t("Bottom 10 today", "Flop 10 du jour"), df.nsmallest(10, "chg"))):
        rows = [[f'<span class="nm">{tk}</span> <span class="mut">{ui.esc(r["name"])[:28]}</span>',
                 ui.esc(r["sector"]), ui.fmt_level(r["last"]), ui.delta_html(r["chg"])] for tk, r in part.iterrows()]
        ui.show(f"<h4 style='margin:.4rem 0'>{title}</h4>"
                + ui.html_table([t("Stock", "Action"), t("Sector", "Secteur"), t("Last", "Dernier"), h("1D")], rows), colw)
    # Breadth = share of members that rose.
    breadth = (df["chg"] > 0).mean() * 100
    ui.insight("read", t(f"<b>{breadth:.0f}% of S&P 500 members rose</b> on the day. Breadth above 70 % = broad rally; an "
                         "index up with breadth below 50 % = a few mega caps doing the work.",
                         f"<b>{breadth:.0f} % des membres du S&P 500 ont progressé</b> sur la séance. Au-dessus de 70 %, "
                         "la hausse est large ; un indice en hausse avec moins de 50 % de valeurs en hausse signifie que "
                         "quelques géants font tout le travail."),
               title=t("Market breadth", "Largeur du marché"))


# Mega caps: market cap, P/E, forward P/E, P/B, dividend yield, beta, next earnings date.
def _megacaps(px: pd.DataFrame):
    info = data.company_info(MEGA_CAPS)
    rows = []
    for tk in MEGA_CAPS:
        if tk not in info.index:
            continue
        # Company data and 1-month / YTD moves.
        r = info.loc[tk]
        m = data.moves(data.col(px, tk), "price")
        dy = r.get("dividendYield")
        # Yahoo gives the dividend yield either as a fraction or in %: normalise to %.
        dy = dy * 100 if isinstance(dy, float) and dy < 0.2 else dy  # Yahoo returns either 0.004 or 0.4
        earn = r.get("earnings")
        cap = r.get("marketCap")
        cap_txt = "n/a"
        if ui.isnum(cap):
            # Market cap in trillions (English) or billions (French 'Md').
            cap_txt = t(f"{cap / 1e12:.2f} tn", f"{cap / 1e9:,.0f} Md")
        rows.append([f'<span class="nm">{tk}</span> <span class="mut">{ui.esc(str(r.get("shortName") or ""))[:22]}</span>',
                     cap_txt, ui.delta_html(m.get("1D", np.nan) / 100) if m else "n/a",
                     ui.delta_html(m.get("YTD", np.nan) / 100) if m else "n/a",
                     f"{r['trailingPE']:.1f}" if ui.isnum(r.get("trailingPE")) else "n/a",
                     f"{r['forwardPE']:.1f}" if ui.isnum(r.get("forwardPE")) else "n/a",
                     f"{r['priceToBook']:.1f}" if ui.isnum(r.get("priceToBook")) else "n/a",
                     f"{dy:.2f}%" if ui.isnum(dy) else "n/a",
                     f"{r['beta']:.2f}" if ui.isnum(r.get("beta")) else "n/a",
                     fdate(earn) if isinstance(earn, pd.Timestamp) and not pd.isna(earn) else "n/a"])
    if not rows:
        ui.insight("warn", t("Company data unavailable.", "Données d'entreprises indisponibles."))
        return
    # Valuation table and its definitions.
    ui.show(ui.html_table([t("Company", "Entreprise"), t("Mkt cap ($)", "Capitalisation ($)"), h("1D"), "YTD",
                           t("P/E trailing", "PER passé"), t("P/E forward", "PER prévisionnel"), t("P/B", "P/B"),
                           t("Div. yield", "Rendement div."), t("Beta", "Bêta"),
                           t("Next earnings", "Prochains résultats")], rows))
    ui.note(t("The largest US companies: P/E = price ÷ earnings per share (trailing = last 12 months, forward = analysts' "
              "next 12 months); beta = sensitivity to the market; next earnings = Yahoo's calendar.",
              "Les plus grandes entreprises américaines : PER = cours ÷ bénéfice par action (passé = 12 derniers mois, "
              "prévisionnel = 12 prochains mois selon les analystes) ; bêta = sensibilité au marché ; prochains "
              "résultats = calendrier Yahoo."))
    # Next earnings dates (the next six).
    upcoming = info["earnings"].dropna().sort_values()
    upcoming = upcoming[upcoming >= pd.Timestamp.today().normalize()].head(6)
    if len(upcoming):
        lst = ", ".join(f"<b>{tk}</b> {fdate(d, False)}" for tk, d in upcoming.items())
        ui.insight("sales", t(f"Next results: {lst}. Earnings weeks lift single-stock implied vol: good timing for "
                              "yield-enhancement (sold calls) or protection ideas.",
                              f"Prochains résultats : {lst}" + ("" if lst.endswith(".") else ".")
                              + " Les semaines de résultats font monter la volatilité implicite des actions : bon moment pour des idées d'optimisation du rendement (vente de "
                              "calls) ou de protection."),
                   title=t("Earnings calendar", "Calendrier des résultats"))


# Volatility: VIX term structure, implied vs realised vol, VVIX and SKEW.
def _volatility(px: pd.DataFrame):
    c1, c2 = st.columns(2)
    with c1:
        # VIX term structure today and one month ago.
        term = [(lab, data.last(data.col(px, tk))) for lab, tk in VIX_TERM]
        term = [x for x in term if np.isfinite(x[1])]
        month_ago = [(lab, data.value_at(data.col(px, tk), px.index[-1] - pd.DateOffset(months=1))) for lab, tk in VIX_TERM]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=[_vix_label(x[0]) for x in month_ago], y=[x[1] for x in month_ago],
                                 name=t("1 month ago", "Il y a 1 mois"), mode="lines+markers",
                                 line=dict(color=ui.AXIS, width=2), marker=dict(size=8)))
        fig.add_trace(go.Scatter(x=[_vix_label(x[0]) for x in term], y=[x[1] for x in term],
                                 name=t("Today", "Aujourd'hui"), mode="lines+markers",
                                 line=dict(color=ui.ASSET["vol"][1], width=2.5), marker=dict(size=9)))
        ui.style(fig, height=300, ytitle=t("implied vol (pts)", "vol implicite (pts)"))
        ui.chart(fig, key="eq_vixterm")
        ui.note(t("VIX term structure: S&P 500 implied volatility for 9 days to 1 year (Cboe indices).",
                  "Structure par terme du VIX : volatilité implicite du S&P 500 de 9 jours à 1 an (indices Cboe)."))
        # Contango (upward slope, calm) or backwardation (inverted, stress).
        if len(term) >= 2:
            short, long_ = term[0][1], term[-1][1]
            if long_ > short:
                shape = t("contango (upward sloping)", "contango (pente positive)")
            else:
                shape = t("backwardation (inverted)", "backwardation (inversée)")
            ui.insight("read", t(f"Curve in <b>{shape}</b>: {_vix_label(term[0][0])} {short:.1f} vs "
                                 f"{_vix_label(term[-1][0])} {long_:.1f}. Contango is the calm-market norm; "
                                 "backwardation means investors pay up for short-term protection, a stress signal.",
                                 f"Courbe en <b>{shape}</b> : {_vix_label(term[0][0])} {short:.1f} contre "
                                 f"{_vix_label(term[-1][0])} {long_:.1f}. Le contango est la norme en marché calme ; la "
                                 "backwardation signifie que les investisseurs paient cher la protection de court terme, "
                                 "un signal de tension."),
                       title=t("Term structure", "Structure par terme"))
    with c2:
        # VIX vs 1-month realised vol of the S&P 500 (two years).
        spx, vix = data.col(px, "^GSPC"), data.col(px, "^VIX")
        rv = data.realised_vol(spx).dropna()
        both = pd.concat([vix.rename(t("Implied (VIX)", "Implicite (VIX)")),
                          rv.rename(t("Realised 1M (S&P 500)", "Réalisée 1M (S&P 500)"))], axis=1).dropna().iloc[-252:]
        if len(both):
            fig = ui.line_fig(both, colours=[ui.ASSET["vol"][1], ui.SERIES[0]], height=300)
            fig.update_yaxes(title_text=t("vol (annualised %)", "vol (% annualisé)"))
            ui.chart(fig, key="eq_ivrv")
            ui.note(t("Implied vol (what options cost) vs realised vol (how much the index actually moved over 21 days).",
                      "Volatilité implicite (prix des options) contre volatilité réalisée (amplitude réelle de "
                      "l'indice sur 21 jours)."))
            # Variance risk premium = implied − realised.
            vrp = both.iloc[-1, 0] - both.iloc[-1, 1]
            ui.insight("sales", t(f"Variance risk premium = VIX − realised = <b>{vrp:+.1f} pts</b>. Positive (usual) → "
                                  "options are expensive vs realised moves: sellers of vol (covered calls, autocalls) are "
                                  "paid; negative → protection is cheap vs actual turbulence.",
                                  f"Prime de risque de variance = VIX − réalisée = <b>{vrp:+.1f} pts</b>. Positive (cas "
                                  "habituel) → les options sont chères par rapport aux mouvements réels : les vendeurs de "
                                  "volatilité (calls couverts, autocalls) sont rémunérés ; négative → la protection est "
                                  "bon marché au regard de la turbulence réelle."),
                       title=t("Implied vs realised", "Implicite contre réalisée"))
    # VVIX and SKEW tiles with their 2-year percentile.
    cards = []
    for label, tk in ((t("VVIX · vol of VIX", "VVIX · vol du VIX"), "^VVIX"),
                      (t("SKEW · tail-risk demand", "SKEW · demande de protection extrême"), "^SKEW"),
                      (t("VXN · Nasdaq vol", "VXN · vol du Nasdaq"), "^VXN"), ("VIX", "^VIX")):
        s = data.col(px, tk)
        m = data.moves(s, "level")
        if m:
            pct = data.percentile(s.iloc[-504:], m["last"])
            cards.append(ui.kpi(label, f"{m['last']:.1f}", m["1D"], "pts",
                                sub=t(f"{ui.ordinal(pct)} percentile of 2Y", f"{ui.ordinal(pct)} centile sur 2 ans"),
                                asset="vol", spark=s))
    if cards:
        ui.kpi_grid(cards)
        ui.note(t("Percentile = share of the last two years with a lower reading (90th = higher than 90 % of days).",
                  "Centile = part des deux dernières années avec une valeur plus basse (90e = plus haut que 90 % des jours)."))


# Sector correlation regime and equity risk premium.
def _correlation_erp(px: pd.DataFrame, fr: dict):
    c1, c2 = st.columns(2)
    with c1:
        # Daily log returns of the 11 sector ETFs.
        rets = pd.DataFrame({nm: np.log(data.col(px, tk)).diff() for nm, tk in US_SECTORS}).dropna(how="all")
        if rets.shape[1] >= 4 and len(rets) > 130:
            # Average pairwise correlation over rolling 3-month windows, every week.
            avg = []
            for end in range(126, len(rets) + 1, 5):
                c = rets.iloc[end - 63:end].corr().to_numpy()
                avg.append((rets.index[end - 1], np.nanmean(c[np.triu_indices_from(c, 1)])))
            s = pd.Series(dict(avg))
            fig = go.Figure(go.Scatter(x=s.index, y=s.values, mode="lines", line=dict(color=ui.ASSET["equity"][1], width=2),
                                       hovertemplate="%{x|%d %b %Y}: %{y:.2f}<extra></extra>"))
            ui.style(fig, height=280, legend=False, hover="closest")
            ui.chart(fig, key="eq_corr")
            ui.note(t("Average pairwise correlation between the 11 US sectors over rolling 3-month windows.",
                      "Corrélation moyenne entre les 11 secteurs américains, sur des fenêtres glissantes de 3 mois."))
            ui.insight("read", t(f"Now {s.iloc[-1]:.2f}. High correlation (> 0.6) = macro-driven market where everything "
                                 "moves together (diversification fails); low = stock-picking market, cheaper index "
                                 "options vs single stocks (dispersion).",
                                 f"Actuellement {s.iloc[-1]:.2f}. Une corrélation élevée (> 0.6) signale un marché guidé "
                                 "par la macro où tout bouge ensemble (la diversification ne fonctionne plus) ; faible, "
                                 "c'est un marché de sélection de titres, où les options sur indice sont bon marché par "
                                 "rapport aux options sur actions (dispersion)."),
                       title=t("Correlation regime", "Régime de corrélation"))
    with c2:
        # Equity risk premium = earnings yield of the S&P 500 (1 / P/E) − 10-year real yield (TIPS).
        spy = data.company_info(("SPY",))
        pe = spy["trailingPE"].iloc[0] if "trailingPE" in spy and len(spy) else np.nan
        real = data.last(fr.get("DFII10"))
        if ui.isnum(pe) and np.isfinite(real):
            ey = 100 / pe
            erp = ey - real
            ui.kpi_grid([ui.kpi(t("S&P 500 earnings yield", "Rendement bénéficiaire S&P 500"), f"{ey:.2f}%",
                                sub=t(f"1 ÷ P/E of {pe:.1f} (SPY, trailing)", f"1 ÷ PER de {pe:.1f} (SPY, passé)"), asset="equity"),
                         ui.kpi(t("US 10Y real yield", "Taux réel 10 ans US"), f"{real:.2f}%", sub="TIPS, FRED", asset="rates"),
                         ui.kpi(t("Equity risk premium", "Prime de risque actions"), f"{erp:+.2f}%",
                                sub=t("earnings yield − real yield", "rendement bénéficiaire − taux réel"), asset="equity")],
                        min_width=150)
            thin = erp < 2
            ui.insight("link", t("The equity risk premium is the extra return equities offer over inflation-protected bonds. "
                                 f"At {erp:+.2f} pp it is {'thin: bonds compete hard with stocks' if thin else 'comfortable'}; "
                                 "a rise in real yields compresses it unless earnings grow.",
                                 "La prime de risque actions est le supplément de rendement offert par les actions par "
                                 f"rapport aux obligations indexées. À {erp:+.2f} pt, elle est "
                                 f"{'faible : les obligations concurrencent fortement les actions' if thin else 'confortable'} ; "
                                 "une hausse des taux réels la comprime, sauf si les bénéfices progressent."),
                       title=t("Stocks vs bonds", "Actions contre obligations"))
        else:
            ui.insight("warn", t("Equity risk premium unavailable (needs SPY P/E from Yahoo and the TIPS yield from FRED).",
                                 "Prime de risque actions indisponible (il faut le PER du SPY sur Yahoo et le taux des "
                                 "TIPS sur FRED)."))


# Draw the Equity page.
def render():
    # Every ticker needed: indices, sectors, styles, mega caps, volatility indices.
    idx_t = tuple(tk for items in EQUITY_INDICES.values() for _, tk in items)
    other = (tuple(tk for _, tk in US_SECTORS) + tuple(tk for _, tk in STYLES) + MEGA_CAPS
             + tuple(tk for _, tk in VIX_TERM) + ("^VVIX", "^SKEW", "^VXN"))
    # Two years of daily closes and the 10-year real yield.
    with st.spinner(t("Loading equity data…", "Chargement des données actions…")):
        px = data.prices(idx_t + other, "2y")
        fr = data.fred(("DFII10",), start="2024-01-01")
    ui.page_header(t("Equity", "Actions"),
                   t("Indices across regions, sector and style rotation, the biggest companies' valuations and earnings "
                     "dates, volatility and correlation regimes.",
                     "Indices par région, rotation sectorielle et de style, valorisation et dates de résultats des plus "
                     "grandes entreprises, régimes de volatilité et de corrélation."), "equity",
                   (t("Prices to ", "Cours au ") + fdate(px.index[-1])) if not px.empty else None)
    # No prices: say so and stop.
    if px.empty:
        ui.insight("warn", t("Yahoo Finance prices unavailable right now.", "Cours Yahoo Finance indisponibles pour le moment."))
        return
    # Sections: indices, comparison, sectors and styles, S&P 500 map (on demand), mega caps, volatility, correlation and ERP.
    ui.section(t("Global indices", "Indices mondiaux"))
    _index_table(px)
    ui.section(t("Compare indices", "Comparer les indices"),
               t("Real index levels, one panel each, plus the return over the period.",
                 "Niveaux réels des indices, un graphique chacun, et la performance sur la période."))
    _compare(px)
    ui.section(t("Sectors and styles", "Secteurs et styles"),
               t("Where the money rotates: cyclical vs defensive, growth vs value.",
                 "Où tourne l'argent : cycliques contre défensives, croissance contre value."))
    _sectors(px)
    ui.section(t("S&P 500 map, top and bottom performers", "Carte du S&P 500, meilleures et pires performances"))
    # The 500-stock map is loaded only when switched on (it takes about 30 seconds).
    if st.toggle(t("Load the 500 constituents (about 30 s the first time, then cached)",
                   "Charger les 500 constituants (environ 30 s la première fois, puis en cache)"), key="eq_load500"):
        _constituents()
    else:
        ui.note(t("Switch on to draw the market-cap heatmap of the 500 stocks and today's top and bottom 10.",
                  "Activez pour afficher la carte des 500 actions par capitalisation et le top/flop 10 du jour."))
    ui.section(t("Mega caps: valuation and earnings", "Méga-capitalisations : valorisation et résultats"))
    _megacaps(px)
    ui.section(t("Volatility", "Volatilité"),
               t("Implied volatility is the price of insurance; realised volatility is what happened.",
                 "La volatilité implicite est le prix de l'assurance ; la volatilité réalisée, ce qui s'est vraiment passé."))
    _volatility(px)
    ui.section(t("Correlation and valuation vs bonds", "Corrélation et valorisation face aux obligations"))
    _correlation_erp(px, fr)
    ui.source(t("Yahoo Finance (indices, ETFs, stocks, Cboe volatility indices, company data) · Wikipedia (S&P 500 "
                "members) · FRED (TIPS yield).",
                "Yahoo Finance (indices, ETF, actions, indices de volatilité Cboe, données d'entreprises) · Wikipédia "
                "(membres du S&P 500) · FRED (taux des TIPS)."))
