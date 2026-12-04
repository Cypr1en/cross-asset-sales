"""Market data for the dashboard (all free sources; every loader fails softly).

  Yahoo Finance    indices, ETFs, FX, futures (front month and individual contracts),
                   volatility indices, option chains, company data, headlines
  FRED             US Treasury curve, real yields, breakevens, policy and overnight rates,
                   ICE BofA credit spreads, OECD 10Y sovereign yields, US and euro area macro
  BIS              daily central bank policy rates
  ECB              euro area AAA government curve (≈ Bund curve), euro area unemployment
  Bank of England  gilt zero-coupon yields, Bank Rate
  RSS              Fed, ECB and BoE press releases, MarketWatch, CNBC headlines
"""

# Standard library: text buffers, environment, regex, threads, timing, TOML, XML (RSS), dates, paths.
import io  # read the text of a web answer as a file (CSV, HTML)
import os  # environment variables (FRED_API_KEY)
import re  # regular expressions (clean headlines)
import threading  # lock for the FRED cache shared between threads
import time  # time stamps of the FRED cache
import tomllib  # read .streamlit/secrets.toml
import xml.etree.ElementTree as ET  # parse RSS feeds (XML)
from concurrent.futures import ThreadPoolExecutor  # download several series at the same time
from datetime import UTC, date, datetime  # UTC time zone, today's date, timestamps
from email.utils import parsedate_to_datetime  # date format of RSS feeds
from pathlib import Path  # file paths

# NumPy / pandas for the data; requests for web APIs; Streamlit for caching; yfinance for Yahoo.
import numpy as np  # arrays and NaN
import pandas as pd  # tables indexed by date
import requests  # calls to the FRED, ECB, BIS, BoE and Wikipedia web APIs
import streamlit as st  # st.cache_data keeps downloads in memory
import yfinance as yf  # Yahoo Finance prices, options, news


# Folder of app.py (where the local .streamlit/secrets.toml lives).
APP_DIR = Path(__file__).resolve().parent.parent
# Web addresses of the official data APIs (FRED, BIS, ECB) and of the S&P 500 member list.
FRED_URL = "https://api.stlouisfed.org/fred/series/observations"
BIS_URL = "https://stats.bis.org/api/v1/data/WS_CBPOL/D.{areas}/all"  # BIS policy rates, daily
ECB_URL = "https://data-api.ecb.europa.eu/service/data/{flow}/{key}"  # ECB Data Portal (flow and series key)
SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"  # Wikipedia list of S&P 500 members
# Browser-like header: some sites refuse requests without one.
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"}


# --- FRED key ------------------------------------------------------------------------------
def load_fred_key() -> None:
    """Put the FRED key in the environment, from (in order): the environment itself,
    .streamlit/secrets.toml next to app.py, or Streamlit secrets (Streamlit Community Cloud)."""
    # Already in the environment (e.g. set in the terminal): nothing to do.
    if os.environ.get("FRED_API_KEY"):
        return
    # Local secrets file next to app.py.
    try:
        key = tomllib.loads((APP_DIR / ".streamlit" / "secrets.toml").read_text()).get("FRED_API_KEY", "")
    except Exception:
        key = ""  # no file or unreadable file: no key yet
    # Streamlit Cloud: the key typed in the app's Secrets settings.
    if not key:
        try:  # top level, any letter case, or inside a [section]
            for k, v in st.secrets.items():
                if k.upper() == "FRED_API_KEY" and isinstance(v, str):
                    key = v
                elif hasattr(v, "items"):  # a [section] of keys
                    key = next((str(x) for kk, x in v.items() if kk.upper() == "FRED_API_KEY"), key)  # key inside a [section] of the Secrets
                if key:  # stop at the first key found
                    break  # found: stop looking
        except Exception:
            key = ""  # no Streamlit secrets at all
    # Store it in the environment so every page reads it the same way.
    if key:
        os.environ["FRED_API_KEY"] = key


# The key, or an empty string (pages then show 'n/a' for FRED data).
def fred_key() -> str:
    return os.environ.get("FRED_API_KEY", "")


# FRED cache settings: one entry per series, kept 3 hours (a failed series is retried after 10 minutes).
FRED_START = "2015-01-01"
FRED_TTL, FRED_RETRY = 3 * 3600, 600  # seconds: keep a series 3 h, retry a failed one after 10 min
_FRED_CACHE: dict[str, tuple[float, pd.Series]] = {}  # series id → (download time, series)
_FRED_LOCK = threading.Lock()  # only one thread at a time reads or writes the cache


