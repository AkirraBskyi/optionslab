"""Delta-hedging engine for a single price path.

``run_hedge`` buys or sells an option (call, put or straddle) at the
Black-Scholes model price, hedges its delta with the underlying stock and
re-hedges bar by bar, either on a fixed schedule ("time") or when the net
delta leaves a band ("band"). It books interest on cash, dividends on the
stock hedge and trading costs, and returns a per-bar frame, a trade log and a
P&L attribution:

    total_pnl = option_pnl + hedge_pnl + carry - costs

There is no look-ahead: bar ``t`` uses only ``spot[:t+1]`` and ``iv[:t+1]``,
and every trade is done at the close of its bar.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from optionslab import bs

__all__ = ["HedgeConfig", "HedgeResult", "run_hedge"]

_EXPIRY_EPS = 1e-12
_LEGS = {"call": ("call",), "put": ("put",), "straddle": ("call", "put")}


@dataclass(frozen=True)
class HedgeConfig:
    """Strategy and cost settings for ``run_hedge``."""

    kind: str = "call"            # call / put / straddle (call + put, same strike)
    side: str = "long"            # long / short
    contracts: float = 1.0        # > 0
    multiplier: int = 100
    moneyness: float = 1.0        # strike = moneyness * spot at open
    tenor_days: int = 30          # calendar days to expiry
    mode: str = "single"          # single: one option; rolling: reopen at each expiry
    rehedge: str = "time"         # time: every N bars; band: when |net delta| > band
    rehedge_every: int = 1        # bars between hedges (time mode)
    delta_band: float = 5.0       # allowed net delta, shares per contract (band mode)
    r: float = 0.04
    q: float = 0.013
    stock_commission: float = 0.005       # $ per share
    stock_half_spread_bps: float = 1.0    # bps of stock price
    option_half_spread_pct: float = 0.01  # fraction of option trade value
    option_fee: float = 0.65              # $ per option per contract


@dataclass
class HedgeResult:
    """Output of ``run_hedge``.

    frame   -- one row per bar, state after that bar's trades
    trades  -- columns bar, type, qty, price, cost
    summary -- total_pnl, option_pnl, hedge_pnl, carry, costs, n_rehedges, truncated
    config  -- the HedgeConfig used
    """

    frame: pd.DataFrame
    trades: pd.DataFrame
    summary: dict
    config: HedgeConfig


def _validate_config(c):
    if c.kind not in _LEGS:
        raise ValueError(f"kind must be 'call', 'put' or 'straddle', got {c.kind!r}")
    if c.side not in ("long", "short"):
        raise ValueError(f"side must be 'long' or 'short', got {c.side!r}")
    if c.mode not in ("single", "rolling"):
        raise ValueError(f"mode must be 'single' or 'rolling', got {c.mode!r}")
    if c.rehedge not in ("time", "band"):
        raise ValueError(f"rehedge must be 'time' or 'band', got {c.rehedge!r}")
    if not c.contracts > 0:
        raise ValueError(f"contracts must be positive, got {c.contracts!r}")
    if not c.tenor_days > 0:
        raise ValueError(f"tenor_days must be positive, got {c.tenor_days!r}")
    if not c.rehedge_every >= 1:
        raise ValueError(f"rehedge_every must be at least 1, got {c.rehedge_every!r}")
    if not c.moneyness > 0:
        raise ValueError(f"moneyness must be positive, got {c.moneyness!r}")
    if not c.delta_band >= 0:
        raise ValueError(f"delta_band must be non-negative, got {c.delta_band!r}")


def _validate_inputs(spot, iv, dates, dt):
    spot = np.asarray(spot, dtype=float)
    if spot.ndim != 1:
        raise ValueError("spot must be a 1-D array of closing prices")
    if spot.size < 2:
        raise ValueError("spot must contain at least 2 bars")
    if not np.all(np.isfinite(spot)):
        raise ValueError("spot must not contain NaN or inf")
    if np.any(spot <= 0):
        raise ValueError("spot prices must be positive")

    iv = np.asarray(iv, dtype=float)
    if iv.ndim == 0:
        iv = np.full(spot.shape, float(iv))
    if iv.shape != spot.shape:
        raise ValueError(f"iv must be a scalar or have the same length as spot ({spot.size})")
    if not np.all(np.isfinite(iv)):
        raise ValueError("iv must not contain NaN or inf")
    if np.any(iv < 0):
        raise ValueError("iv must not be negative")

    if dates is not None:
        dates = pd.DatetimeIndex(dates)
        if len(dates) != spot.size:
            raise ValueError(f"dates must have the same length as spot ({spot.size})")
        if not dates.is_monotonic_increasing or dates.has_duplicates:
            raise ValueError("dates must be strictly increasing")
    elif not dt > 0:
        raise ValueError(f"dt must be positive, got {dt!r}")
    return spot, iv, dates


def run_hedge(spot, iv, config, dates=None, dt=1 / 252):
    """Simulate a delta-hedged option position along one price path.

    Parameters
    ----------
    spot : 1-D array of closing prices.
    iv : scalar or array (same length as spot) of annual implied volatility,
        used to price the option and compute its Greeks on each bar.
    config : HedgeConfig.
    dates : optional dates for the bars. When given, time is measured in
        calendar days / 365 (both time to expiry and the carry step) and the
        frame is indexed by these dates.
    dt : years per bar when ``dates`` is not given.

    Returns
    -------
    HedgeResult
    """
    c = config
    _validate_config(c)
    spot, iv, dates = _validate_inputs(spot, iv, dates, dt)
    n = spot.size

    legs = _LEGS[c.kind]
    sign = 1.0 if c.side == "long" else -1.0
    units = sign * c.contracts * c.multiplier  # signed shares of exposure per leg
    tenor = c.tenor_days / 365.0

    if dates is not None:
        days = ((dates - dates[0]) / pd.Timedelta(days=1)).to_numpy(dtype=float)
        clock = days / 365.0  # years since the first bar, calendar time
    else:
        clock = np.arange(n) * dt

    def stock_cost(qty, price):
        return abs(qty) * (c.stock_commission + price * c.stock_half_spread_bps / 1e4)

    def option_cost(value):
        return c.option_half_spread_pct * abs(value) + c.option_fee * c.contracts * len(legs)

    def time_left(t0, u):
        """Years to expiry on bars ``u`` for an option opened on bar ``t0``."""
        if dates is not None:
            return (c.tenor_days - (days[u] - days[t0])) / 365.0
        return tenor - (u - t0) * dt

    def lifetime_greeks(t0):
        """Per-share price, delta, gamma (summed over legs) of an option opened on
        bar t0, for each bar from t0 to its expiry or the end of the data.

        Done in one vectorised call per Greek for speed; the value on bar u uses
        only spot[u] and iv[u], so there is no look-ahead.
        """
        u = np.arange(t0, n)
        T = time_left(t0, u)
        expired = np.flatnonzero(T <= _EXPIRY_EPS)
        end = u[expired[0]] if expired.size else n - 1
        u = u[: end - t0 + 1]
        T = np.where(T[: u.size] <= _EXPIRY_EPS, 0.0, T[: u.size])  # bs: intrinsic at T = 0
        S, K, sigma = spot[u], c.moneyness * spot[t0], iv[u]
        p = sum(bs.price(S, K, T, c.r, sigma, k, q=c.q) for k in legs)
        d = sum(bs.delta(S, K, T, c.r, sigma, k, q=c.q) for k in legs)
        g = sum(bs.gamma(S, K, T, c.r, sigma, k, q=c.q) for k in legs)
        return p, d, g

    trades = []
    rows = []
    cash = 0.0
    hedge = 0.0
    option_pnl = hedge_pnl = carry = costs = 0.0
    n_rehedges = 0

    # State of the live option.
    t_open = 0
    curve = None  # per-share (price, delta, gamma) arrays from t_open onwards
    entry_value = 0.0
    value = delta = gamma = 0.0  # signed position totals

    def mark(t):
        """Mark the live option on bar t: update position Greeks, return per-share price."""
        nonlocal value, delta, gamma
        i = t - t_open
        p = curve[0][i]
        value, delta, gamma = units * p, units * curve[1][i], units * curve[2][i]
        return p

    def set_hedge(t, target):
        """Trade the stock so that hedge == target; return True if a trade happened."""
        nonlocal cash, hedge, costs
        qty = target - hedge
        if qty == 0.0:
            return False
        cost = stock_cost(qty, spot[t])
        cash -= qty * spot[t] + cost
        costs += cost
        hedge = target
        trades.append((t, "hedge", qty, spot[t], cost))
        return True

    def open_option(t):
        nonlocal cash, costs, t_open, curve, entry_value
        t_open = t
        curve = lifetime_greeks(t)
        p = mark(t)
        cost = option_cost(value)
        cash -= value + cost
        costs += cost
        entry_value = value
        trades.append((t, "open_option", sign * c.contracts, p, cost))
        set_hedge(t, -delta)

    def close_option(t, kind, per_share, cost):
        nonlocal cash, costs, option_pnl, curve, value, delta, gamma
        exit_value = units * per_share
        cash += exit_value - cost
        costs += cost
        option_pnl += exit_value - entry_value
        trades.append((t, kind, -sign * c.contracts, per_share, cost))
        curve = None
        value = delta = gamma = 0.0
        set_hedge(t, 0.0)

    def record(t):
        equity = cash + value + hedge * spot[t]
        rows.append((spot[t], iv[t], value, delta, gamma, hedge, cash, equity, equity))

    open_option(0)
    record(0)

    truncated = False
    for t in range(1, n):
        step = clock[t] - clock[t - 1]
        interest = cash * c.r * step
        dividends = hedge * spot[t - 1] * c.q * step
        cash += interest + dividends
        carry += interest + dividends
        hedge_pnl += hedge * (spot[t] - spot[t - 1])

        p = mark(t)
        if time_left(t_open, t) <= _EXPIRY_EPS:
            close_option(t, "expire_option", p, 0.0)  # p is the intrinsic value here
            if c.mode == "single":
                record(t)
                break
            if t < n - 1:  # no point opening an option that would be closed at once
                open_option(t)
            record(t)
            continue

        if t == n - 1:  # data ends while the option is alive
            close_option(t, "close_option", p, option_cost(value))
            truncated = True
            record(t)
            break

        if c.rehedge == "time":
            due = (t - t_open) % c.rehedge_every == 0
        else:
            due = abs(delta + hedge) > c.delta_band * c.contracts
        if due and set_hedge(t, -delta):
            n_rehedges += 1
        record(t)

    index = dates[: len(rows)] if dates is not None else pd.RangeIndex(len(rows))
    frame = pd.DataFrame(rows, index=index, columns=["spot", "iv", "option_value", "delta", "gamma",
                                                     "hedge_shares", "cash", "equity", "pnl"])
    trades = pd.DataFrame(trades, columns=["bar", "type", "qty", "price", "cost"])
    trades["bar"] = trades["bar"].astype(int)

    summary = {
        "total_pnl": float(frame["pnl"].iloc[-1]),
        "option_pnl": float(option_pnl),
        "hedge_pnl": float(hedge_pnl),
        "carry": float(carry),
        "costs": float(costs),
        "n_rehedges": int(n_rehedges),
        "truncated": bool(truncated),
    }
    return HedgeResult(frame=frame, trades=trades, summary=summary, config=c)
