"""Instrument catalogue: (label, source, id, asset class, kind, unit).

source  y = Yahoo Finance, f = FRED, e = ECB AAA curve tenor, b = Bank of England IADB code
kind    price = % changes, rate = bp changes, level = point changes (volatility indices)
"""

# Overview page: for each asset class, the instruments shown, their source and how their move is measured.
OVERVIEW = {
    "Equities": [
        ("S&P 500", "y", "^GSPC", "equity", "price", ""),
        ("Nasdaq Composite", "y", "^IXIC", "equity", "price", ""),
        ("Euro Stoxx 50", "y", "^STOXX50E", "equity", "price", ""),
        ("CAC 40", "y", "^FCHI", "equity", "price", ""),
        ("DAX", "y", "^GDAXI", "equity", "price", ""),
        ("FTSE 100", "y", "^FTSE", "equity", "price", ""),
        ("Nikkei 225", "y", "^N225", "equity", "price", ""),
        ("Hang Seng", "y", "^HSI", "equity", "price", ""),
    ],
    "Rates": [
        ("US 2Y", "f", "DGS2", "rates", "rate", "%"),
        ("US 10Y", "f", "DGS10", "rates", "rate", "%"),
        ("US 30Y", "f", "DGS30", "rates", "rate", "%"),
        ("Euro AAA 10Y (≈ Bund)", "e", "10Y", "rates", "rate", "%"),
        ("UK 10Y gilt (zero)", "b", "IUDMNZC", "rates", "rate", "%"),
        ("US 10Y real (TIPS)", "f", "DFII10", "rates", "rate", "%"),
    ],
    "Credit": [
        ("US IG spread (OAS)", "f", "BAMLC0A0CM", "credit", "rate", "%"),
        ("US HY spread (OAS)", "f", "BAMLH0A0HYM2", "credit", "rate", "%"),
        ("Euro HY spread (OAS)", "f", "BAMLHE00EHYIOAS", "credit", "rate", "%"),
    ],
    "FX": [
        ("EUR/USD", "y", "EURUSD=X", "fx", "price", ""),
        ("USD/JPY", "y", "USDJPY=X", "fx", "price", ""),
        ("GBP/USD", "y", "GBPUSD=X", "fx", "price", ""),
        ("USD/CHF", "y", "USDCHF=X", "fx", "price", ""),
        ("USD/CNH", "y", "USDCNH=X", "fx", "price", ""),
        ("Dollar index (DXY)", "y", "DX-Y.NYB", "fx", "price", ""),
    ],
    "Commodities": [
        ("Brent", "y", "BZ=F", "commo", "price", "$/bbl"),
        ("WTI", "y", "CL=F", "commo", "price", "$/bbl"),
        ("Natural gas TTF", "y", "TTF=F", "commo", "price", "€/MWh"),
        ("Gold", "y", "GC=F", "commo", "price", "$/oz"),
        ("Copper", "y", "HG=F", "commo", "price", "$/lb"),
        ("Wheat", "y", "ZW=F", "commo", "price", "¢/bu"),
    ],
    "Volatility": [
        ("VIX (S&P 500)", "y", "^VIX", "vol", "level", ""),
        ("VVIX (vol of VIX)", "y", "^VVIX", "vol", "level", ""),
        ("MOVE (UST vol)", "y", "^MOVE", "vol", "level", ""),
        ("OVX (oil vol)", "y", "^OVX", "vol", "level", ""),
        ("GVZ (gold vol)", "y", "^GVZ", "vol", "level", ""),
    ],
}

# Equity indices of the Equity page (Yahoo tickers).
EQUITY_INDICES = {
    "United States": [("S&P 500", "^GSPC"), ("Nasdaq 100", "^NDX"), ("Dow Jones", "^DJI"),
                      ("Russell 2000", "^RUT")],
    "Europe": [("Euro Stoxx 50", "^STOXX50E"), ("Stoxx 600", "^STOXX"), ("CAC 40", "^FCHI"),
               ("DAX", "^GDAXI"), ("FTSE 100", "^FTSE"), ("FTSE MIB", "FTSEMIB.MI"), ("IBEX 35", "^IBEX"),
               ("SMI", "^SSMI")],
    "Asia & EM": [("Nikkei 225", "^N225"), ("Hang Seng", "^HSI"), ("CSI 300", "000300.SS"),
                  ("KOSPI", "^KS11"), ("Nifty 50", "^NSEI"), ("Bovespa", "^BVSP")],
}

# US sector ETFs (SPDR), and which sectors count as cyclical.
US_SECTORS = [("Technology", "XLK"), ("Communication", "XLC"), ("Consumer discretionary", "XLY"),
              ("Financials", "XLF"), ("Industrials", "XLI"), ("Materials", "XLB"), ("Energy", "XLE"),
              ("Health care", "XLV"), ("Consumer staples", "XLP"), ("Utilities", "XLU"),
              ("Real estate", "XLRE")]