# Download one FRED series, or return it from the cache.
def _fred_one(series_id: str, key: str) -> pd.Series:
    """One FRED series since 2015, cached per series (pages share it; FRED allows ~120 calls/min)."""
    now = time.time()  # time of this request, for the cache
    # Look in the cache (the lock makes this safe when several downloads run in parallel).
    with _FRED_LOCK:
        hit = _FRED_CACHE.get(series_id)
    # Recent enough: reuse it.
    if hit and now - hit[0] < (FRED_TTL if len(hit[1]) else FRED_RETRY):
        return hit[1]
    try:
        # Ask FRED for the whole series as JSON.
        resp = requests.get(FRED_URL, params={"series_id": series_id, "api_key": key, "file_type": "json",
                                              "observation_start": FRED_START}, timeout=60)
        resp.raise_for_status()  # an HTTP error (bad key, server down) goes to except
        # Turn the observations into a date-indexed series ('.' = missing → NaN).
        obs = pd.DataFrame(resp.json()["observations"])
        s = pd.Series(pd.to_numeric(obs["value"], errors="coerce").to_numpy(),  # values as numbers, dates as index
                      index=pd.to_datetime(obs["date"]), name=series_id).dropna()
    except Exception:
        # Any error: empty series, so the page shows 'n/a' instead of crashing.
        s = pd.Series(dtype=float, name=series_id)
    # Remember the result (even an empty one) with its time.
    with _FRED_LOCK:
        _FRED_CACHE[series_id] = (now, s)
    return s  # the series, or an empty one on error


# Several FRED series at once, downloaded in parallel, cut from `start`.
def fred(ids, start: str = "2018-01-01") -> dict[str, pd.Series]:
    """{FRED id: Series from `start`}; empty Series for anything unavailable (or no key)."""
    # Remove duplicate ids, keep the order.
    ids = tuple(dict.fromkeys(ids))
    key = fred_key()  # empty string when no key was found
    # No key: empty series for every id.
    if not key:
        return {i: pd.Series(dtype=float, name=i) for i in ids}
    # Eight downloads at a time.
    with ThreadPoolExecutor(max_workers=8) as pool:
        got = dict(zip(ids, pool.map(lambda i: _fred_one(i, key), ids)))
    # Keep only the dates from `start`.
    return {i: (s.loc[s.index >= pd.Timestamp(start)] if len(s) else s) for i, s in got.items()}


# Used by the 'Refresh market data' button: empty every cache.
def clear_caches() -> None:
    """'Refresh market data' button: forget every downloaded series."""
    st.cache_data.clear()  # every @st.cache_data function
    with _FRED_LOCK:  # lock while the FRED cache is emptied
        _FRED_CACHE.clear()  # the FRED series cache


# --- Yahoo -----------------------------------------------------------------------------------
# Daily closes from Yahoo for several tickers (cached 15 minutes).
@st.cache_data(ttl=900, show_spinner=False)
def prices(tickers: tuple[str, ...], period: str = "2y") -> pd.DataFrame:
    """Daily closes, one column per ticker (missing tickers are simply absent)."""
    try:
        # One Yahoo download; any error gives an empty table.
        data = yf.download(list(tickers), period=period, interval="1d", auto_adjust=False,
                           progress=False, threads=True)
    except Exception:
        return pd.DataFrame()  # download error: empty table
    if data is None or data.empty:  # empty answer
        return pd.DataFrame()  # nothing returned: empty table
    # Keep the Close prices; a single ticker comes back as a Series, made a one-column table.
    closes = data["Close"] if "Close" in data else data
    if isinstance(closes, pd.Series):  # one ticker only
        closes = closes.to_frame(tickers[0])
    # A price at or below zero is an error: treat it as missing; drop tickers with no data.
    closes = closes.where(closes > 0).dropna(how="all", axis=1)
    # Remove time zones so every source shares the same date index.
    closes.index = pd.to_datetime(closes.index).tz_localize(None)
    return closes.sort_index()  # oldest first


# One column of a price table without its missing values (empty if the ticker is absent).
def col(df: pd.DataFrame, ticker: str) -> pd.Series:
    return df[ticker].dropna() if ticker in df else pd.Series(dtype=float)


