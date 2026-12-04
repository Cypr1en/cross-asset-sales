"""Introduction: who built the dashboard, how it works, and a map of the pages."""

# Streamlit, design system and language helper.
import streamlit as st

from cas import ui  # design system
from cas.i18n import t  # English / French text

# Public LinkedIn profile.
LINKEDIN = "https://www.linkedin.com/in/cyprien-ollive"

# One card per page of the dashboard: asset class, title and summary in both languages.
PAGES = [  # (asset key, English title, French title, English summary, French summary)
    ("cross", "Overview", "Vue d'ensemble",
     "One screen across asset classes: moves, a cross-asset heatmap, the market regime and the day's talking points.",
     "Un écran pour toutes les classes d'actifs : variations, carte de chaleur, régime de marché et points clés du jour."),
    ("news", "News", "Actualités",
     "Headlines from official and market feeds, sorted by theme, with what each theme means for prices.",
     "Titres issus de flux officiels et de marché, classés par thème, avec l'effet de chaque thème sur les prix."),
    ("macro", "Macro & central banks", "Macro et banques centrales",
     "Policy rates, inflation, growth and jobs in the US and the euro area, and what the market prices for the Fed.",
     "Taux directeurs, inflation, croissance et emploi aux États-Unis et en zone euro, et ce que le marché anticipe "
     "pour la Fed."),
    ("equity", "Equity", "Actions",
     "Indices, sectors, styles, valuations and the biggest S&P 500 movers.",
     "Indices, secteurs, styles, valorisations et plus fortes variations du S&P 500."),
    ("rates", "Rates", "Taux",
     "US, euro and UK yield curves, slopes, forwards and real rates.",
     "Courbes de taux américaine, européenne et britannique, pentes, taux forward et taux réels."),
    ("credit", "Credit", "Crédit",
     "Investment-grade and high-yield spreads, their history and the credit ETFs clients trade.",
     "Spreads investment grade et high yield, leur historique et les ETF crédit traités par les clients."),
    ("fi", "Fixed income", "Obligations",
     "A bond calculator: price, yield, duration, convexity and scenario P&L.",
     "Calculateur obligataire : prix, rendement, duration, convexité et P&L de scénario."),
    ("commo", "Commodities", "Matières premières",
     "Energy, metals and agriculture, futures curves (contango, backwardation) and their drivers.",
     "Énergie, métaux et agriculture, courbes de contrats à terme (contango, backwardation) et leurs moteurs."),
    ("fx", "FX", "Change",
     "Spot, currency strength, forwards and FX swaps, carry and option-implied volatility.",
     "Comptant, force des devises, change à terme et swaps de change, portage et volatilité implicite."),
    ("struct", "Structured products", "Produits structurés",
     "Autocall, Phoenix, reverse convertible, capital protected, CLN: how they work, priced live by Monte Carlo.",
     "Autocall, Phoenix, reverse convertible, capital garanti, CLN : fonctionnement et pricing en direct par "
     "Monte Carlo."),
    ("deriv", "Greeks & options", "Grecques et options",
     "Black-Scholes Greeks you can move, a scenario P&L and the real S&P 500 volatility surface.",
     "Grecques Black-Scholes à manipuler, P&L de scénario et vraie surface de volatilité du S&P 500."),
]


# A simple card: coloured dot, title and text.
def _card(title: str, colour: str, body: str) -> str:
    return f'<div class="cas-card"><h4><i style="background:{colour}"></i>{ui.esc(title)}</h4>{body}</div>'


