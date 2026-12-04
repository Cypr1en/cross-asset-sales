"""Static reference data: central banks, macro indicators and the news rules (bilingual).

Central-bank facts were checked on 24 Nov 2026 against the banks' own press releases
(federalreserve.gov, ecb.europa.eu, bankofengland.co.uk, boj.or.jp, snb.ch) and press reports.
They change at every meeting: update AS_OF and the entries after each decision.
Live levels (policy rates, futures) come from the data sources, not from this file.
Text fields are ("English", "Français") tuples, resolved with i18n.L().
"""

# math to test for NaN, re for the news keyword patterns, date for the 'as of' stamp.
import math
import re  # keyword patterns of the news themes
from datetime import date  # dates of meetings and of the last check

# t() picks the English or French text.
from cas.i18n import t

# Date on which the central-bank facts below were checked (shown on the macro page).
AS_OF = date(2026, 11, 24)

# The five central banks: head, policy rate instrument, mandate, last decision, outlook (bilingual).
CENTRAL_BANKS = [
    dict(key="fed", bank=("Federal Reserve", "Réserve fédérale (Fed)"), ccy="USD", area="US", head="Kevin Warsh",
         head_role=("Chair since 22 May 2026", "Président depuis le 22 mai 2026"),
         instrument=("Fed funds target range", "Fourchette cible des fed funds"), level="3.75 – 4.00 %",
         mandate=("Maximum employment and 2 % PCE inflation", "Plein emploi et inflation PCE de 2 %"),
         last=("28 Oct 2026 · hold (10–2: Cook and Hammack voted for +25 bp)",
               "28 oct. 2026 · statu quo (10 voix contre 2 : Cook et Hammack voulaient +25 pb)"),
         before=("16 Sep 2026 · +25 bp (12–0), first hike since 2023",
                 "16 sept. 2026 · +25 pb (unanimité), première hausse depuis 2023"),
         meetings=[date(2026, 12, 9), date(2027, 1, 27), date(2027, 3, 17), date(2027, 4, 28),
                   date(2027, 6, 9), date(2027, 7, 28), date(2027, 9, 15), date(2027, 11, 17)],
         outlook=("Live pricing from fed funds futures below.", "Anticipations en direct via les futures fed funds ci-dessous.")),
    dict(key="ecb", bank=("European Central Bank", "Banque centrale européenne"), ccy="EUR", area="XM",
         head="Christine Lagarde",
         head_role=("President, leaving early on 7 Feb 2027 (VP: Boris Vujčić)",
                    "Présidente, départ anticipé le 7 févr. 2027 (vice-président : Boris Vujčić)"),
         instrument=("Deposit facility rate", "Taux de la facilité de dépôt"),
         level="2.50 % (MRO 2.65 %, MLF 2.90 %)",
         mandate=("2 % inflation over the medium term", "Inflation de 2 % à moyen terme"),
         last=("29 Oct 2026 · hold; a hike was discussed (energy shock, HICP above target)",
               "29 oct. 2026 · statu quo ; une hausse a été discutée (choc énergétique, IPCH au-dessus de la cible)"),
         before=("Two hikes in 2026, from 2.00 % to 2.50 %", "Deux hausses en 2026, de 2,00 % à 2,50 %"),
         meetings=[date(2026, 12, 17), date(2027, 2, 4), date(2027, 3, 18), date(2027, 4, 29),
                   date(2027, 6, 10), date(2027, 7, 22), date(2027, 9, 9), date(2027, 10, 28)],
         outlook=("No pre-commitment; upside inflation risk from energy prices (statement, 29 Oct 2026).",
                  "Aucun engagement préalable ; risque haussier sur l'inflation lié à l'énergie (communiqué du 29 oct. 2026).")),
    dict(key="boe", bank=("Bank of England", "Banque d'Angleterre"), ccy="GBP", area="GB", head="Andrew Bailey",
         head_role=("Governor", "Gouverneur"), instrument=("Bank Rate", "Bank Rate"), level="4.00 %",
         mandate=("2 % CPI inflation", "Inflation CPI de 2 %"),
         last=("5 Nov 2026 · +25 bp to 4.00 % (8–1), energy-driven inflation",
               "5 nov. 2026 · +25 pb à 4,00 % (8 voix contre 1), inflation tirée par l'énergie"),
         before=("Middle East conflict and energy shock pushed UK inflation up",
                 "Le conflit au Moyen-Orient et le choc énergétique ont fait monter l'inflation britannique"),
         meetings=[date(2026, 12, 17), date(2027, 2, 4), date(2027, 3, 18), date(2027, 4, 29)],
         outlook=("Data-dependent after the November hike.", "Dépendante des données après la hausse de novembre.")),
    dict(key="boj", bank=("Bank of Japan", "Banque du Japon"), ccy="JPY", area="JP", head="Kazuo Ueda",
         head_role=("Governor", "Gouverneur"),
         instrument=("Uncollateralised overnight call rate", "Taux au jour le jour non garanti"), level="1.25 %",
         mandate=("2 % CPI inflation, sustainably", "Inflation CPI de 2 %, durablement"),
         last=("30 Oct 2026 · hold at 1.25 % (8–1)", "30 oct. 2026 · statu quo à 1,25 % (8 voix contre 1)"),
         before=("18 Sep 2026 · hike to 1.25 %", "18 sept. 2026 · hausse à 1,25 %"),
         meetings=[date(2026, 12, 18), date(2027, 1, 22)],
         outlook=("A hike to 1.50 % in December is widely expected (press, Nov 2026).",
                  "Une hausse à 1,50 % en décembre est largement attendue (presse, nov. 2026).")),
    dict(key="snb", bank=("Swiss National Bank", "Banque nationale suisse"), ccy="CHF", area="CH",
         head="Martin Schlegel",
         head_role=("Chairman of the Governing Board", "Président de la direction générale"),
         instrument=("SNB policy rate", "Taux directeur BNS"), level="0.00 %",
         mandate=("Price stability: CPI between 0 % and 2 %", "Stabilité des prix : IPC entre 0 % et 2 %"),
         last=("24 Sep 2026 · hold at 0.00 %", "24 sept. 2026 · statu quo à 0,00 %"),
         before=("Ready to intervene in FX markets against a strong franc",
                 "Prête à intervenir sur le marché des changes contre un franc trop fort"),
         meetings=[date(2026, 12, 10), date(2027, 3, 18), date(2027, 6, 24), date(2027, 9, 23)],
         outlook=("Quarterly assessments only; the franc is the main policy channel.",
                  "Examens trimestriels uniquement ; le franc est le principal canal de la politique monétaire.")),
]