# Company data for the valuation table (name, sector, P/E, P/B, earnings date...), cached.
@st.cache_data(ttl=12 * 3600, show_spinner=False)
def company_info(tickers: tuple[str, ...]) -> pd.DataFrame:
    """Valuation fields and next earnings date from Yahoo (one request per company)."""
    # Fields read from Yahoo for each company.
    fields = ["shortName", "sector", "marketCap", "trailingPE", "forwardPE", "priceToBook",
              "dividendYield", "beta", "earningsTimestamp", "earningsTimestampStart"]

    # One company; a failure returns just the ticker (its fields stay empty).
    def one(t):
        try:
            info = yf.Ticker(t).get_info()
            return {"ticker": t, **{f: info.get(f) for f in fields}}  # ticker plus the requested fields
        except Exception:
            return {"ticker": t}  # failure: ticker only

    # Eight companies in parallel.
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(one, tickers))
    df = pd.DataFrame(rows).set_index("ticker")  # one row per company
    # Make sure every column exists even if Yahoo did not return it.
    for f in fields:
        if f not in df:
            df[f] = np.nan
    # Next earnings date: Yahoo gives a Unix timestamp, converted to a date.
    ts = df["earningsTimestampStart"].fillna(df["earningsTimestamp"])
    df["earnings"] = pd.to_datetime(pd.to_numeric(ts, errors="coerce"), unit="s", errors="coerce")  # Unix seconds → date
    return df  # one row per company


# Option chain for a few expiries close to 1W, 1M, 2M, 3M, 6M, 9M and 1Y (cached).
@st.cache_data(ttl=1800, show_spinner=False)
def option_chain(ticker: str, targets_days: tuple[int, ...] = (7, 30, 60, 91, 182, 273, 365)) -> pd.DataFrame:
    """Calls and puts for the expiries closest to the target maturities (mid price when bid/ask
    exist, else last). Columns: expiry, days, type, strike, mid, oi, volume, yahoo_iv."""
    # List the available expiries; none or an error: empty table.
    try:
        tk = yf.Ticker(ticker)
        expiries = list(tk.options)  # listed expiry dates
    except Exception:
        return pd.DataFrame()  # Yahoo error: empty table
    if not expiries:  # no listed options
        return pd.DataFrame()  # no listed options: empty table
    # Days to each expiry.
    today = pd.Timestamp(date.today())
    exp_days = {e: (pd.Timestamp(e) - today).days for e in expiries}  # expiry → days from today
    # For each target, the closest expiry (each expiry once, only future ones).
    chosen = []
    for target in targets_days:
        e = min(expiries, key=lambda x: abs(exp_days[x] - target))
        if e not in chosen and exp_days[e] > 0:
            chosen.append(e)  # keep this expiry
    # Download the calls and puts of each chosen expiry.
    frames = []
    for e in chosen:
        try:
            ch = tk.option_chain(e)  # calls and puts of this expiry
        except Exception:
            continue  # this expiry failed: try the next one
        # One table per side (call / put).
        for kind, df in (("call", ch.calls), ("put", ch.puts)):
            if df is None or df.empty:
                continue
            # Strike, bid, ask and last price.
            d = pd.DataFrame({"strike": df["strike"].astype(float)})
            bid, ask, last = (df.get(c, pd.Series(np.nan, index=df.index)).astype(float)  # missing columns become NaN
                              for c in ("bid", "ask", "lastPrice"))
            # Mid price when there is a two-way quote, else the last trade.
            d["mid"] = np.where((bid > 0) & (ask > 0), (bid + ask) / 2, last)
            # Quality flags used to filter the smile: live quote, relative bid/ask spread, age of the last trade.
            d["quoted"] = (bid > 0) & (ask > 0)  # live two-way quote (last trade may be stale)
            d["spread"] = np.where(d["quoted"], (ask - bid) / ((ask + bid) / 2), np.nan)  # relative bid/ask spread
            lt = pd.to_datetime(df.get("lastTradeDate", pd.Series(pd.NaT, index=df.index)), errors="coerce", utc=True)  # time of the last trade
            d["trade_age"] = (pd.Timestamp.now(tz="UTC") - lt).dt.days.astype(float)  # age of the last trade in days
            # Open interest, volume and Yahoo's own implied vol (kept for reference).
            d["oi"] = df.get("openInterest", pd.Series(np.nan, index=df.index)).astype(float)
            d["volume"] = df.get("volume", pd.Series(np.nan, index=df.index)).astype(float)  # contracts traded today
            d["yahoo_iv"] = df.get("impliedVolatility", pd.Series(np.nan, index=df.index)).astype(float)  # Yahoo's implied vol (not used for the smile)
            # Option type, expiry and days to expiry.
            d["type"], d["expiry"], d["days"] = kind, pd.Timestamp(e), exp_days[e]
            frames.append(d)  # add this side of this expiry
    # All sides and expiries in one table.
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


