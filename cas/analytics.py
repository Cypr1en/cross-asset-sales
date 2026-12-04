"""Pricing and risk maths used by the dashboard (pure numpy: no market data here).

Conventions
  rates and vols are decimals inside the maths (0.04 = 4 %, 0.20 = 20 vol),
  prices are per 100 of notional unless stated, time is in years.
"""

# Standard library: calendar (days in a month), math, dates.
import calendar
# math: exp, log, sqrt on single numbers; date / timedelta for FOMC meeting dates.
import math
from datetime import date, timedelta  # meeting dates

# NumPy for vectorised maths, pandas for tables.
import numpy as np
# pandas: result tables.
import pandas as pd

# √2, used by the normal distribution formula.
SQRT2 = math.sqrt(2.0)


# --- Normal distribution ------------------------------------------------------------------
def norm_cdf(x):
    """Standard normal CDF (Abramowitz-Stegun 7.1.26 erf; error < 1.5e-7)."""
    # Standard normal cumulative distribution N(x), on whole arrays at once (no SciPy needed).
    x = np.asarray(x, dtype=float)
    # Work with |x| / √2, the argument of erf.
    z = np.abs(x) / SQRT2
    # Polynomial approximation of erf(z) (Abramowitz-Stegun 7.1.26), accurate to about 1e-7.
    t = 1.0 / (1.0 + 0.3275911 * z)
    poly = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429))))  # Horner form of the polynomial
    erf = 1.0 - poly * np.exp(-z * z)  # erf(|x|/√2)
    # N(x) = (1 + erf(x/√2)) / 2, with the sign handled for negative x.
    return 0.5 * (1.0 + np.sign(x) * erf)


def norm_pdf(x):
    # Standard normal density φ(x) = exp(−x²/2) / √(2π).
    x = np.asarray(x, dtype=float)
    # φ(x) on whole arrays.
    return np.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


# --- Black-Scholes (continuous dividend yield q) -------------------------------------------
def _d1d2(S, K, T, r, q, sigma):
    # Floor T and σ at tiny positive values so the formula never divides by zero.
    T = np.maximum(np.asarray(T, dtype=float), 1e-8)
    # Same floor for the volatility.
    sigma = np.maximum(np.asarray(sigma, dtype=float), 1e-8)
    # σ√T, then d1 = [ln(S/K) + (r − q + σ²/2)T] / σ√T and d2 = d1 − σ√T.
    vsqrt = sigma * np.sqrt(T)
    d1 = (np.log(np.asarray(S, dtype=float) / K) + (r - q + 0.5 * sigma ** 2) * T) / vsqrt  # d1
    return d1, d1 - vsqrt, T, sigma  # d1, d2 and the floored T and σ


def bs_price(S, K, T, r, q, sigma, kind="call"):
    # Black-Scholes price with continuous dividend yield q (rates and q as decimals, T in years).
    d1, d2, T, sigma = _d1d2(S, K, T, r, q, sigma)
    # Discount factors for the dividend yield and the rate.
    dfq, dfr = np.exp(-q * T), np.exp(-r * T)
    # Call = S e^(−qT) N(d1) − K e^(−rT) N(d2); put by put-call parity form.
    if kind == "call":
        return S * dfq * norm_cdf(d1) - K * dfr * norm_cdf(d2)
    # Put = K e^(−rT) N(−d2) − S e^(−qT) N(−d1).
    return K * dfr * norm_cdf(-d2) - S * dfq * norm_cdf(-d1)


def bs_greeks(S, K, T, r, q, sigma, kind="call") -> dict:
    """Price and Greeks in desk units: delta (per 1 of spot), gamma (per 1 of spot),
    vega per 1 vol point, theta per calendar day, rho per 1 % of rates."""
    # Same d1, d2 and discount factors as the price.
    d1, d2, T, sigma = _d1d2(S, K, T, r, q, sigma)
    # Discount factors and the normal density at d1, used by several Greeks.
    dfq, dfr = np.exp(-q * T), np.exp(-r * T)
    pdf = norm_pdf(d1)  # φ(d1)
    # Gamma (per 1 point of spot) and vega (per 1 vol point, hence /100).
    gamma = dfq * pdf / (S * sigma * np.sqrt(T))
    # Vega in price units per 1 vol point.
    vega = S * dfq * pdf * np.sqrt(T) / 100
    # Time-decay term shared by calls and puts.
    common = -S * dfq * pdf * sigma / (2 * np.sqrt(T))
    # Call: price, delta, theta (per year) and rho (per 1 % rate move).
    if kind == "call":
        price = S * dfq * norm_cdf(d1) - K * dfr * norm_cdf(d2)
        # Call delta, theta and rho.
        delta = dfq * norm_cdf(d1)
        theta = common - r * K * dfr * norm_cdf(d2) + q * S * dfq * norm_cdf(d1)  # call theta per year
        rho = K * T * dfr * norm_cdf(d2) / 100  # call rho per 1 % of rates
    else:
        # Put: the same Greeks with the put formulas.
        price = K * dfr * norm_cdf(-d2) - S * dfq * norm_cdf(-d1)
        # Put delta, theta and rho.
        delta = dfq * (norm_cdf(d1) - 1)
        theta = common + r * K * dfr * norm_cdf(-d2) - q * S * dfq * norm_cdf(-d1)  # put theta per year
        rho = -K * T * dfr * norm_cdf(-d2) / 100  # put rho per 1 % of rates
    # Theta is returned per calendar day (/365).
    return {"price": price, "delta": delta, "gamma": gamma, "vega": vega, "theta": theta / 365, "rho": rho}