# --- Macro indicators --------------------------------------------------------------------
# (key, region, label, source, transform, unit, family)
#   source: FRED id, or "ecb:FLOW/KEY" for the ECB Data Portal
#   transform: yoy (12-month % change of an index), level, diff (monthly change), mom (% m/m),
#              qoq (% q/q of a level), bn and level_k (level / 1000)
# Region names (English, French).
US, EA = ("United States", "États-Unis"), ("Euro area", "Zone euro")
# The indicators, one tuple each, in the format described above.
INDICATORS = [
    ("us_cpi", US, ("CPI inflation", "Inflation CPI"), "CPIAUCSL", "yoy", ("% y/y", "% sur un an"), "inflation"),
    ("us_core_cpi", US, ("Core CPI (ex food & energy)", "CPI sous-jacent (hors alimentation et énergie)"),
     "CPILFESL", "yoy", ("% y/y", "% sur un an"), "inflation"),
    ("us_pce", US, ("PCE inflation", "Inflation PCE"), "PCEPI", "yoy", ("% y/y", "% sur un an"), "inflation"),
    ("us_core_pce", US, ("Core PCE (the Fed's target measure)", "PCE sous-jacent (mesure suivie par la Fed)"),
     "PCEPILFE", "yoy", ("% y/y", "% sur un an"), "inflation"),
    ("us_gdp", US, ("Real GDP growth", "Croissance du PIB réel"), "A191RL1Q225SBEA", "level",
     ("% q/q annualised", "% t/t annualisé"), "growth"),
    ("us_unemp", US, ("Unemployment rate", "Taux de chômage"), "UNRATE", "level", ("%", "%"), "unemployment"),
    ("us_nfp", US, ("Nonfarm payrolls (monthly change)", "Créations d'emplois non agricoles (variation mensuelle)"),
     "PAYEMS", "diff", ("k jobs", "milliers d'emplois"), "payrolls"),
    ("us_claims", US, ("Initial jobless claims", "Inscriptions hebdomadaires au chômage"), "ICSA", "level_k",
     ("k", "milliers"), "claims"),
    ("us_retail", US, ("Retail sales", "Ventes au détail"), "RSAFS", "mom", ("% m/m", "% sur un mois"), "consumption"),
    ("us_sent", US, ("Consumer sentiment (U. Michigan)", "Confiance des ménages (U. Michigan)"), "UMCSENT", "level",
     ("index", "indice"), "sentiment"),
    ("us_philly", US, ("Manufacturing activity (Philly Fed, PMI proxy)",
                       "Activité manufacturière (Fed de Philadelphie, proxy du PMI)"),
     "GACDFSA066MSFRBPHI", "level", ("diffusion index", "indice de diffusion"), "pmi"),
    ("us_trade", US, ("Trade balance (goods & services)", "Balance commerciale (biens et services)"), "BOPGSTB", "bn",
     ("$ bn", "Md$"), "trade"),
    ("us_debt", US, ("Federal debt", "Dette fédérale"), "GFDEGDQ188S", "level", ("% of GDP", "% du PIB"), "debt"),
    ("ea_hicp", EA, ("HICP inflation", "Inflation IPCH"), "CP0000EZCCM086NEST", "yoy", ("% y/y", "% sur un an"),
     "inflation"),
    ("ea_core", EA, ("Core HICP (ex energy, food, alcohol & tobacco)",
                     "IPCH sous-jacent (hors énergie, alimentation, alcool et tabac)"),
     "00XEFDEZCCM086NEST", "yoy", ("% y/y", "% sur un an"), "inflation"),
    ("ea_gdp", EA, ("Real GDP growth", "Croissance du PIB réel"), "CLVMNACSCAB1GQEA", "qoq",
     ("% q/q", "% t/t"), "growth_q"),
    ("ea_unemp", EA, ("Unemployment rate", "Taux de chômage"), "ecb:LFSI/M.U2.S.UNEHRT.TOTAL0.15_74.T", "level",
     ("%", "%"), "unemployment"),
]