# Futures month codes: F = January ... Z = December.
MONTH_CODES = "FGHJKMNQUVXZ"


# Yahoo tickers of n consecutive monthly contracts, e.g. CLZ26.NYM, CLF27.NYM...
def contract_tickers(root: str, exchange: str, first: date, n: int) -> list[tuple[str, pd.Timestamp]]:
    """Yahoo tickers of n consecutive monthly futures contracts, e.g. CLF27.NYM (Jan 2027)."""
    out, y, m = [], first.year, first.month  # start from the first month
    # Ticker and delivery month of each contract, moving one month at a time.
    for _ in range(n):
        out.append((f"{root}{MONTH_CODES[m - 1]}{y % 100:02d}.{exchange}", pd.Timestamp(y, m, 1)))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)  # next month (December → January of next year)
    return out  # [(ticker, delivery month), ...]


# Futures curve: last price of each upcoming contract (cached).
@st.cache_data(ttl=3600, show_spinner=False)
def futures_curve(root: str, exchange: str, n: int = 18, months_ahead: int = 1) -> pd.DataFrame:
    """Last price of each listed monthly contract (contract month, ticker, price)."""
    # First contract month = this month + months_ahead.
    today = date.today()
    y, m = today.year, today.month + months_ahead  # year and month of the first contract
    while m > 12:  # roll over into the next year
        y, m = y + 1, m - 12  # one year later
    # Tickers of the next n contracts, then their prices over the last month.
    contracts = contract_tickers(root, exchange, date(y, m, 1), n)
    closes = prices(tuple(t for t, _ in contracts), period="1mo")  # one Yahoo download for all contracts
    rows = []  # one row per contract with a price
    # Keep the contracts that have a price.
    for t, month in contracts:
        s = col(closes, t)
        if len(s):  # contract has traded
            rows.append({"ticker": t, "month": month, "price": float(s.iloc[-1]), "date": s.index[-1]})  # ticker, delivery month, last price and its date
    df = pd.DataFrame(rows)  # curve table
    if df.empty:
        return df  # no contract found
    # an expired contract keeps its last (stale) price on Yahoo: keep only contracts still trading
    # Drop contracts whose last price is more than 5 days older than the newest (expired or not traded).
    return df[df["date"] >= df["date"].max() - pd.Timedelta(days=5)].reset_index(drop=True)


# --- Other official sources -----------------------------------------------------------------
# Bank of England statistical database (CSV export).
BOE_URL = "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp"


# BoE series (gilt curve) as a date-indexed table; empty on any error.
@st.cache_data(ttl=6 * 3600, show_spinner=False)
def boe_series(codes: tuple[str, ...], start: str = "01/Jan/2024") -> pd.DataFrame:
    """Bank of England IADB series (daily), one column per series code."""
    try:
        # Ask the BoE database for a CSV of the series codes.
        resp = requests.get(BOE_URL, params={"csv.x": "yes", "Datefrom": start, "Dateto": "now",
                                             "SeriesCodes": ",".join(codes), "CSVF": "TN",
                                             "UsingCodes": "Y"}, headers=BROWSER, timeout=45)
        resp.raise_for_status()  # HTTP error → except
        # Read the CSV, parse its dates, sort, convert values to numbers.
        df = pd.read_csv(io.StringIO(resp.text))
        df["DATE"] = pd.to_datetime(df["DATE"], format="%d %b %Y", errors="coerce")  # dates like '03 Dec 2026'
        df = df.dropna(subset=["DATE"]).set_index("DATE").sort_index()  # date index, oldest first
        return df.apply(pd.to_numeric, errors="coerce")  # values as numbers
    except Exception:
        return pd.DataFrame()  # any error: empty table