def implied_vol(price, S, K, T, r, q, kind="call", lo=1e-4, hi=5.0, iters=80):
    """Vectorised bisection: the vol that reproduces an observed option price (NaN if none)."""
    # Implied vol by bisection between 0.01 % and 500 %, on whole arrays at once.
    price = np.asarray(price, dtype=float)
    # Starting bounds for every option: lowest and highest vol tried.
    lo_a = np.full_like(price, lo)
    hi_a = np.full_like(price, hi)  # upper bound for every option
    # 80 halvings: each step keeps the half of the interval that contains the price.
    for _ in range(iters):
        mid = 0.5 * (lo_a + hi_a)
        # If the model price at mid vol is too high, the true vol is lower.
        too_high = bs_price(S, K, T, r, q, mid, kind) > price
        # Move the upper bound down where the price was too high, the lower bound up elsewhere.
        hi_a = np.where(too_high, mid, hi_a)
        lo_a = np.where(too_high, lo_a, mid)  # else raise the lower bound
    # Middle of the final interval = implied vol.
    iv = 0.5 * (lo_a + hi_a)
    # Prices outside the no-arbitrage range (below intrinsic, above the maximum) have no vol: NaN.
    intrinsic_ok = (price > bs_price(S, K, T, r, q, lo, kind)) & (price < bs_price(S, K, T, r, q, hi, kind))
    # Implied vol where it exists, NaN elsewhere.
    return np.where(intrinsic_ok, iv, np.nan)


# --- Bonds -------------------------------------------------------------------------------
def bond_flows(coupon: float, maturity: float, freq: int = 2, face: float = 100.0):
    """Cash-flow times (years from today) and amounts; the last coupon falls on maturity."""
    # Number of coupon dates, counted back from maturity (the first may be a short period).
    n = max(1, int(math.ceil(maturity * freq - 1e-9)))
    # Payment times in years, oldest first.
    times = np.array([maturity - k / freq for k in range(n)][::-1])
    # Keep only future payment dates.
    times = times[times > 1e-9]
    # Coupon on every date, plus the face value at maturity.
    flows = np.full(len(times), face * coupon / freq)
    # Last date also repays the face value.
    flows[-1] += face
    return times, flows  # payment times and amounts


def bond_price(ytm: float, coupon: float, maturity: float, freq: int = 2) -> float:
    """Full (dirty) price per 100 for a yield compounded `freq` times a year."""
    # Price = sum of cash flows discounted at the yield, compounded `freq` times a year.
    t, cf = bond_flows(coupon, maturity, freq)
    # Σ cash flow × (1 + y/f)^(−f·t).
    return float(np.sum(cf * (1 + ytm / freq) ** (-freq * t)))


def bond_ytm(price: float, coupon: float, maturity: float, freq: int = 2) -> float:
    # Yield by bisection between −5 % and 100 %: a higher yield gives a lower price.
    lo, hi = -0.05, 1.0
    # 200 halvings of the interval: far more precise than needed.
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        # Model price too high means the yield is too low: raise the lower bound, else lower the upper bound.
        if bond_price(mid, coupon, maturity, freq) > price:
            lo = mid
        else:
            hi = mid  # price too low: lower the upper bound
    # Middle of the final interval = yield to maturity.
    return 0.5 * (lo + hi)