# Plain-language reading of the latest print (hawkish / dovish / neutral, with a sentence),
def read_indicator(family: str, latest: float, previous: float, bank: str) -> tuple[str, str]:
    """Plain-language reading of a print: (signal, sentence). Signal is hawkish / dovish / neutral
    from the central bank's point of view (hawkish = argues for higher rates)."""
    # No data: neutral, say so.
    if latest is None or (isinstance(latest, float) and math.isnan(latest)):
        return "neutral", t("No recent data.", "Pas de donnée récente.")
    # Did the indicator rise or fall versus the previous print?
    ok_prev = previous is not None and not math.isnan(previous)
    up, down = ok_prev and latest > previous, ok_prev and latest < previous  # False when there is no previous print
    # Inflation: well above 2 % and not slowing = hawkish; below target or easing = dovish.
    if family == "inflation":
        if latest >= 3 and not down:
            return "hawkish", t(f"Well above the 2 % target and not slowing: pressure on the {bank} to hike (or not "
                                "cut). Front-end yields up, currency supported, bonds and long-duration equities "
                                "under pressure.",
                                f"Nettement au-dessus de la cible de 2 % et sans ralentissement : pression sur la {bank} "
                                "pour monter ses taux (ou ne pas les baisser). Taux courts en hausse, devise soutenue, "
                                "obligations et actions de croissance sous pression.")
        if latest >= 2.5:  # above target
            if down:  # but falling
                return "neutral", t("Above target but cooling: the central bank can wait; the front end stabilises.",  # otherwise
                                    "Au-dessus de la cible mais en ralentissement : la banque centrale peut attendre ; "
                                    "les taux courts se stabilisent.")
            return "hawkish", t("Above target and edging up: hike risk stays priced, real yields supported.",  # otherwise
                                "Au-dessus de la cible et en légère hausse : le risque de hausse des taux reste "
                                "intégré, les taux réels sont soutenus.")
        if latest < 1.5:  # below target
            return "dovish", t("Below target: room for rate cuts. Bullish for bonds, weaker currency.",
                               "Sous la cible : marge pour baisser les taux. Favorable aux obligations, devise plus faible.")
        if down:  # near target and falling
            return "dovish", t("Close to target and easing: supports a pause or cuts; bull steepening risk.",
                               "Proche de la cible et en baisse : plaide pour une pause ou des baisses ; risque de "
                               "pentification haussière (bull steepening).")
        return "neutral", t("Close to target: no pressure either way from inflation.",  # otherwise
                            "Proche de la cible : l'inflation ne pousse dans aucun sens.")
    # Growth: contraction or weak growth = dovish; above potential = hawkish (thresholds for annual or quarterly rates).
    if family in ("growth", "growth_q"):
        strong, weak = (2.5, 1.0) if family == "growth" else (0.6, 0.2)
        if latest < 0:  # contraction
            return "dovish", t("The economy is contracting: recession risk, rate cuts more likely, credit spreads widen.",
                               "L'économie se contracte : risque de récession, baisses de taux plus probables, "
                               "écartement des spreads de crédit.")
        if latest >= strong:  # above potential
            return "hawkish", t("Growth above potential: supports earnings and cyclicals but keeps rates higher for longer.",
                                "Croissance au-dessus du potentiel : soutient les bénéfices et les cycliques mais "
                                "maintient des taux élevés plus longtemps.")
        if latest < weak:  # weak growth
            return "dovish", t("Weak growth: defensives and bonds favoured; central bank more likely to ease.",
                               "Croissance faible : valeurs défensives et obligations favorisées ; assouplissement "
                               "plus probable.")
        return "neutral", t("Growth close to trend.", "Croissance proche de sa tendance.")  # otherwise
    # Unemployment: rising = dovish (less wage pressure); falling = hawkish.
    if family == "unemployment":
        if up and latest - previous >= 0.2:
            return "dovish", t("Labour market loosening: less wage pressure, argues for lower rates.",
                               "Le marché du travail se détend : moins de pression salariale, plaide pour des taux plus bas.")
        if down:  # unemployment falling
            return "hawkish", t("Labour market tightening: wage pressure, argues for higher rates.",
                                "Le marché du travail se tend : pression salariale, plaide pour des taux plus hauts.")
        return "neutral", t("Labour market broadly stable.", "Marché du travail globalement stable.")  # otherwise
    # Payrolls (thousands of jobs a month): strong hiring = hawkish; weak = dovish.
    if family == "payrolls":
        if latest >= 200:
            return "hawkish", t("Strong hiring: tight labour market; yields and the dollar tend to rise on the print.",
                                "Embauches solides : marché du travail tendu ; les taux et le dollar montent "
                                "généralement à la publication.")
        if latest < 50:  # fewer than 50 000 jobs a month
            return "dovish", t("Weak hiring: growth scare, Treasuries rally, more rate cuts priced.",
                               "Embauches faibles : crainte sur la croissance, les Treasuries montent, plus de "
                               "baisses de taux intégrées.")
        return "neutral", t("Hiring around its trend pace.", "Embauches proches de leur rythme tendanciel.")  # otherwise
    # Jobless claims (thousands a week): high or rising = dovish.
    if family == "claims":
        if latest >= 260:
            return "dovish", t("Layoffs picking up: an early sign of a softer labour market.",
                               "Les licenciements augmentent : premier signe d'un marché du travail moins solide.")
        if up:  # claims rising
            return "dovish", t("Claims rising from low levels: watch for a trend.",
                               "Inscriptions en hausse depuis un niveau bas : à surveiller.")
        return "neutral", t("Layoffs remain low.", "Les licenciements restent faibles.")  # otherwise
    # Retail sales (% a month): strong = hawkish; negative = dovish.
    if family == "consumption":
        if latest >= 0.5:
            return "hawkish", t("Strong consumer spending: supports growth and inflation, rates up.",
                                "Consommation dynamique : soutient la croissance et l'inflation, taux en hausse.")
        if latest < 0:  # spending fell
            return "dovish", t("Spending fell: consumers under pressure, growth at risk.",
                               "La consommation recule : ménages sous pression, croissance menacée.")
        return "neutral", t("Spending growing moderately.", "Consommation en hausse modérée.")  # otherwise
    # Consumer sentiment: falling = dovish.
    if family == "sentiment":
        if up:
            return "neutral", t("Confidence improving: supports future spending.",
                                "La confiance s'améliore : soutient la consommation à venir.")
        if down:  # sentiment falling
            return "dovish", t("Confidence falling: households may cut spending.",
                               "La confiance recule : les ménages pourraient réduire leurs dépenses.")
        return "neutral", t("Confidence unchanged.", "Confiance inchangée.")  # otherwise
    # Philadelphia Fed manufacturing index: above +10 expansion, below −10 contraction.
    if family == "pmi":
        if latest > 10:
            return "hawkish", t("Manufacturing expanding clearly (index above zero): cyclicals and commodities supported.",
                                "L'industrie progresse nettement (indice au-dessus de zéro) : cycliques et matières "
                                "premières soutenues.")
        if latest < -10:  # clear contraction
            return "dovish", t("Manufacturing contracting (index below zero): industrial slowdown.",
                               "L'industrie se contracte (indice sous zéro) : ralentissement industriel.")
        return "neutral", t("Manufacturing roughly flat (index near zero).", "Industrie à peu près stable (indice proche de zéro).")  # otherwise
    # Trade balance: a widening deficit is a drag on GDP.
    if family == "trade":
        if up:
            return "neutral", t("Deficit narrowing: smaller drag on GDP.", "Le déficit se réduit : moindre frein au PIB.")
        return "neutral", t("Deficit widening: imports outpace exports, a drag on GDP growth.",  # otherwise
                            "Le déficit se creuse : les importations dépassent les exportations, ce qui pèse sur le PIB.")
    # Public debt ratio: rising = more bond supply and a higher term premium.
    if family == "debt":
        if up:
            return "hawkish", t("Debt ratio rising: more bond supply, higher term premium, risk of a steeper curve.",
                                "Ratio de dette en hausse : plus d'émissions, prime de terme plus élevée, risque de "
                                "pentification de la courbe.")
        return "neutral", t("Debt ratio stable or falling.", "Ratio de dette stable ou en baisse.")  # otherwise
    # Unknown family: no reading.
    return "neutral", ""