# Draw the introduction page.
def render():
    accent = ui.ASSET["cross"][1]
    # Header: name, role and a short presentation.
    ui.show(f"""
    <div class="cas-hero" style="--accent:{accent}">
    <div class="cas-kicker"><span class="dot"></span>{t("Cross-asset sales dashboard", "Tableau de bord ventes cross-asset")}</div>
    <h1>Cyprien Ollive</h1>
    <p class="role">{t("MSc Financial Markets &amp; Investments student, SKEMA Business School",
                       "Étudiant en MSc Financial Markets &amp; Investments, SKEMA Business School")}</p>
    <p class="pitch">{t(
        "I built this dashboard in Python to follow markets the way a cross-asset sales desk does: equities, rates, "
        "credit, FX, commodities, structured products and options on one site. Every figure comes with one sentence "
        "that explains it, and most sections end with the angle I would pitch to a client.",
        "J'ai construit ce tableau de bord en Python pour suivre les marchés comme le fait un desk de vente "
        "cross-asset : actions, taux, crédit, change, matières premières, produits structurés et options sur un seul "
        "site. Chaque chiffre est accompagné d'une phrase qui l'explique, et la plupart des sections se terminent par "
        "l'angle que je présenterais à un client.")}</p>
    <a class="cas-btn" href="{LINKEDIN}" target="_blank" rel="noopener">LinkedIn ↗</a>
    </div>""")

    # Profile cards: education, experience, certifications, languages.
    ui.section(t("Profile", "Profil"))
    c = ui.pal()["SERIES"]  # palette colours for the cards
    cards = [  # one card each: education, experience, certifications, languages
        _card(t("Education", "Formation"), c[0], t(
            "<ul><li><b>SKEMA Business School</b>, MSc Financial Markets &amp; Investments (M2), Sophia Antipolis, "
            "2026-2027</li><li>Grande École programme; M1 CFA Track with a semester on the Raleigh campus "
            "(United States)</li></ul>",
            "<ul><li><b>SKEMA Business School</b>, MSc Financial Markets &amp; Investments (M2), Sophia Antipolis, "
            "2026-2027</li><li>Programme Grande École ; M1 CFA Track avec un semestre sur le campus de Raleigh "
            "(États-Unis)</li></ul>")),
        _card(t("Experience", "Expérience"), c[1], t(
            "<ul><li><b>Crédit Agricole</b>, Cross-Asset Sales intern (FX, rates, structured products), "
            "July-December 2025</li><li><b>Société Générale</b>, Market Risk intern (New Product Committee), "
            "January-June 2025</li></ul>",
            "<ul><li><b>Crédit Agricole</b>, stagiaire Cross-Asset Sales (change, taux, produits structurés), "
            "juillet-décembre 2025</li><li><b>Société Générale</b>, stagiaire Risques de marché (comité nouveaux "
            "produits), janvier-juin 2025</li></ul>")),
        _card(t("Certifications and languages", "Certifications et langues"), c[2], t(
            "<ul><li><b>CFA Level I</b> passed (August 2026)</li><li><b>AMF</b> certification</li>"
            "<li>French (native), English (fluent, C1), Italian (intermediate)</li></ul>",
            "<ul><li><b>CFA niveau I</b> réussi (août 2026)</li><li>Certification <b>AMF</b></li>"
            "<li>Français (langue maternelle), anglais (courant, C1), italien (intermédiaire)</li></ul>")),
        _card(t("Looking for", "Recherche"), c[3], t(
            "<p>A <b>6-month end-of-studies internship</b> in financial markets (sales, structuring or trading), "
            "starting April 2027.</p>",
            "<p>Un <b>stage de fin d'études de 6 mois</b> en salle des marchés (vente, structuration ou trading), "
            "à partir d'avril 2027.</p>")),
    ]
    ui.show('<div class="cas-grid">' + "".join(cards) + "</div>")  # the four profile cards

    # How the dashboard works: data sources, refresh, method.
    ui.section(t("How the dashboard works", "Comment fonctionne le tableau de bord"))
    steps = [  # how the dashboard works: (step title, explanation)
        (t("1 · Data", "1 · Données"), t(
            "Free public sources only: Yahoo Finance (prices, futures, options), FRED (US rates, spreads, macro), the "
            "ECB, the BIS and the Bank of England (curves, policy rates) and official RSS feeds. Prices refresh every "
            "15 minutes, macro series every few hours.",
            "Uniquement des sources publiques gratuites : Yahoo Finance (cours, contrats à terme, options), FRED (taux "
            "américains, spreads, macro), la BCE, la BRI et la Banque d'Angleterre (courbes, taux directeurs) et des "
            "flux RSS officiels. Les cours se mettent à jour toutes les 15 minutes, les séries macro toutes les "
            "quelques heures.")),
        (t("2 · Analysis", "2 · Analyse"), t(
            "The maths runs in Python: returns and percentiles, curve slopes and forwards, Black-Scholes and Greeks, "
            "covered interest parity, implied volatility from option chains, the Fed path from futures and a Monte "
            "Carlo pricer for structured products.",
            "Les calculs tournent en Python : rendements et percentiles, pentes de courbe et taux forward, "
            "Black-Scholes et grecques, parité des taux d'intérêt couverte, volatilité implicite tirée des chaînes "
            "d'options, trajectoire de la Fed déduite des futures et pricer Monte Carlo pour les produits structurés.")),
        (t("3 · Explanation", "3 · Explication"), t(
            "Each chart has a one-line note; coloured boxes say how to read it, the link with other asset classes "
            "and the sales angle. Grey boxes state the limits of free data.",
            "Chaque graphique a une note d'une ligne ; des encadrés de couleur expliquent comment le lire, le lien "
            "avec les autres classes d'actifs et l'angle commercial. Les encadrés gris indiquent les limites des "
            "données gratuites.")),
    ]
    ui.show('<div class="cas-grid">' + "".join(  # one card per step
        f'<div class="cas-card" style="--accent:{accent}"><div class="cas-step">{ui.esc(a)}</div><p>{b}</p></div>'
        for a, b in steps) + "</div>")
    ui.insight("read", t(  # how to use the language and layout switches
        "Use the two switches in the sidebar, under the page list, to switch between <b>French and English</b> and between the "
        "<b>Classic</b> layout (light) and the <b>Terminal</b> layout (dark, monospace, market-screen style). "
        "Pages are listed in the sidebar; hover any chart for exact values.",
        "Les deux sélecteurs de la barre latérale, sous la liste des pages, permettent de passer du <b>français à l'anglais</b> et de la mise en page "
        "<b>Classique</b> (claire) à la mise en page <b>Terminal</b> (sombre, police à chasse fixe, style écran de "
        "marché). Les pages sont listées dans la barre latérale ; survolez un graphique pour voir les valeurs "
        "exactes."), title=t("Language and layout", "Langue et mise en page"))

    # One card per page.
    ui.section(t("Pages", "Pages"))
    ui.show('<div class="cas-grid">' + "".join(  # one card per page of the dashboard
        _card(t(en, fr), ui.ASSET[k][1], f"<p>{t(den, dfr)}</p>") for k, en, fr, den, dfr in PAGES) + "</div>")

    # Tools used, then the limits of free data.
    ui.section(t("Built with", "Technologies"))
    ui.show('<div class="cas-grid">' + _card("Python", ui.ASSET["about"][1], t(  # one card: the tools used
        "<p>Streamlit (interface), pandas and NumPy (data and maths), Plotly (charts), yfinance and requests (data "
        "feeds). Open source, deployed on Streamlit Community Cloud.</p>",
        "<p>Streamlit (interface), pandas et NumPy (données et calculs), Plotly (graphiques), yfinance et requests "
        "(flux de données). Code ouvert, déployé sur Streamlit Community Cloud.</p>")) + "</div>")
    ui.insight("warn", t(  # limits of free data
        "Personal educational project. Data are free, can be delayed (about 15 minutes for Yahoo Finance) or "
        "occasionally missing, and pricing models are simplified. Nothing here is investment advice.",
        "Projet personnel à visée pédagogique. Les données sont gratuites, parfois différées (environ 15 minutes pour "
        "Yahoo Finance) ou ponctuellement manquantes, et les modèles de valorisation sont simplifiés. Rien ici ne "
        "constitue un conseil en investissement."), title=t("Disclaimer", "Avertissement"))
    # Space at the bottom of the page.
    st.html("<div style='height:.5rem'></div>")