def bond_risk(ytm: float, coupon: float, maturity: float, freq: int = 2) -> dict:
    """Price, Macaulay and modified duration, convexity, DV01 (per 100 notional)."""
    # Cash flows and their discount factors at the yield.
    t, cf = bond_flows(coupon, maturity, freq)
    # Discount factor of each flow.
    disc = (1 + ytm / freq) ** (-freq * t)
    # Present value of each flow and their sum (the price).
    pv = cf * disc
    # Price = sum of the present values.
    price = float(pv.sum())
    # Macaulay duration = PV-weighted average time; modified = Macaulay / (1 + y/f).
    mac = float((t * pv).sum() / price)
    # Modified duration = % price change per 1 % yield change.
    mod = mac / (1 + ytm / freq)
    # Convexity (discrete compounding), and DV01 = price change for 1 bp.
    conv = float((pv * t * (t + 1 / freq)).sum() / (price * (1 + ytm / freq) ** 2))
    # Everything per 100 of face value; DV01 = modified duration × price × 0.0001.
    return {"price": price, "macaulay": mac, "modified": mod, "convexity": conv, "dv01": mod * price * 1e-4}


# --- Yield curves ------------------------------------------------------------------------
# Tenor labels converted to years.
TENOR_YEARS = {"1M": 1 / 12, "2M": 2 / 12, "3M": 0.25, "4M": 4 / 12, "6M": 0.5, "1Y": 1, "2Y": 2, "3Y": 3,
               "5Y": 5, "7Y": 7, "10Y": 10, "15Y": 15, "20Y": 20, "25Y": 25, "30Y": 30}


def bootstrap_par(tenors: list[float], par: list[float], max_t: float = 30.0) -> pd.DataFrame:
    """Zero-coupon curve from par yields (Treasury CMT convention: semi-annual coupons).

    Par yields are interpolated linearly on a 6-month grid, then each discount factor is
    solved so that a par bond prices at 100:  DF_n = (1 - c/2 * sum_{k<n} DF_k) / (1 + c/2).
    Returns t, par, zero (semi-annual compounding) and df; inputs in %.
    """
    # Par yields in decimals, interpolated on a half-year grid.
    tenors, par = np.asarray(tenors, float), np.asarray(par, float) / 100
    # Half-year grid up to max_t and the par yields interpolated on it.
    grid = np.arange(0.5, max_t + 1e-9, 0.5)
    p = np.interp(grid, tenors, par)  # linear interpolation of par yields
    # Bootstrap: each discount factor makes the par bond on that date price at 100.
    df = np.zeros(len(grid))
    # DF_n = (1 − c/2 × Σ previous DF) / (1 + c/2).
    for i, c in enumerate(p):
        df[i] = (1 - c / 2 * df[:i].sum()) / (1 + c / 2)
    # Zero rates (semi-annual compounding) from the discount factors.
    zero = 2 * (df ** (-1 / (2 * grid)) - 1)
    # Table: maturity, par yield, zero rate (both in %), discount factor.
    return pd.DataFrame({"t": grid, "par": p * 100, "zero": zero * 100, "df": df})


def forward_rate(curve: pd.DataFrame, t1: float, t2: float) -> float:
    """Forward rate (%, semi-annual comp.) between t1 and t2 from a bootstrapped curve."""
    # Discount factor at t1 (1 at time 0), log-linear interpolation between grid points.
    if t1 <= 0:
        df1 = 1.0
    else:
        # log-linear interpolation of the discount factor at t1.
        df1 = float(np.exp(np.interp(t1, curve["t"], np.log(curve["df"]))))
    # Discount factor at t2, then the forward rate between t1 and t2 (semi-annual), in %.
    df2 = float(np.exp(np.interp(t2, curve["t"], np.log(curve["df"]))))
    # (DF1 / DF2)^(1 / (2 × years)) − 1, × 2 for semi-annual, in %.
    return 2 * ((df1 / df2) ** (1 / (2 * (t2 - t1))) - 1) * 100