# --- News rules (keywords -> theme -> asset classes, why it matters, consequences) ---------
# Keywords are matched on the (English) headlines; texts are bilingual.
# News themes: keyword pattern, why it matters, assets affected, usual reaction if up / down (bilingual).
NEWS_THEMES = [
    dict(key="cb", name=("Central banks & rates", "Banques centrales et taux"), assets=["rates", "fx", "equity", "fi"],
         chart="DGS2",
         pattern=r"\b(fed|fomc|warsh|powell|ecb|lagarde|bank of england|boe|bailey|boj|bank of japan|ueda|snb|"
                 r"rate (hike|cut|decision|path)|interest rates?|monetary policy|policymakers?|hawkish|dovish|"
                 r"central bank|basis points?|federal reserve)\b",
         why=("Policy-rate expectations set the front end of the curve, the currency and the discount rate used to "
              "value equities.",
              "Les anticipations de taux directeurs fixent le court terme de la courbe, la devise et le taux "
              "d'actualisation des actions."),
         if_up=("Hawkish tone → 2Y yields and the currency up, curve flattens, growth/tech equities lag.",
                "Ton restrictif → taux 2 ans et devise en hausse, la courbe s'aplatit, les valeurs de croissance reculent."),
         if_down=("Dovish tone → bull steepening, weaker currency, equities and credit supported.",
                  "Ton accommodant → pentification haussière, devise plus faible, actions et crédit soutenus.")),
    dict(key="infl", name=("Inflation", "Inflation"), assets=["rates", "fi", "fx", "commo"], chart="DGS10",
         pattern=r"\b(inflation|cpi|pce|hicp|consumer prices?|price pressures?|wages?|deflation|core prices)\b",
         why=("Inflation surprises move rate expectations, breakevens and real yields at once.",
              "Une surprise d'inflation fait bouger en même temps les anticipations de taux, l'inflation anticipée "
              "(breakevens) et les taux réels."),
         if_up=("Hotter than expected → yields up (bear flattening), USD up, gold and long-duration assets down.",
                "Plus forte que prévu → taux en hausse (aplatissement baissier), USD en hausse, or et actifs de "
                "longue duration en baisse."),
         if_down=("Cooler than expected → bonds rally, rate cuts priced, equities and gold supported.",
                  "Plus faible que prévu → les obligations montent, des baisses de taux sont intégrées, actions et or "
                  "soutenus.")),
    dict(key="growth", name=("Growth & jobs", "Croissance et emploi"), assets=["equity", "rates", "credit"], chart="^GSPC",
         pattern=r"\b(gdp|payrolls?|jobs?|unemployment|jobless|labou?r market|recession|economic growth|"
                 r"economy|pmi|manufacturing|retail sales|consumer spending|layoffs?|hiring)\b",
         why=("Growth news drives earnings expectations, credit risk and the pace of policy changes.",
              "Les nouvelles sur la croissance guident les attentes de bénéfices, le risque de crédit et le rythme "
              "de la politique monétaire."),
         if_up=("Strong data → cyclicals and yields up, credit spreads tighter, defensives lag.",
                "Données solides → cycliques et taux en hausse, spreads de crédit resserrés, défensives à la traîne."),
         if_down=("Weak data → Treasuries rally, defensives outperform, high-yield spreads widen.",
                  "Données faibles → les Treasuries montent, les défensives surperforment, les spreads high yield "
                  "s'écartent.")),
    dict(key="energy", name=("Energy & oil", "Énergie et pétrole"), assets=["commo", "fx", "rates", "equity"], chart="BZ=F",
         pattern=r"\b(oil|crude|brent|wti|opec\+?|natural gas|lng|energy prices?|refiner(y|ies)|gasoline|"
                 r"barrels?|pipeline)\b",
         why=("Energy feeds headline inflation and the terms of trade of importers and exporters.",
              "L'énergie alimente l'inflation globale et les termes de l'échange des pays importateurs et exportateurs."),
         if_up=("Oil up → breakevens and yields up, energy stocks and CAD/NOK up; EUR, JPY, INR and airlines hurt.",
                "Pétrole en hausse → inflation anticipée et taux en hausse, valeurs pétrolières, CAD et NOK en "
                "hausse ; EUR, JPY, INR et compagnies aériennes pénalisés."),
         if_down=("Oil down → less inflation pressure, relief for importers and consumers, energy stocks lag.",
                  "Pétrole en baisse → moins de pression inflationniste, soulagement pour les importateurs et les "
                  "consommateurs, valeurs pétrolières à la traîne.")),
    dict(key="geo", name=("Geopolitics", "Géopolitique"), assets=["commo", "fx", "equity", "vol"], chart="GC=F",
         pattern=r"\b(war|conflict|missiles?|attacks?|strikes? on|sanctions?|military|iran|israel|gaza|"
                 r"russia|ukraine|middle east|taiwan|strait of hormuz|red sea|ceasefire|troops|geopolitic\w*|"
                 r"nato|escalat\w*)\b",
         why=("Geopolitical shocks trigger risk-off flows and can disrupt energy and trade routes.",
              "Les chocs géopolitiques déclenchent une aversion au risque et peuvent perturber l'énergie et les "
              "routes commerciales."),
         if_up=("Escalation → gold, CHF, JPY and Treasuries up; equities down, VIX and oil up.",
                "Escalade → or, CHF, JPY et Treasuries en hausse ; actions en baisse, VIX et pétrole en hausse."),
         if_down=("De-escalation → risk-on: equities up, oil and gold give back their premium.",
                  "Désescalade → appétit pour le risque : actions en hausse, le pétrole et l'or perdent leur prime.")),
    dict(key="trade", name=("Trade & tariffs", "Commerce et droits de douane"), assets=["fx", "equity", "commo"],
         chart="USDCNH=X",
         pattern=r"\b(tariffs?|trade (war|deal|talks|tensions|deficit)|exports?|imports?|customs|"
                 r"protectionis\w*|supply chains?)\b",
         why=("Tariffs change growth, inflation and currency flows between trading partners.",
              "Les droits de douane modifient la croissance, l'inflation et les flux de change entre partenaires."),
         if_up=("New tariffs → exporters' currencies (CNH, MXN, EUR) weaker, inflation up, global equities down.",
                "Nouveaux droits de douane → devises des exportateurs (CNH, MXN, EUR) plus faibles, inflation en "
                "hausse, actions mondiales en baisse."),
         if_down=("Trade deal → relief rally in exporters, EM currencies and industrial metals.",
                  "Accord commercial → rebond des exportateurs, des devises émergentes et des métaux industriels.")),
    dict(key="earn", name=("Earnings & corporate", "Résultats et entreprises"), assets=["equity", "credit"], chart="^GSPC",
         pattern=r"\b(earnings|profits?|revenues?|guidance|quarterly results|results|beats?|misses|outlook|"
                 r"ipo|mergers?|acquisitions?|buybacks?|dividends?|shares (rose|fell|jumped|slid))\b",
         why=("Company results reprice the stock, its sector and the issuer's credit spread.",
              "Les résultats d'une entreprise font bouger l'action, son secteur et le spread de crédit de l'émetteur."),
         if_up=("Beat or raised guidance → stock and sector up, issuer spreads tighter.",
                "Résultats supérieurs aux attentes ou objectifs relevés → action et secteur en hausse, spreads de "
                "l'émetteur resserrés."),
         if_down=("Miss or cut guidance → stock down, read-across to the sector, spreads wider.",
                  "Résultats décevants ou objectifs abaissés → action en baisse, contagion au secteur, spreads plus larges.")),
    dict(key="tech", name=("Tech & AI", "Tech et IA"), assets=["equity"], chart="^IXIC",
         pattern=r"\b(ai|artificial intelligence|nvidia|chips?|semiconductors?|data cent(er|re)s?|openai|"
                 r"microsoft|alphabet|google|apple|meta|amazon|tesla|big tech|magnificent)\b",
         why=("Mega-cap tech is about a third of the S&P 500: its news moves the whole index.",
              "Les géants de la tech pèsent environ un tiers du S&P 500 : leurs nouvelles font bouger tout l'indice."),
         if_up=("Strong AI demand → Nasdaq and semiconductors up, index concentration rises.",
                "Forte demande liée à l'IA → Nasdaq et semi-conducteurs en hausse, l'indice se concentre davantage."),
         if_down=("AI doubts or capex cuts → Nasdaq underperforms, rotation to value.",
                  "Doutes sur l'IA ou baisse des investissements → le Nasdaq sous-performe, rotation vers la value.")),
    dict(key="credit", name=("Credit & banks", "Crédit et banques"), assets=["credit", "equity", "rates"], chart="HYG",
         pattern=r"\b(defaults?|bankruptc\w*|downgrades?|credit (markets?|spreads?|rating)|private credit|"
                 r"junk bonds?|high.yield|leveraged loans?|bank (failure|run)|lenders?|liquidity)\b",
         why=("Credit stress raises funding costs and can spread to banks and equities.",
              "Les tensions sur le crédit renchérissent le financement et peuvent gagner les banques et les actions."),
         if_up=("Stress → high-yield spreads wider, financials down, flight to Treasuries.",
                "Tensions → spreads high yield plus larges, valeurs financières en baisse, fuite vers les Treasuries."),
         if_down=("Calm → spreads tighten, credit carry trades work.",
                  "Accalmie → les spreads se resserrent, le portage en crédit fonctionne.")),
    dict(key="fx", name=("Currencies", "Devises"), assets=["fx"], chart="DX-Y.NYB",
         pattern=r"\b(dollar|euro|yen|sterling|pound|yuan|renminbi|swiss franc|currenc(y|ies)|forex|"
                 r"exchange rates?|intervention|devaluation)\b",
         why=("Currency moves change global financial conditions and the returns of foreign assets.",
              "Les mouvements de change modifient les conditions financières mondiales et le rendement des actifs étrangers."),
         if_up=("Stronger USD → tighter global conditions, EM and commodities under pressure.",
                "Dollar plus fort → conditions mondiales plus restrictives, émergents et matières premières sous pression."),
         if_down=("Weaker USD → relief for EM, commodities and non-US earnings.",
                  "Dollar plus faible → soulagement pour les émergents, les matières premières et les bénéfices hors US.")),
    dict(key="china", name=("China", "Chine"), assets=["commo", "fx", "equity"], chart="HG=F",
         pattern=r"\b(china|chinese|beijing|pboc|xi jinping|hong kong|property sector|evergrande|stimulus)\b",
         why=("China is the marginal buyer of metals and a key driver of Asian and emerging assets.",
              "La Chine est l'acheteur marginal de métaux et un moteur clé des actifs asiatiques et émergents."),
         if_up=("Stimulus → copper, AUD and emerging equities up.",
                "Relance → cuivre, AUD et actions émergentes en hausse."),
         if_down=("Slowdown → metals, AUD and Chinese equities down; deflation exported.",
                  "Ralentissement → métaux, AUD et actions chinoises en baisse ; la Chine exporte sa déflation.")),
    dict(key="fiscal", name=("Fiscal & debt", "Budget et dette publique"), assets=["rates", "fi", "fx"], chart="DGS30",
         pattern=r"\b(deficits?|budget|treasury auctions?|debt ceiling|shutdown|fiscal|spending bill|"
                 r"bond supply|gilts?|oats?|btps?|sovereign debt|credit rating)\b",
         why=("More government borrowing raises bond supply and the term premium.",
              "Davantage d'emprunts publics, c'est plus d'offre obligataire et une prime de terme plus élevée."),
         if_up=("Bigger deficits → long-end yields up (bear steepening); the currency can weaken (UK 2022).",
                "Déficits plus importants → hausse des taux longs (pentification baissière) ; la devise peut "
                "s'affaiblir (Royaume-Uni, 2022)."),
         if_down=("Fiscal consolidation → long-end rally, curve flattens.",
                  "Consolidation budgétaire → les taux longs baissent, la courbe s'aplatit.")),
    dict(key="crypto", name=("Crypto", "Cryptoactifs"), assets=["fx"], chart="BTC-USD",
         pattern=r"\b(bitcoin|crypto\w*|ether(eum)?|stablecoins?|blockchain)\b",
         why=("Crypto is a high-beta risk asset increasingly linked to tech equities and liquidity.",
              "Les cryptoactifs sont des actifs risqués à bêta élevé, de plus en plus liés à la tech et à la liquidité."),
         if_up=("Rally → risk appetite high, often alongside the Nasdaq.",
                "Hausse → fort appétit pour le risque, souvent avec le Nasdaq."),
         if_down=("Sell-off → deleveraging that can spill into speculative equities.",
                  "Chute → désendettement qui peut gagner les actions spéculatives.")),
]
# Compile each theme's pattern once (case-insensitive).
for _t in NEWS_THEMES:
    _t["regex"] = re.compile(_t["pattern"], re.IGNORECASE)

