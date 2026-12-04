# Cross Asset Sales Dashboard: written report

Cyprien Ollive · live app: https://cross-asset-dasboard-co.streamlit.app ·
code: https://github.com/Cypr1en/cross-asset-sales

This report explains what the dashboard is for, how it is built, how each page computes its
numbers, and where free data stop.

---

## 1. Purpose

The dashboard answers the questions a cross-asset salesperson has to handle every morning: what
moved overnight, why, how one market's move travels to the others, and how to explain it to a
client. Every chart has a one-sentence reading under it; coloured boxes give "how to read it",
the "cross-asset link" and the "sales angle"; grey boxes state the limits of the data.

## 2. Architecture

| File | Role |
|---|---|
| `app.py` | Single entry point: navigation, language switch (French / English), layout switch (Classic / Terminal) |
| `cas/data.py` | Every data download, cached: Yahoo Finance, FRED, ECB, BIS, Bank of England, RSS feeds |
| `cas/analytics.py` | The maths: Black-Scholes and Greeks, implied volatility, bond maths, curve bootstrapping, covered interest parity, FOMC path from futures, Monte Carlo for structured products, credit-linked notes |
| `cas/reference.py` | Dated reference data: central banks, macro indicators and their reading, news keyword rules |
| `cas/universe.py` | Instrument lists (tickers, FRED series) |
| `cas/i18n.py` | French / English text and French number formatting |
| `cas/ui.py` | Design system: palettes, cards, tables, insight boxes, chart style |
| `cas/views/*.py` | One file per page, each with a `render()` function |

Every line of code (each function, each statement) carries a comment that says what it does and why.

A page never downloads data itself: it asks `cas/data.py`, so a source can be replaced in one
place. Every loader fails softly: a missing source shows "n/a" or a caveat box, never an error or
an invented number.

## 3. Pages and methods

| Page | Question | Method and data |
|---|---|---|
| Overview | What moved, and is it unusual? | Moves from 1D to 1Y; heatmap coloured in *typical moves* (change ÷ (std of daily moves over 1 year × √days)); automatic morning read (risk tone, curve regime, dollar, biggest move vs its own volatility); regression-based sensitivities ("US 10Y +25 bp → S&P, USD, gold, oil"); 3-month correlation matrix. Yahoo, FRED, ECB, BoE. |
| News | What is the market talking about? | Headlines from central-bank and market RSS feeds, classified by transparent keyword rules into themes, each with the asset classes affected, why it matters and the usual market reactions. |
| Macro & central banks | Where are rates going? | Fed, ECB, BoE, BoJ, SNB policy rates (BIS); FOMC path implied by 30-day fed funds futures (CME FedWatch method); US and euro-area indicators with a plain-language reading. |
| Equity | Which markets, sectors and styles lead? | Global indices, sectors and styles; S&P 500 biggest movers; valuations; VIX term structure and implied vs realised volatility. |
| Rates | What is the curve doing? | US Treasury, euro AAA (ECB) and gilt (BoE) curves; bull / bear steepener and flattener quadrant; 2s10s, 3m10y, 5s30s; bootstrapped zero curve and forwards (1y1y … 10y10y); sovereign spreads vs the Bund; overnight rates (SOFR, €STR, SONIA). |
| Credit | Is credit pricing more risk? | ICE BofA investment-grade and high-yield spreads with percentiles; rating ladder; implied default intensity from the credit triangle, λ ≈ spread ÷ (1 − recovery); credit ETFs. |
| Fixed income | How does a bond react to rates? | Price ⇄ yield, Macaulay and modified duration, convexity, DV01; parallel and twist shocks; bond ETFs with measured duration. |
| Commodities | Contango or backwardation? | Energy, metals, agriculture; futures curves from individual contracts, calendar spreads and roll yield; drivers table. |
| FX | Forwards, carry and option skew | Spot and currency strength matrix; outright forwards and points by covered interest parity, F = S × (1 + r_quote·t) ÷ (1 + r_base·t), ACT/360; carry-to-risk = rate differential ÷ 1-month realised vol; EUR/USD vs the US–euro 2Y spread; implied-vol smile, 25Δ risk reversal and butterfly from CurrencyShares ETF options (shown only during US trading hours, when live quotes exist). |
| Structured products | What coupon can a note pay today? | Autocall, Phoenix, Athena, worst-of: Monte Carlo with 20,000 antithetic lognormal paths, correlated for the worst-of; the fair coupon solves value = issue price − fees (the value is linear in the coupon). Reverse convertible, digital and capital-protected notes by Black-Scholes; credit-linked note with a flat hazard rate. Coupon sensitivity to vol, rates and correlation. |
| Greeks & options | How does an option position react? | Black-Scholes price and Greeks in $ per $1m; profiles against spot and time; scenario P&L explained Greek by Greek (Taylor) vs exact repricing; the real SPY smile, skew and term structure. |

**Conventions.** Prices in % change; yields and spreads in basis points; volatility indices in
points. 1W / 1M / 3M / 1Y = versus the last value on or before the same calendar date; YTD =
versus the last value of the previous year. Every figure shows its own date.

## 4. Data and limits

All data are free and public. Limits are stated on the pages:

- **Delays**: Yahoo Finance prices are delayed by about 15 minutes.
- **Revised macro data**: indicator histories (FRED, ECB) are the latest revised values, not the
  first prints seen on release day; they must not be used to test what investors knew at the time.
- **Missing markets**: no free consensus forecasts, swap / OIS curves, CDS indices or interbank FX
  volatility surfaces. Proxies are labelled: ECB AAA curve ≈ Bund, CurrencyShares ETF options for
  FX smiles, measured ETF durations.
- **Teaching pricers**: flat volatility (no skew), constant dividends, European barriers, no quanto
  adjustment, flat hazard rate. Real desk prices differ, mainly through the volatility skew.
- **Data checks made before publication**: the Cboe EVZ index was discontinued in January 2025 and
  is no longer used; the euro-area series moved to their current codes; stale VSTOXX values are
  ignored.

## 5. Testing

- Every page was run with simulated data in French and English, in both layouts, and with Yahoo
  unavailable, the network down and no FRED key: each case shows a message or "n/a", never a
  Python error.
- Static checks (pyflakes, ruff) report no errors; dead code was removed before publication.
- After the comments were added, the Python syntax tree of every file was compared with the
  previous version (identical: comments only) and every page was run again.
- The public repository was scanned for keys and private data; the FRED key lives only in the
  Streamlit Cloud secrets.

## 6. Deployment

Code on GitHub, app on Streamlit Community Cloud (free). Each `git push` redeploys the app. The
FRED key is stored in the platform's secrets, never in the code.

## 7. Use of AI

Built with an AI coding agent (Claude Code). Each change was requested one at a time, reviewed,
and checked on screen; the prompts and the decisions accepted or rejected are logged in
`PROMPTS.md` (local project copy).