# Plain-language meaning of each curve regime, in English and French.
REGIMES = {  # key: (English explanation, French explanation)
    "Bull steepener": ("Yields fall, the short end falls most: the market brings forward rate cuts "
                       "(growth scare, dovish central bank).",
                       "Les taux baissent, surtout à court terme : le marché avance des baisses de taux "
                       "(crainte sur la croissance, banque centrale accommodante)."),
    "Bull flattener": ("Yields fall, the long end falls most: flight to quality or lower long-run "
                       "growth/inflation expectations.",
                       "Les taux baissent, surtout à long terme : fuite vers la qualité ou baisse des anticipations "
                       "de croissance et d'inflation à long terme."),
    "Bear steepener": ("Yields rise, the long end rises most: term premium, supply (deficits) or higher "
                       "long-run inflation expectations.",
                       "Les taux montent, surtout à long terme : prime de terme, offre de dette (déficits) ou "
                       "anticipations d'inflation plus élevées."),
    "Bear flattener": ("Yields rise, the short end rises most: the market prices more hikes "
                       "(hawkish central bank, hot inflation data).",
                       "Les taux montent, surtout à court terme : le marché intègre davantage de hausses "
                       "(banque centrale restrictive, inflation forte)."),
    "Little change": ("The curve barely moved over this horizon.", "La courbe a peu bougé sur cette période."),
}
# French names of the regimes.
REGIME_NAMES = {
    "Bull steepener": ("Bull steepener", "Bull steepener (pentification, taux en baisse)"),
    "Bull flattener": ("Bull flattener", "Bull flattener (aplatissement, taux en baisse)"),
    "Bear steepener": ("Bear steepener", "Bear steepener (pentification, taux en hausse)"),
    "Bear flattener": ("Bear flattener", "Bear flattener (aplatissement, taux en hausse)"),
    "Little change": ("Little change", "Peu de changement"),
}


def curve_regime(d_short: float, d_long: float, tol: float = 3.0) -> str:
    """Classify a curve move (both in bp): level = average move, slope = long - short."""
    # Level = average move of short and long yields; slope = long move − short move (in bp).
    level, slope = (d_short + d_long) / 2, d_long - d_short
    # Both below the tolerance: nothing meaningful happened.
    if abs(level) < tol and abs(slope) < tol:
        return "Little change"
    # Bull = yields fell (prices rose); steepener = the long end rose more / fell less than the short end.
    bull = level < 0
    # Bull (yields down): steepener if the slope rose, else flattener.
    if bull:
        return "Bull steepener" if slope > 0 else "Bull flattener"
    # Bear (yields up): same rule on the slope.
    return "Bear steepener" if slope > 0 else "Bear flattener"


# --- FX ------------------------------------------------------------------------------------
def fx_forward(spot: float, r_base: float, r_quote: float, days: int) -> float:
    """Covered interest parity outright for BASE/QUOTE (rates in %, money-market ACT/360).
    The currency with the higher rate trades at a forward discount."""
    # Money-market convention ACT/360.
    t = days / 360
    # Covered interest parity: F = S × (1 + r_quote·t) / (1 + r_base·t).
    return spot * (1 + r_quote / 100 * t) / (1 + r_base / 100 * t)


def pip_factor(pair: str) -> float:
    # Pips per unit: 0.01 for yen pairs, 0.0001 otherwise.
    return 100.0 if pair.endswith("JPY") else 10000.0


# --- Fed funds futures -> FOMC path (CME FedWatch-style) -----------------------------------
def fomc_path(effr: float, meetings: list[date], futures: dict[tuple[int, int], float]) -> pd.DataFrame:
    """Implied policy path from 30-day fed funds futures (rate = 100 - price, a monthly average).

    For each meeting the new rate starts the day after the decision. If the next month has no
    meeting, its whole-month average IS the post-meeting rate; otherwise the meeting month's
    average is split into the days before / after the decision.
    """
    # Start from today's effective fed funds rate and walk meeting by meeting.
    rows, start = [], effr
    # Months that contain a meeting (their futures mix two rates).
    meeting_months = {(m.year, m.month) for m in meetings}
    for m in sorted(meetings):
        # A decision applies from the day after the meeting.
        eff = m + timedelta(days=1)
        # (year, month) of the decision.
        ym = (eff.year, eff.month)
        # Month of the decision and the month after it.
        nxt = (eff.year + (eff.month == 12), eff.month % 12 + 1)
        # Days in the meeting month and days before the decision.
        n_days = calendar.monthrange(*ym)[1]
        # Days of the month before the new rate applies.
        before = eff.day - 1
        # Clean case: the next month has no meeting, so its future gives the post-meeting rate directly.
        if nxt not in meeting_months and nxt in futures:
            end = futures[nxt]
        # Otherwise: the meeting-month future averages the old rate (before) and the new one (after); solve for the new rate.
        elif ym in futures and before < n_days:
            end = (futures[ym] * n_days - start * before) / (n_days - before)
        # Not enough contracts: skip this meeting.
        else:
            continue
        # Implied rate after the meeting and the move in bp; the next meeting starts from here.
        rows.append({"meeting": m, "implied": end, "move_bp": (end - start) * 100,
                     "cum_bp": (end - effr) * 100})
        # Next meeting starts from this implied rate.
        start = end
    # One row per meeting: date, implied rate, move and cumulative move in bp.
    return pd.DataFrame(rows)