# Sectors counted as cyclical (the others are defensive) on the Equity page.
CYCLICAL = {"Technology", "Communication", "Consumer discretionary", "Financials", "Industrials",
            "Materials", "Energy"}
# Style ETFs (growth, value, momentum, quality, size).
STYLES = [("Growth (Russell 1000 G)", "IWF"), ("Value (Russell 1000 V)", "IWD"), ("Momentum", "MTUM"),
          ("Quality", "QUAL"), ("Min volatility", "USMV"), ("Small caps", "IWM"), ("Equal weight S&P", "RSP")]
# Largest US companies, used for valuations and earnings dates.
MEGA_CAPS = ("NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "BRK-B", "JPM",
             "LLY", "V", "WMT", "XOM", "ORCL")

# US Treasury constant-maturity yields on FRED, by tenor.
UST = [("1M", "DGS1MO"), ("3M", "DGS3MO"), ("6M", "DGS6MO"), ("1Y", "DGS1"), ("2Y", "DGS2"), ("3Y", "DGS3"),
       ("5Y", "DGS5"), ("7Y", "DGS7"), ("10Y", "DGS10"), ("20Y", "DGS20"), ("30Y", "DGS30")]
# OECD monthly 10-year government yields (no free daily source per country).
OECD_10Y = [("United States", "IRLTLT01USM156N"), ("Germany (Bund)", "IRLTLT01DEM156N"),
            ("France (OAT)", "IRLTLT01FRM156N"), ("Italy (BTP)", "IRLTLT01ITM156N"),
            ("Spain (Bonos)", "IRLTLT01ESM156N"), ("United Kingdom (Gilt)", "IRLTLT01GBM156N"),
            ("Japan (JGB)", "IRLTLT01JPM156N"), ("Switzerland", "IRLTLT01CHM156N")]
# UK gilt zero-coupon yields from the Bank of England (series code, maturity in years).
GILT = [("Bank Rate", "IUDBEDR", 0.0), ("5Y", "IUDSNZC", 5.0), ("10Y", "IUDMNZC", 10.0), ("20Y", "IUDLNZC", 20.0)]

# ICE BofA corporate spreads (option-adjusted) on FRED, by rating.
CREDIT_OAS = [  # (label, FRED id, rating bucket, region)
    ("AAA", "BAMLC0A1CAAA", "IG", "US"), ("AA", "BAMLC0A2CAA", "IG", "US"), ("A", "BAMLC0A3CA", "IG", "US"),
    ("BBB", "BAMLC0A4CBBB", "IG", "US"), ("BB", "BAMLH0A1HYBB", "HY", "US"), ("B", "BAMLH0A2HYB", "HY", "US"),
    ("CCC & lower", "BAMLH0A3HYC", "HY", "US"),
]
# Headline credit indices, effective yields and credit ETFs.
CREDIT_INDICES = [("US investment grade", "BAMLC0A0CM", "IG", "US"),
                  ("US high yield", "BAMLH0A0HYM2", "HY", "US"),
                  ("Euro high yield", "BAMLHE00EHYIOAS", "HY", "Euro area"),
                  ("EM corporates", "BAMLEMCBPIOAS", "Mixed", "Emerging markets")]
# Effective yields (%) of the two main ICE BofA indices.
CREDIT_YIELDS = [("US IG effective yield", "BAMLC0A0CMEY"), ("US HY effective yield", "BAMLH0A0HYM2EY")]
# Credit ETFs (Yahoo tickers) for the price table.
CREDIT_ETFS = [("LQD · US IG corporates", "LQD"), ("HYG · US high yield", "HYG"), ("JNK · US high yield", "JNK"),
               ("EMB · EM sovereign USD", "EMB"), ("IEAC · Euro IG corporates", "IEAC.L"),
               ("IHYG · Euro high yield", "IHYG.L"), ("BKLN · US leveraged loans", "BKLN")]

# Bond ETFs with an indicative duration, for the fixed-income page.
BOND_ETFS = [("SHY", "US Treasuries 1-3Y", 2.0), ("IEI", "US Treasuries 3-7Y", 5.0),
             ("IEF", "US Treasuries 7-10Y", 10.0), ("TLT", "US Treasuries 20Y+", 20.0),
             ("TIP", "US TIPS (inflation-linked)", 10.0), ("LQD", "US IG corporates", 10.0),
             ("HYG", "US high yield", 5.0), ("EMB", "EM sovereigns (USD)", 10.0),
             ("BNDX", "Global ex-US aggregate (hedged)", 10.0)]