# One ECB Data Portal series as a date-indexed series; empty on any error.
@st.cache_data(ttl=6 * 3600, show_spinner=False)
def ecb_series(flow: str, key: str, start: str) -> pd.Series:
    """One ECB Data Portal series (empty on any error)."""
    try:
        # Ask the ECB API for a CSV from `start`.
        resp = requests.get(ECB_URL.format(flow=flow, key=key), params={"startPeriod": start, "format": "csvdata"},
                            headers=BROWSER, timeout=60)
        resp.raise_for_status()  # HTTP error → except
        # Date column → index, value column → numbers.
        raw = pd.read_csv(io.StringIO(resp.text))
        out = raw.set_index(pd.to_datetime(raw["TIME_PERIOD"]))["OBS_VALUE"]  # dates as index, observed values as data
        return pd.to_numeric(out, errors="coerce").dropna().sort_index()  # numbers, oldest first
    except Exception:
        return pd.Series(dtype=float)  # any error: empty series


# Central-bank policy rates from the BIS, one column per country; empty on any error.
@st.cache_data(ttl=6 * 3600, show_spinner=False)
def bis_policy_rates(areas: tuple[str, ...]) -> pd.DataFrame:
    """Central bank policy rates (BIS WS_CBPOL, daily since 2023): one column per area code."""
    try:
        # Ask the BIS API for the daily policy rates of the given countries.
        resp = requests.get(BIS_URL.format(areas="+".join(areas)),
                            params={"startPeriod": "2023-01-01", "format": "csv"}, headers=BROWSER, timeout=60)
        resp.raise_for_status()  # HTTP error → except
        # Long table → one column per country.
        raw = pd.read_csv(io.StringIO(resp.text))
        raw["TIME_PERIOD"] = pd.to_datetime(raw["TIME_PERIOD"])  # dates
        return raw.pivot_table(index="TIME_PERIOD", columns="REF_AREA", values="OBS_VALUE")  # dates × countries
    except Exception:
        return pd.DataFrame()  # any error: empty table


# S&P 500 members from Wikipedia (symbol, name, sector), cached one day.
@st.cache_data(ttl=24 * 3600, show_spinner=False)
def sp500_constituents() -> pd.DataFrame:
    """S&P 500 members from Wikipedia: Yahoo ticker (BRK.B -> BRK-B), company name, GICS sector."""
    try:
        # Read the first table of the Wikipedia page.
        resp = requests.get(SP500_URL, headers=BROWSER, timeout=30)
        resp.raise_for_status()  # HTTP error → except
        table = pd.read_html(io.StringIO(resp.text))[0]  # first table of the page
        # Keep and rename the useful columns.
        out = table[["Symbol", "Security", "GICS Sector"]].copy()
        out.columns = ["symbol", "name", "sector"]  # short column names
        # Yahoo writes BRK.B as BRK-B.
        out["ticker"] = out["symbol"].str.replace(".", "-", regex=False)
        return out  # one row per member
    except Exception:
        return pd.DataFrame(columns=["symbol", "name", "sector", "ticker"])


# Market cap of one company (NaN on error).
def _market_cap(ticker: str) -> float:
    try:
        return float(yf.Ticker(ticker).fast_info["marketCap"])
    except Exception:
        return np.nan  # unknown cap: the tile gets the median size later


# Market caps of many companies, 16 in parallel (cached one day).
@st.cache_data(ttl=24 * 3600, show_spinner=False)
def market_caps(tickers: tuple[str, ...]) -> pd.Series:
    """Market caps (Yahoo), in parallel; cached one day (they only size the heatmap tiles)."""
    with ThreadPoolExecutor(max_workers=16) as pool:  # 16 requests at a time
        caps = list(pool.map(_market_cap, tickers))  # one market cap per ticker, same order
    return pd.Series(caps, index=list(tickers))  # ticker → market cap