def move_probability(move_bp: float, step: float = 25.0, short: bool = False, fr: bool = False) -> str:
    """Reading of an implied move as a probability of 25 bp steps (CME FedWatch convention)."""
    # Turn an implied move into words: '60 % chance of a 25 bp cut', 'no change priced'...
    if not np.isfinite(move_bp):
        return "n/a"
    # Number of 25 bp steps priced.
    n = abs(move_bp) / step
    # French wording.
    if fr:
        side = "hausse" if move_bp > 0 else "baisse"
        # Less than 5 % of a step: no change priced.
        if n < 0.05:
            return "statu quo" if short else "aucun changement intégré"
        # Up to one step: probability of that step.
        if n <= 1:
            return f"{n:.0%} {side}" if short else f"{n:.0%} de probabilité d'une {side} de 25 pb"
        # More than one step: one full move plus the probability of a second.
        return (f"1 {side} + {n - 1:.0%}" if short else
                f"une {side} de 25 pb entièrement intégrée + {n - 1:.0%} d'une seconde")
    # English wording.
    side = "hike" if move_bp > 0 else "cut"
    # Same three cases in English.
    if n < 0.05:
        return "no change" if short else "no change priced"
    if n <= 1:  # up to one step
        return f"{n:.0%} {side}" if short else f"{n:.0%} chance of a 25 bp {side}"  # probability of that step
    return f"1 {side} + {n - 1:.0%}" if short else f"25 bp {side} fully priced + {n - 1:.0%} of another"  # one full step plus part of another


# --- Sensitivities -------------------------------------------------------------------------
def betas(driver: pd.Series, targets: pd.DataFrame, window: int = 252) -> pd.DataFrame:
    """OLS beta, correlation and R^2 of each target's daily move on the driver's daily move."""
    # Daily moves of the driver and of each target on common dates, last `window` days.
    df = pd.concat([driver.rename("_x"), targets], axis=1).dropna().iloc[-window:]
    # Results, one row per target, and the driver's moves.
    out = []
    x = df["_x"]  # driver's moves
    # For each target: beta = cov / var, correlation, R² and number of observations.
    for col in targets.columns:
        y = df[col]
        # Fewer than 30 points or a flat driver: no estimate.
        if len(y) < 30 or x.var() == 0:
            out.append((col, np.nan, np.nan, np.nan, len(y)))
            # Next target.
            continue
        # Beta = cov(x, y) / var(x); correlation; R² = correlation².
        b = float(np.cov(x, y)[0, 1] / x.var())
        c = float(np.corrcoef(x, y)[0, 1])  # correlation
        out.append((col, b, c, c * c, len(y)))  # asset, beta, correlation, R², observations
    # Table indexed by asset: beta, correlation, R², observations.
    return pd.DataFrame(out, columns=["asset", "beta", "corr", "r2", "n"]).set_index("asset")