# Commodity futures by group (energy, metals, agriculture).
COMMODITIES = {
    "Energy": [("Brent", "BZ=F", "$/bbl"), ("WTI", "CL=F", "$/bbl"), ("Natural gas (Henry Hub)", "NG=F", "$/MMBtu"),
               ("Natural gas (TTF)", "TTF=F", "€/MWh"), ("Heating oil", "HO=F", "$/gal"), ("Gasoline RBOB", "RB=F", "$/gal")],
    "Precious metals": [("Gold", "GC=F", "$/oz"), ("Silver", "SI=F", "$/oz"), ("Platinum", "PL=F", "$/oz"),
                        ("Palladium", "PA=F", "$/oz")],
    "Industrial metals": [("Copper", "HG=F", "$/lb"), ("Aluminium", "ALI=F", "$/t")],
    "Agriculture": [("Wheat", "ZW=F", "¢/bu"), ("Corn", "ZC=F", "¢/bu"), ("Soybeans", "ZS=F", "¢/bu"),
                    ("Coffee", "KC=F", "¢/lb"), ("Sugar", "SB=F", "¢/lb"), ("Cocoa", "CC=F", "$/t"),
                    ("Live cattle", "LE=F", "¢/lb")],
}
# Futures curves built from individual contracts (root ticker, exchange, number of months).
FUTURES_CURVES = {  # name: (root, Yahoo exchange suffix, contracts, first month offset, unit)
    "WTI crude": ("CL", "NYM", 24, 1, "$/bbl"),
    "Brent crude": ("BZ", "NYM", 24, 2, "$/bbl"),
    "Natural gas (Henry Hub)": ("NG", "NYM", 18, 1, "$/MMBtu"),
    "Gold": ("GC", "CMX", 12, 1, "$/oz"),
    "Copper": ("HG", "CMX", 12, 1, "$/lb"),
    "Corn": ("ZC", "CBT", 12, 1, "¢/bu"),
}

# Currency pairs on Yahoo, with their base and quote currency.
FX_PAIRS = {  # pair: (Yahoo ticker, base ccy, quote ccy)
    "EUR/USD": ("EURUSD=X", "EUR", "USD"), "GBP/USD": ("GBPUSD=X", "GBP", "USD"),
    "USD/JPY": ("USDJPY=X", "USD", "JPY"), "USD/CHF": ("USDCHF=X", "USD", "CHF"),
    "AUD/USD": ("AUDUSD=X", "AUD", "USD"), "USD/CAD": ("USDCAD=X", "USD", "CAD"),
    "NZD/USD": ("NZDUSD=X", "NZD", "USD"), "EUR/GBP": ("EURGBP=X", "EUR", "GBP"),
    "EUR/JPY": ("EURJPY=X", "EUR", "JPY"), "EUR/CHF": ("EURCHF=X", "EUR", "CHF"),
    "USD/CNH": ("USDCNH=X", "USD", "CNH"), "USD/MXN": ("USDMXN=X", "USD", "MXN"),
    "USD/BRL": ("USDBRL=X", "USD", "BRL"), "USD/ZAR": ("USDZAR=X", "USD", "ZAR"),
    "USD/TRY": ("USDTRY=X", "USD", "TRY"), "USD/INR": ("USDINR=X", "USD", "INR"),
}
# Currencies of the cross matrix, each as USD per unit: (Yahoo ticker, invert?)
# Currencies of the strength matrix: how to get each one against the dollar (None = USD itself).
MATRIX_CCY = {"USD": None, "EUR": ("EURUSD=X", False), "GBP": ("GBPUSD=X", False),
              "JPY": ("USDJPY=X", True), "CHF": ("USDCHF=X", True), "AUD": ("AUDUSD=X", False),
              "CAD": ("USDCAD=X", True), "CNH": ("USDCNH=X", True)}
# Short-term rate per currency: BIS policy-rate area code (daily) and a fallback level in %
# Country code of each currency's central bank in the BIS policy-rate data.
CCY_RATE = {"USD": "US", "EUR": "XM", "GBP": "GB", "JPY": "JP", "CHF": "CH", "CAD": "CA", "AUD": "AU",
            "NZD": "NZ", "CNH": "CN", "MXN": "MX", "BRL": "BR", "ZAR": "ZA", "TRY": "TR", "INR": "IN"}
# CurrencyShares ETFs whose options are used as FX volatility proxies.
FX_OPTION_PROXIES = {"EUR/USD": "FXE", "USD/JPY (via JPY/USD)": "FXY", "GBP/USD": "FXB", "AUD/USD": "FXA"}

