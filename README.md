# Cross Asset Sales Dashboard

A Streamlit dashboard that follows markets the way a cross-asset sales desk does. It covers equities, rates, credit, FX, commodities, structured products and options, and every figure comes with one sentence that explains it. The interface is in French or English, with two layouts: **Classic** (light) and **Terminal** (dark, monospace).

Built by **Cyprien Ollive**, MSc Financial Markets & Investments student at SKEMA Business School ([LinkedIn](https://www.linkedin.com/in/cyprien-ollive)).

## Pages

| Page | What it shows |
|---|---|
| Introduction | Who built it, how it works, a map of the pages |
| Overview | Cross-asset moves, heatmap, market regime, talking points |
| News | Headlines from official and market RSS feeds, sorted by theme, with their market impact |
| Macro & central banks | Policy rates, inflation, growth and jobs in the US and the euro area; Fed path priced by fed funds futures |
| Equity | Indices, sectors, styles, valuations, biggest S&P 500 movers |
| Rates | US, euro AAA and UK curves, slopes, forwards, real rates |
| Credit | Investment-grade and high-yield spreads, history, credit ETFs |
| Fixed income | Bond calculator: price, yield, duration, convexity, scenario P&L |
| Commodities | Energy, metals, agriculture, futures curves (contango, backwardation) |
| FX | Spot, currency strength matrix, forwards and FX swaps (covered interest parity), carry, implied volatility |
| Structured products | Autocall, Phoenix, Athena, reverse convertible, worst-of, digital, capital protected, CLN, priced live (Monte Carlo and Black-Scholes) |
| Greeks & options | Black-Scholes Greeks, scenario P&L, S&P 500 volatility surface |

## Run it locally

With [uv](https://docs.astral.sh/uv/) (Python 3.12):

```bash
uv run streamlit run app.py
```

The app opens on http://localhost:8501. With pip instead: `pip install -r requirements.txt` then `streamlit run app.py`.

Launch the app from this folder so Streamlit reads `.streamlit/config.toml`.

### FRED key

The rates, credit and macro pages need a free FRED API key ([get one here](https://fred.stlouisfed.org/docs/api/api_key.html)). Either:

- copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and paste the key, or
- set the `FRED_API_KEY` environment variable.

`.streamlit/secrets.toml` is in `.gitignore`: never commit the key.

## Deploy on Streamlit Community Cloud

1. Push this folder to a public GitHub repository, with `app.py` at the root.
2. On [share.streamlit.io](https://share.streamlit.io), create an app from the repository with main file `app.py` and, under *Advanced settings*, Python 3.12.
3. In *Advanced settings → Secrets*, paste `FRED_API_KEY = "…"`.

## Data sources and limits

All data are free and public:

- **Yahoo Finance** (via yfinance): prices, futures, ETF and index options. Delayed by about 15 minutes.
- **FRED** (St. Louis Fed): US Treasury yields, fed funds, SOFR, €STR, SONIA, ICE BofA credit spreads, US and euro-area macro series.
- **ECB Data Portal**: euro AAA government yield curve, euro-area unemployment.
- **BIS**: central bank policy rates.
- **Bank of England**: gilt zero-coupon curve.
- **RSS feeds** from central banks and news outlets.

Where free data stop, the app says so on the page. Examples: dealer FX volatility surfaces are replaced by CurrencyShares ETF options, and swap and CDS prices are not available. The pricing models are teaching models (flat volatility, flat hazard rate). Nothing here is investment advice.

Prices are cached for 15 minutes and macro series for a few hours. The *Refresh market data* button in the sidebar clears the cache.

## Documentation

- [REPORT.md](REPORT.md): purpose, architecture, the method behind each page, data limits, testing.
- Code comments: every line of code (each function, each statement) carries a comment that says what it does and why.
- `screenshots/`: screenshots of the live app (real data):

| File | Page |
|---|---|
| `1_introduction.png` | Introduction |
| `2_overview.png` | Overview: KPI tiles, morning read and heatmap |
| `3_rates.png` | Rates: yield curves and the bull / bear quadrant |
| `4_fx.png` | FX: forwards by covered interest parity and carry |
| `5_structured.png` | Structured products: autocall pricer with its fair coupon and payoff |
| `6_greeks.png` | Greeks & options: Greek profiles and scenario P&L |

The local project copy also holds `PROMPTS.md` (log of the prompts given to the AI coding agent), `HELP_LOG.md` and `UNDERSTANDING.md` (what I understand / what remains unclear).

## Structure

```
app.py            navigation, language and layout switches
cas/i18n.py       French/English text, French number formatting
cas/ui.py         design system: palettes (Classic, Terminal), cards, tables, chart style
cas/data.py       data loaders (Yahoo Finance, FRED, ECB, BIS, Bank of England, RSS) with caching
cas/analytics.py  pricing and risk: Black-Scholes, bonds, curves, Monte Carlo, implied vol
cas/reference.py  central banks, macro indicators, news themes (static, dated)
cas/universe.py   instrument lists
cas/views/        one module per page
```

## En français

Tableau de bord Streamlit qui suit les marchés comme un desk de vente cross-asset : actions, taux, crédit, change, matières premières, produits structurés et options. Chaque chiffre est expliqué en une phrase. L'interface existe en français et en anglais, avec deux mises en page, **Classique** (claire) et **Terminal** (sombre). Pour le lancer : `uv run streamlit run app.py`, avec une clé FRED gratuite dans `.streamlit/secrets.toml`. Les données sont gratuites et parfois différées ; rien ici ne constitue un conseil en investissement.