# Last price and 1-day change of many stocks (cached 15 minutes).
@st.cache_data(ttl=900, show_spinner=False)
def constituent_moves(tickers: tuple[str, ...]) -> pd.DataFrame:
    """Last price and % change vs the previous close for many stocks (5 days of data)."""
    try:
        # Five days of closes for every ticker; any error gives an empty table.
        data = yf.download(list(tickers), period="5d", interval="1d", auto_adjust=False, progress=False,
                           threads=True)
    except Exception:
        return pd.DataFrame(columns=["last", "chg", "date"])  # download error: empty table
    if data is None or data.empty:  # empty answer
        return pd.DataFrame(columns=["last", "chg", "date"])  # nothing returned: empty table
    # Fill gaps with the previous close; need two days to compute a change.
    closes = data["Close"].dropna(how="all").ffill()
    if len(closes) < 2:  # not enough history
        return pd.DataFrame(columns=["last", "chg", "date"])
    # Last close, change vs the previous close, and the date.
    out = pd.DataFrame({"last": closes.iloc[-1], "chg": closes.iloc[-1] / closes.iloc[-2] - 1})
    out["date"] = closes.index[-1]  # date of the last close
    return out  # one row per ticker


# Euro AAA government yield curve from the ECB, one column per tenor.
def ecb_curve(tenors: tuple[str, ...] = ("3M", "1Y", "2Y", "5Y", "7Y", "10Y", "20Y", "30Y"),
              start: str = "2024-01-01") -> pd.DataFrame:
    """Euro area AAA government spot curve (Svensson fit, ECB): a close proxy for the Bund curve."""
    # One ECB series per tenor; tenors that failed are dropped.
    cols = {t: ecb_series("YC", f"B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{t}", start) for t in tenors}
    cols = {t: s for t, s in cols.items() if not s.empty}  # keep the tenors that came back
    return pd.DataFrame(cols).sort_index() if cols else pd.DataFrame()  # dates × tenors


# Policy rates of the main central banks (BIS).
def policy_rates() -> pd.DataFrame:
    """Daily policy rates from the BIS, one column per area (US, XM = euro area, GB, JP...)."""
    # US, euro area, UK, Japan, Switzerland, Canada, Australia, NZ, China, Mexico, Brazil, South Africa, Turkey, India.
    return bis_policy_rates(("US", "XM", "GB", "JP", "CH", "CA", "AU", "NZ", "CN", "MX", "BR",
                                "ZA", "TR", "IN"))