# French display names (keys stay in English: they identify series in the code)
# French names of every label above (used when the page is in French).
FR_NAMES = {
    "Equities": "Actions", "Rates": "Taux", "Credit": "Crédit", "FX": "Change", "Commodities": "Matières premières",
    "Volatility": "Volatilité",
    "US 2Y": "US 2 ans", "US 10Y": "US 10 ans", "US 30Y": "US 30 ans",
    "Euro AAA 10Y (≈ Bund)": "Zone euro AAA 10 ans (≈ Bund)", "UK 10Y gilt (zero)": "Gilt 10 ans (zéro-coupon)",
    "US 10Y real (TIPS)": "US 10 ans réel (TIPS)", "US IG spread (OAS)": "Spread US IG (OAS)",
    "US HY spread (OAS)": "Spread US HY (OAS)", "Euro HY spread (OAS)": "Spread euro HY (OAS)",
    "Dollar index (DXY)": "Indice dollar (DXY)", "Natural gas TTF": "Gaz naturel TTF", "Gold": "Or",
    "Copper": "Cuivre", "Wheat": "Blé", "VVIX (vol of VIX)": "VVIX (vol du VIX)",
    "MOVE (UST vol)": "MOVE (vol des Treasuries)", "OVX (oil vol)": "OVX (vol du pétrole)",
    "GVZ (gold vol)": "GVZ (vol de l'or)",
    "United States": "États-Unis", "Asia & EM": "Asie & émergents",
    "Technology": "Technologie", "Communication": "Communication",
    "Consumer discretionary": "Consommation discrétionnaire", "Financials": "Finance", "Industrials": "Industrie",
    "Materials": "Matériaux", "Energy": "Énergie", "Health care": "Santé", "Consumer staples": "Consommation de base",
    "Utilities": "Services aux collectivités", "Real estate": "Immobilier",
    "Growth (Russell 1000 G)": "Croissance (Russell 1000 G)", "Value (Russell 1000 V)": "Value (Russell 1000 V)",
    "Quality": "Qualité", "Min volatility": "Volatilité minimale", "Small caps": "Petites capitalisations",
    "Equal weight S&P": "S&P 500 équipondéré",
    "Germany (Bund)": "Allemagne (Bund)", "Italy (BTP)": "Italie (BTP)", "Spain (Bonos)": "Espagne (Bonos)",
    "United Kingdom (Gilt)": "Royaume-Uni (Gilt)", "Japan (JGB)": "Japon (JGB)", "Switzerland": "Suisse",
    "US investment grade": "US investment grade", "Euro high yield": "Euro high yield",
    "EM corporates": "Entreprises émergentes", "CCC & lower": "CCC et moins",
    "US IG effective yield": "Rendement effectif US IG", "US HY effective yield": "Rendement effectif US HY",
    "LQD · US IG corporates": "LQD · entreprises US IG", "HYG · US high yield": "HYG · high yield US",
    "JNK · US high yield": "JNK · high yield US", "EMB · EM sovereign USD": "EMB · souverains émergents en USD",
    "IEAC · Euro IG corporates": "IEAC · entreprises euro IG", "IHYG · Euro high yield": "IHYG · high yield euro",
    "BKLN · US leveraged loans": "BKLN · prêts à effet de levier US",
    "US Treasuries 1-3Y": "Treasuries US 1-3 ans", "US Treasuries 3-7Y": "Treasuries US 3-7 ans",
    "US Treasuries 7-10Y": "Treasuries US 7-10 ans", "US Treasuries 20Y+": "Treasuries US 20 ans et plus",
    "US TIPS (inflation-linked)": "TIPS US (indexés sur l'inflation)", "US IG corporates": "Entreprises US IG",
    "US high yield": "High yield US", "EM sovereigns (USD)": "Souverains émergents (USD)",
    "Global ex-US aggregate (hedged)": "Agrégat mondial hors US (couvert)",
    "Precious metals": "Métaux précieux", "Industrial metals": "Métaux industriels",
    "Natural gas (Henry Hub)": "Gaz naturel (Henry Hub)", "Natural gas (TTF)": "Gaz naturel (TTF)",
    "Heating oil": "Fioul domestique", "Gasoline RBOB": "Essence RBOB", "Silver": "Argent",
    "Platinum": "Platine", "Corn": "Maïs", "Soybeans": "Soja", "Coffee": "Café", "Sugar": "Sucre", "Cocoa": "Cacao",
    "Live cattle": "Bovins vivants", "WTI crude": "Pétrole WTI", "Brent crude": "Pétrole Brent",
    "G10 vs USD": "G10 contre USD", "EUR crosses": "Croisés EUR", "Emerging markets": "Marchés émergents",
}


# Label in the current language (falls back to the English name).
def name(x: str) -> str:
    """Display name in the current language."""
    # Imported here, not at the top, to avoid a circular import with i18n.
    from cas.i18n import is_fr
    # French name if one exists and French is chosen, else the English label.
    return FR_NAMES.get(x, x) if is_fr() else x