# --- Structured products (Monte Carlo, risk-neutral GBM) -----------------------------------
def simulate_performance(n_assets: int, vol, rho: float, r: float, q, T: float, freq: int,
                         n_paths: int = 20000, seed: int = 11) -> tuple[np.ndarray, np.ndarray]:
    """Performances S_t/S_0 on the observation dates (every 1/freq year until T).

    Returns (times, perf) with perf shaped (paths, dates, assets). Antithetic draws halve
    the noise; one common correlation rho between all underlyings.
    """
    # Observation dates every 1/freq year until T.
    n_obs = max(1, int(round(T * freq)))
    # Time step in years and the date of each observation.
    dt = 1.0 / freq
    times = np.arange(1, n_obs + 1) * dt  # observation times in years
    # One vol and one dividend yield per asset.
    vol = np.broadcast_to(np.asarray(vol, float), (n_assets,))
    # Same broadcast for the dividend yields.
    q = np.broadcast_to(np.asarray(q, float), (n_assets,))
    # Correlation matrix with the same correlation for every pair, and its Cholesky factor.
    corr = np.full((n_assets, n_assets), rho)
    # Ones on the diagonal; tiny jitter keeps the Cholesky stable when ρ = 1.
    np.fill_diagonal(corr, 1.0)
    chol = np.linalg.cholesky(corr + 1e-12 * np.eye(n_assets))  # Cholesky factor: turns independent draws into correlated ones
    # Fixed seed: the same inputs always give the same price.
    rng = np.random.default_rng(seed)
    # Correlated normal draws; antithetic variates (z and −z) halve the noise for the same cost.
    half = rng.standard_normal((n_paths // 2, n_obs, n_assets)) @ chol.T
    # Stack the draws and their mirror images.
    z = np.concatenate([half, -half])
    # Lognormal steps under the risk-neutral measure: (r − q − σ²/2)dt + σ√dt z.
    steps = (r - q - 0.5 * vol ** 2) * dt + vol * math.sqrt(dt) * z
    # Performance S_t / S_0 on each observation date (paths × dates × assets).
    return times, np.exp(np.cumsum(steps, axis=1))


def autocall_engine(perf: np.ndarray, times: np.ndarray, r_disc: float, kind: str,
                    call_barriers: np.ndarray, coupon_barrier: float, protection: float,
                    first_call: int = 1, memory: bool = True) -> dict:
    """Value of an autocallable note as A + B * coupon (coupon per year, per 100).

    kind "athena":  coupons accumulate and are paid only on early/final redemption (snowball)
    kind "phoenix": coupon paid on each date the worst performance is >= coupon barrier
                    (memory: missed coupons are caught up)
    Early redemption at 100 on date i >= first_call if worst >= call barrier i.
    At maturity, if never called: 100 if worst >= protection, else 100 * worst performance.
    """
    # Worst performer of the basket (a single asset is its own worst).
    worst = perf.min(axis=2)  # (paths, dates)
    # Number of paths and of observation dates.
    n_paths, n_obs = worst.shape
    # Observations per year and discount factor of each date.
    freq = 1 / (times[1] - times[0]) if n_obs > 1 else 1 / times[0]
    # Discount factor of each observation date.
    disc = np.exp(-r_disc * times)
    # Paths still alive; A = value of principal paid, B = value of 1 unit of annual coupon (both averaged later).
    alive = np.ones(n_paths, dtype=bool)
    A = np.zeros(n_paths)  # principal and capital PV
    B = np.zeros(n_paths)  # PV of coupons per unit of annual coupon
    # Missed coupons (memory), call and coupon probabilities by date, life of each path.
    missed = np.zeros(n_paths)
    # Share of paths called / paying a coupon on each date; date of exit of each path (maturity by default).
    call_prob = np.zeros(n_obs)
    coupon_prob = np.zeros(n_obs)  # coupon probability by date
    life = np.full(n_paths, times[-1])  # exit date of each path (maturity unless called)
    # Walk through the observation dates.
    for i in range(n_obs):
        w = worst[:, i]
        # Worst performance on date i, and whether it is the final date.
        is_last = i == n_obs - 1
        # Phoenix: pay the coupon if above the coupon barrier (plus missed ones with memory), call if above the autocall barrier.
        if kind == "phoenix":
            pays = alive & (w >= coupon_barrier)
            # With memory, a paying date also pays the coupons missed since the last payment.
            periods = 1 + (missed if memory else 0)
            B += np.where(pays, periods / freq * disc[i], 0.0)  # PV of the coupons paid today (with caught-up ones)
            # Probability of a coupon on this date.
            coupon_prob[i] = pays.mean()
            # Reset the missed count where a coupon was paid, add one where an alive path missed it.
            missed = np.where(pays, 0, np.where(alive, missed + 1, missed))
            # Called if alive, past the non-call period and above the autocall barrier: 100 % paid now.
            called = alive & (i + 1 >= first_call) & (w >= call_barriers[i])
            A += np.where(called, 100 * disc[i], 0.0)  # called: 100 % paid now
        # Athena / autocall: on a call, pay 100 % plus all accumulated coupons.
        else:  # athena / snowball
            called = alive & (i + 1 >= first_call) & (w >= call_barriers[i])
            # 100 % plus every coupon accumulated since issue ((i + 1) periods).
            A += np.where(called, 100 * disc[i], 0.0)
            B += np.where(called, (i + 1) / freq * disc[i], 0.0)  # plus all accumulated coupons
        # Record the call probability and the call date, and remove called paths.
        call_prob[i] = called.mean()
        # Paths called on this date leave on this date.
        life = np.where(called, times[i], life)
        # Called paths stop.
        alive &= ~called
        # At maturity: 100 % if above the protection barrier, else the worst performance (capital loss).
        if is_last:
            ok = alive & (w >= protection)
            # Above protection: 100 %; below: 100 × worst performance.
            A += np.where(ok, 100 * disc[i], np.where(alive, 100 * w * disc[i], 0.0))
    # Paths that end with a capital loss.
    loss = alive & (worst[:, -1] < protection)
    # Averages over all paths: A, B, probabilities, loss size, expected life, final performance.
    return {
        "A": float(A.mean()), "B": float(B.mean()), "call_prob": call_prob, "coupon_prob": coupon_prob,
        "loss_prob": float(loss.mean()),
        "loss_given_loss": float((100 * (1 - worst[loss, -1])).mean()) if loss.any() else 0.0,
        "expected_life": float(life.mean()), "final_worst": worst[:, -1],
    }


def fair_coupon(engine: dict, target: float) -> float:
    """Annual coupon that sets the note value to `target` (value is linear in the coupon)."""
    # Value = A + coupon × B, so the fair coupon solves A + c·B = target.
    return (target - engine["A"]) / engine["B"] if engine["B"] > 0 else np.nan


def reverse_convertible(perf: np.ndarray, times: np.ndarray, r_disc: float, strike: float,
                        barrier: float | None) -> dict:
    """Unconditional coupon; at maturity 100, or 100 * worst / strike if worst < strike and
    (barrier version) the barrier was breached on the final date."""
    # Final level of the worst performer and discount factors.
    worst = perf.min(axis=2)
    # Worst performance at maturity.
    final = worst[:, -1]
    # Discount factors; observations per year (coupon frequency).
    disc = np.exp(-r_disc * times)
    freq = 1 / (times[1] - times[0]) if len(times) > 1 else 1 / times[0]  # coupons per year
    # Below the barrier (or the strike without barrier): the investor gets the performance, else 100 %.
    hit = final < (barrier if barrier is not None else strike)
    # Loss only if the barrier was hit and the final level is below the strike.
    redemption = np.where(hit & (final < strike), 100 * final / strike, 100.0)
    # Principal value A; B = value of 1 unit of annual coupon paid on every date (coupons are guaranteed).
    A = float((redemption * disc[-1]).mean())
    # Coupons are paid on every date whatever happens.
    B = float(disc.sum() / freq)
    # A, B, probability and average size of a loss, final performances.
    return {"A": A, "B": B, "loss_prob": float((hit & (final < strike)).mean()),
            "loss_given_loss": float((100 - redemption[redemption < 100]).mean()) if (redemption < 100).any() else 0.0,
            "final_worst": final}


def cln_value(coupon: float, spread_bp: float, recovery: float, r: float, T: float, freq: int = 4) -> dict:
    """Credit-linked note on one reference entity, flat hazard rate lambda = spread / (1 - R)."""
    # Default intensity from the credit triangle: spread / (1 − recovery).
    lam = spread_bp / 1e4 / (1 - recovery)
    # Coupon dates, survival probabilities and discount factors.
    times = np.arange(1, int(round(T * freq)) + 1) / freq
    # Survival to each date, to the previous date, and discount factors.
    surv = np.exp(-lam * times)
    surv_prev = np.concatenate([[1.0], surv[:-1]])  # survival to the previous date
    disc = np.exp(-r * times)  # risk-free discount factors
    # Coupons and principal are paid only if the entity survives.
    coupons = float((coupon / freq * 100 * disc * surv).sum())
    # Principal repaid at maturity if no default.
    principal = float(100 * disc[-1] * surv[-1])
    # Recovery paid mid-period on default (probability of defaulting in each period).
    mid_disc = np.exp(-r * (times - 0.5 / freq))
    # Recovery × 100 × probability of default in each period, discounted mid-period.
    rec = float((recovery * 100 * mid_disc * (surv_prev - surv)).sum())
    # Note value, default probability, intensity, expected loss and the survival curve.
    return {"value": coupons + principal + rec, "pd": 1 - surv[-1], "hazard": lam,
            "expected_loss": (1 - surv[-1]) * (1 - recovery) * 100, "survival": surv, "times": times}


# --- Option chains -> smile, ATM vol, risk reversal, butterfly -----------------------------
def smile_from_chain(chain: pd.DataFrame, spot: float, r: float, q: float = 0.0,
                     min_price: float = 0.05, max_wing: float | None = None,
                     max_trade_age: float = 5) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Implied vols from out-of-the-money options (puts below spot, calls above), per expiry.

    Returns (points, summary): points = expiry, days, strike, moneyness K/S, iv, delta (call delta);
    summary per expiry = ATM vol (at the forward), 25-delta risk reversal (call − put vol) and
    butterfly ((call + put)/2 − ATM), all in vol points.
    """
    # No chain or no spot: empty tables.
    if chain is None or chain.empty or not np.isfinite(spot):
        return pd.DataFrame(), pd.DataFrame()
    # Smile points and one summary row per expiry.
    pts, summ = [], []
    # One smile per expiry.
    for (exp, days), g in chain.groupby(["expiry", "days"]):
        # Time to expiry and forward price.
        T = max(days, 1) / 365
        # Forward = S × e^((r − q)T): ATM is measured at the forward.
        fwd = spot * math.exp((r - q) * T)
        # Out-of-the-money options only (puts below the forward, calls above): they are the liquid ones.
        otm = g[((g["type"] == "put") & (g["strike"] < fwd)) | ((g["type"] == "call") & (g["strike"] >= fwd))]
        # Ignore options cheaper than the minimum price (too much rounding noise).
        otm = otm[otm["mid"] > min_price]
        # Prefer live two-way quotes with a reasonable bid/ask spread: on thin chains the last trade
        # can be days old and gives a meaningless vol.
        if "quoted" in otm:
            good = otm[otm["quoted"] & (otm["spread"] < 0.6)]
            if len(good) >= 5:
                # Enough good quotes: use only them.
                otm = good
            # Outside US hours: keep recent trades only, else skip the expiry.
            elif "trade_age" in otm:
                otm = otm[otm["trade_age"].fillna(99) <= max_trade_age]
                # Too few strikes left after the filter: skip the expiry.
                if len(otm) < 5:
                    continue
        # Need at least 5 strikes for a smile.
        if len(otm) < 5:
            continue
        # Implied vol of each option from its mid price.
        ivs = np.concatenate([
            implied_vol(otm.loc[otm["type"] == k, "mid"].to_numpy(), spot, otm.loc[otm["type"] == k, "strike"].to_numpy(),
                        T, r, q, k) for k in ("put", "call")])
        # Strikes in the same order (puts then calls).
        strikes = np.concatenate([otm.loc[otm["type"] == k, "strike"].to_numpy() for k in ("put", "call")])
        # Keep plausible vols (1 % to 300 %), sorted by strike.
        ok = np.isfinite(ivs) & (ivs > 0.01) & (ivs < 3)
        # Fewer than 5 usable vols: skip the expiry.
        if ok.sum() < 5:
            continue
        # Usable strikes and vols, sorted by strike.
        k_, iv_ = strikes[ok], ivs[ok]
        order = np.argsort(k_)  # sort by strike
        k_, iv_ = k_[order], iv_[order]  # sorted strikes and vols
        # Remove isolated spikes: more than 3 vol points away from the median of their neighbours.
        if len(iv_) >= 5:
            med = pd.Series(iv_).rolling(5, center=True, min_periods=3).median().to_numpy()
            # Keep points within 3 vol points of the local median.
            keep = np.abs(iv_ - med) <= 0.03
            if keep.sum() >= 5:  # only if at least 5 points remain
                k_, iv_ = k_[keep], iv_[keep]
        # Thin chains (FX ETFs): drop wings far from the at-the-money vol.
        if max_wing is not None:
            atm0 = float(np.interp(fwd, k_, iv_))
            # Keep points within max_wing vol points of the ATM vol (≥ 4 needed).
            keep = np.abs(iv_ - atm0) <= max_wing / 100
            if keep.sum() < 4:  # too few points left
                continue
            k_, iv_ = k_[keep], iv_[keep]  # kept points
        # Call delta of each strike (for the smile chart and the 25-delta points).
        d1 = (np.log(spot / k_) + (r - q + 0.5 * iv_ ** 2) * T) / (iv_ * math.sqrt(T))
        # Call delta = e^(−qT) N(d1).
        cdelta = math.exp(-q * T) * norm_cdf(d1)
        # One smile point per strike.
        for k, v, d in zip(k_, iv_, cdelta):
            pts.append({"expiry": exp, "days": days, "strike": k, "moneyness": k / spot, "iv": v * 100, "delta": d})
        # ATM vol at the forward.
        atm = float(np.interp(fwd, k_, iv_)) * 100
        # 25-delta call and 25-delta put vols (put delta −0.25 = call delta 0.75), by interpolation on delta.
        dd, vv = cdelta[::-1], iv_[::-1]
        # Interpolate only inside the range of deltas available, else NaN.
        c25 = float(np.interp(0.25, dd, vv)) * 100 if dd.min() < 0.25 < dd.max() else np.nan
        p25 = float(np.interp(0.75, dd, vv)) * 100 if dd.min() < 0.75 < dd.max() else np.nan  # put delta -0.25
        # Risk reversal = call vol − put vol; butterfly = average of the wings − ATM.
        summ.append({"expiry": exp, "days": days, "atm": atm, "c25": c25, "p25": p25,
                     "rr25": c25 - p25, "bf25": (c25 + p25) / 2 - atm})
    # All smile points, and one summary row per expiry.
    return pd.DataFrame(pts), pd.DataFrame(summ)