# Words that give a headline a positive or negative tone.
POSITIVE = re.compile(r"\b(surges?|soars?|jumps?|rises?|rall(y|ies)|gains?|beats?|record|higher|climbs?|"
                      r"strong(er)?|boosts?|rebounds?|eases?|cools?|deal|upgrades?)\b", re.IGNORECASE)
# Negative words (falls, misses, recession, downgrades...).
NEGATIVE = re.compile(r"\b(falls?|drops?|slumps?|plunges?|slides?|tumbles?|miss(es)?|lower|weak(er|ens)?|"
                      r"declines?|loss(es)?|fears?|warns?|crisis|sell-?off|recession|downgrades?|escalat\w*|"
                      r"attacks?|defaults?)\b", re.IGNORECASE)
# Central-bank feeds: always relevant.
CB_SOURCES = {"Federal Reserve", "ECB", "Bank of England"}


def classify(title: str, summary: str, source: str) -> dict:
    """Rule-based reading of one headline: themes (most keyword hits first, title counts double),
    asset classes, tone, importance."""
    # Search title and summary together.
    text = f"{title} {summary}"
    scored = []  # (−hits, position, theme) for each theme found
    # Score each theme: a keyword in the title counts twice, in the summary once.
    for i, th in enumerate(NEWS_THEMES):
        hits = 2 * len(th["regex"].findall(title)) + len(th["regex"].findall(summary or ""))
        if hits:  # theme found in this headline
            scored.append((-hits, i, th))  # minus hits so that sorting puts the most hits first
    # Themes sorted by score (ties keep the list order).
    themes = [th for _, _, th in sorted(scored, key=lambda x: (x[0], x[1]))]
    # A central-bank headline with no keyword still belongs to the 'central banks' theme.
    if source in CB_SOURCES and not themes:
        themes = [NEWS_THEMES[0]]
    # Tone = which word list has more hits.
    pos, neg = len(POSITIVE.findall(text)), len(NEGATIVE.findall(text))
    tone = "positive" if pos > neg else "negative" if neg > pos else "neutral"  # more positive words: positive; more negative: negative; else neutral
    # Asset classes affected, without duplicates, in theme order.
    assets = []
    for th in themes:  # themes in order of importance
        for a in th["assets"]:
            if a not in assets:  # add each asset class once
                assets.append(a)
    # Ranking score: more themes, central-bank source and a clear tone come first.
    score = 2 * len(themes) + (3 if source in CB_SOURCES else 0) + (1 if tone != "neutral" else 0)
    return {"themes": themes, "assets": assets, "tone": tone, "score": score}  # everything the News page needs for one headline