# --- Headlines -----------------------------------------------------------------------------
# News feeds: central banks and market media (name, RSS address).
FEEDS = [
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("ECB", "https://www.ecb.europa.eu/rss/press.html"),
    ("Bank of England", "https://www.bankofengland.co.uk/rss/news"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse"),
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("CNBC", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
]
# ETFs whose Yahoo news are added to the RSS feeds.
NEWS_TICKERS = ("SPY", "QQQ", "TLT", "HYG", "GLD", "USO", "UUP", "FXE", "EWJ", "FXI")
# Pattern of an HTML tag, removed from headlines.
TAG = re.compile(r"<[^>]+>")


# Remove HTML tags and extra spaces from a text.
def _clean(text) -> str:
    return re.sub(r"\s+", " ", TAG.sub(" ", str(text or ""))).strip()


# Read a feed date in any of the usual formats, as a UTC timestamp (None if unreadable).
def _parse_date(text) -> pd.Timestamp | None:
    if not text:
        return None
    # RSS standard date format first...
    try:
        d = parsedate_to_datetime(str(text).replace(" Z", " +0000"))
    except Exception:
        # ...then any other format pandas understands.
        d = pd.to_datetime(text, errors="coerce", utc=True)
        if d is pd.NaT or d is None:  # unreadable date
            return None
    # Dates without a time zone are taken as UTC.
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return pd.Timestamp(d).tz_convert("UTC")  # same time zone for every source


# Headlines of one RSS feed; empty list on any error.
def _rss(source: str, url: str) -> list[dict]:
    try:
        resp = requests.get(url, headers=BROWSER, timeout=20)
        resp.raise_for_status()  # HTTP error → except
        root = ET.fromstring(resp.content)  # XML tree of the feed
    except Exception:
        return []  # unreachable or unreadable feed: no headlines
    out = []  # headlines of this feed
    # One dictionary per item: source, title, summary, link, date.
    for item in root.iter("item"):
        title = _clean(item.findtext("title"))
        if not title:  # no title
            continue  # skip items without a title
        out.append({"source": source, "title": title, "summary": _clean(item.findtext("description")),  # one headline
                    "link": (item.findtext("link") or "").strip(),
                    "published": _parse_date(item.findtext("pubDate"))})
    return out  # list of headline dictionaries


# Headlines from Yahoo's news for one ticker; empty list on any error.
def _yahoo_news(ticker: str) -> list[dict]:
    try:
        items = yf.Ticker(ticker).news or []
    except Exception:
        return []  # no news available
    out = []  # headlines for this ticker
    # Yahoo changes its format often: read each field from either the new or the old layout.
    for it in items:
        c = it.get("content", it)
        title = _clean(c.get("title"))  # headline text
        if not title:  # no title
            continue  # skip items without a title
        provider = c.get("provider") or {}  # news outlet
        link = ((c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url")  # article address (new or old layout)
                or c.get("link") or "")
        # Publication time, from a date string or a Unix timestamp.
        when = c.get("pubDate") or c.get("displayTime")
        if not when and c.get("providerPublishTime"):  # older layout: Unix timestamp
            when = datetime.fromtimestamp(c["providerPublishTime"], tz=UTC).isoformat()
        out.append({"source": provider.get("displayName") or c.get("publisher") or "Yahoo Finance",  # one headline
                    "title": title, "summary": _clean(c.get("summary") or c.get("description")),
                    "link": link, "published": _parse_date(when)})
    return out  # list of headline dictionaries


# All headlines: every feed and every Yahoo ticker, in parallel, cached.
@st.cache_data(ttl=900, show_spinner=False)
def headlines() -> pd.DataFrame:
    """All headlines from the RSS feeds and Yahoo Finance, newest first, de-duplicated."""
    jobs = [(_rss, s, u) for s, u in FEEDS] + [(_yahoo_news, t) for t in NEWS_TICKERS]  # one job per RSS feed and per Yahoo ticker
    with ThreadPoolExecutor(max_workers=10) as pool:  # 10 at a time
        results = list(pool.map(lambda j: j[0](*j[1:]), jobs))  # run each job: function(arguments)
    # One flat list of headlines.
    rows = [r for res in results for r in res]
    if not rows:  # no feed answered: empty table with the expected columns
        return pd.DataFrame(columns=["source", "title", "summary", "link", "published"])
    df = pd.DataFrame(rows)  # one row per headline
    # Remove duplicates (same title from several sources).
    df["key"] = df["title"].str.lower().str.replace(r"[^a-z0-9 ]", "", regex=True).str[:80]
    df = df.drop_duplicates("key").drop(columns="key")  # keep the first of each duplicate
    # Newest first.
    df["published"] = pd.to_datetime(df["published"], utc=True, errors="coerce")
    return df.sort_values("published", ascending=False, na_position="last").reset_index(drop=True)  # undated headlines last


# --- Small helpers -------------------------------------------------------------------------
# Last non-missing value of a series (NaN if none).
def last(s: pd.Series) -> float:
    s = s.dropna() if s is not None else pd.Series(dtype=float)
    return float(s.iloc[-1]) if len(s) else np.nan  # series assumed sorted by date


# Value of a series on or before a date (NaN if none).
def value_at(s: pd.Series, when: pd.Timestamp) -> float:
    past = s.dropna().loc[:when]
    return float(past.iloc[-1]) if len(past) else np.nan  # last value up to that date


# Year-on-year change in % (12 periods for monthly data).
def yoy(s: pd.Series, periods: int = 12) -> pd.Series:
    return (s / s.shift(periods) - 1) * 100


# Realised volatility: std of daily log returns over `window` days, annualised (×√252), in %.
def realised_vol(s: pd.Series, window: int = 21) -> pd.Series:
    return np.log(s / s.shift(1)).rolling(window).std() * np.sqrt(252) * 100


# Percentile of x in the series' history (share of values at or below x).
def percentile(s: pd.Series, x: float) -> float:
    s = s.dropna()
    return float((s <= x).mean() * 100) if len(s) and np.isfinite(x) else np.nan  # share of history at or below x, in %


# Horizons in trading days (YTD depends on the date).
HORIZONS = {"1D": 1, "1W": 5, "1M": 21, "3M": 63, "YTD": None, "1Y": 252}


# Daily moves in the unit of the series: % for prices, bp for rates, points otherwise.
def daily_moves(s: pd.Series, kind: str) -> pd.Series:
    """Daily move in desk units: % for prices, bp for rates, points for vol indices."""
    s = s.dropna()  # ignore missing days
    if kind == "price":  # prices: log return in %
        return np.log(s / s.shift(1)) * 100
    if kind == "rate":  # rates: change in bp
        return s.diff() * 100  # yields are in %, × 100 gives bp
    return s.diff()  # levels (VIX...): change in points


# Moves of a series over 1D to 1Y, and each move in 'typical moves' (z-scores).
def moves(s: pd.Series, kind: str) -> dict:
    """Last value and changes over 1D/1W/1M/3M/YTD/1Y, plus each change in 'typical moves'.

    Change: % for prices (simple return), bp for rates, points for vol indices.
    z = change / (daily std of the last year x sqrt(trading days in the window)), so a 10 bp
    move in Bunds and a 2 % move in oil can be compared on one scale.
    """
    s = s.dropna()  # ignore missing days
    if len(s) < 2:  # not enough data: no moves
        return {}
    # Last value and date, and the reference date of each horizon.
    last_v, d = float(s.iloc[-1]), s.index[-1]
    refs = {"1D": s.index[-2], "1W": d - pd.DateOffset(weeks=1), "1M": d - pd.DateOffset(months=1),  # 1D = previous observation; YTD = last value of the previous year
            "3M": d - pd.DateOffset(months=3), "YTD": pd.Timestamp(f"{d.year - 1}-12-31"),
            "1Y": d - pd.DateOffset(years=1)}
    # Typical size of a daily move: std of the last year of daily moves.
    sd = daily_moves(s, kind).iloc[-252:].std()
    out = {"last": last_v, "date": d}  # results start with the last value and its date
    # For each horizon...
    for h, when in refs.items():
        # ...the last value on or before the reference date (n/a if the history is too short)...
        past = s.loc[:when]
        if past.empty or (h != "1D" and past.index[-1] < s.index[0]):
            out[h], out["z" + h] = np.nan, np.nan
            continue  # next horizon
        ref = float(past.iloc[-1])  # reference value
        # ...the change in the right unit...
        if kind == "price":
            chg = (last_v / ref - 1) * 100 if ref else np.nan
        elif kind == "rate":
            chg = (last_v - ref) * 100  # rates: change in bp
        else:
            chg = last_v - ref  # levels: change in points
        # ...and the change divided by the typical move scaled to the horizon (√days).
        days = HORIZONS[h] or max(1, int((s.index > when).sum()))
        out[h] = chg  # move over this horizon
        out["z" + h] = chg / (sd * np.sqrt(days)) if sd and np.isfinite(sd) else np.nan  # same move in typical moves
    return out  # {last, date, 1D, z1D, ..., 1Y, z1Y}


# Format a move with its unit: +1.25%, +12 bp, +0.50.
def fmt_move(x: float, kind: str) -> str:
    if x is None or not np.isfinite(x):
        return "n/a"
    if kind == "price":  # price: % with two decimals
        return f"{x:+.2f}%"  # price: +1.25%
    if kind == "rate":  # rate: whole bp
        return f"{x:+.0f} bp"  # rate: +12 bp
    return f"{x:+.2f}"  # level: +0.50


# Load a list of instruments from several sources at once (y = Yahoo, f = FRED, e = ECB, b = BoE).
def load_catalog(entries: list[tuple], period: str = "2y") -> dict[str, pd.Series]:
    """Series for catalogue rows (label, source, id, ...) from Yahoo, FRED, ECB or BoE."""
    # Group the ids by source, then download each group once.
    ys = tuple(e[2] for e in entries if e[1] == "y")
    fs = tuple(e[2] for e in entries if e[1] == "f")  # FRED ids
    es = tuple(e[2] for e in entries if e[1] == "e")  # ECB tenors
    bs = tuple(e[2] for e in entries if e[1] == "b")  # Bank of England codes
    px = prices(ys, period) if ys else pd.DataFrame()  # one Yahoo download
    fr = fred(fs, start="2022-01-01") if fs else {}  # FRED since 2022
    ec = ecb_curve(es) if es else pd.DataFrame()  # ECB curve
    bo = boe_series(bs) if bs else pd.DataFrame()  # BoE series
    out = {}  # name → series
    # Return one series per instrument name.
    for e in entries:
        src, i = e[1], e[2]
        if src == "y":  # take the series from the right source
            out[e[0]] = col(px, i)  # Yahoo column
        elif src == "f":  # FRED
            out[e[0]] = fr.get(i, pd.Series(dtype=float))  # FRED series (empty if missing)
        elif src == "e":  # ECB
            out[e[0]] = col(ec, i)  # ECB tenor
        else:
            out[e[0]] = col(bo, i)  # BoE series
    return out  # one series per instrument name
