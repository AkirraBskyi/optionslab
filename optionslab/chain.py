"""Option chain loading and cleaning (v2 stage B).

`clean_chain` is a pure function; `fetch_yahoo` is the only code that touches
the network and imports yfinance lazily.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from optionslab import bs

RAW_COLUMNS = ["contract", "kind", "expiry", "strike", "bid", "ask", "last",
               "volume", "open_interest", "iv_yahoo"]
NEW_COLUMNS = ["mid", "spread_pct", "dte", "T", "iv", "delta", "gamma", "vega", "theta"]


class ChainError(Exception):
    """Base class for chain errors."""


class ChainUnavailableError(ChainError):
    """Network or Yahoo failure."""


class NoOptionsError(ChainError):
    """The ticker has no listed options (or was not found)."""


@dataclass
class ChainSnapshot:
    symbol: str
    spot: float
    asof: datetime
    market_state: str
    quotes: pd.DataFrame


def _implied_vols(mid, spot, strikes, T, r, kinds, q):
    """Implied vol for many quotes at once (bisection); same NaN rules as bs.implied_vol."""
    iv = np.full(len(mid), np.nan)
    for kind in ("call", "put"):
        sel = (kinds == kind) & np.isfinite(mid) & (mid > 0)
        if not sel.any():
            continue
        m, k, t = mid[sel], strikes[sel], T[sel]
        fwd, disc_k = spot * np.exp(-q * t), k * np.exp(-r * t)
        lower = np.maximum(fwd - disc_k, 0.0) if kind == "call" else np.maximum(disc_k - fwd, 0.0)
        upper = fwd if kind == "call" else disc_k

        def model(sigma):
            return np.atleast_1d(bs.price(spot, k, t, r, sigma, kind, q))

        lo = np.full(len(m), bs.IV_MIN)
        hi = np.full(len(m), bs.IV_MAX)
        ok = (m > lower) & (m < upper) & (model(lo) <= m) & (model(hi) >= m)
        for _ in range(60):
            midpoint = (lo + hi) / 2
            below = model(midpoint) < m
            lo = np.where(below, midpoint, lo)
            hi = np.where(below, hi, midpoint)
        iv[sel] = np.where(ok, (lo + hi) / 2, np.nan)
    return iv


def clean_chain(raw: pd.DataFrame, spot: float, asof: datetime,
                r: float = 0.04, q: float = 0.0) -> pd.DataFrame:
    """Add mid, spread, dte, T, implied vol and greeks to a raw chain."""
    df = raw.copy()
    asof_date = asof.date()
    if len(df):
        keep = (pd.to_numeric(df["strike"], errors="coerce") > 0) & \
               df["expiry"].map(lambda d: d >= asof_date).astype(bool)
        df = df[keep]
    for col in ("volume", "open_interest"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in ("strike", "bid", "ask", "last"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)

    df = df.sort_values(["expiry", "strike", "kind"]).reset_index(drop=True)

    good = (df["bid"] > 0) & (df["ask"] >= df["bid"])
    mid = ((df["bid"] + df["ask"]) / 2).where(good, np.nan)
    df["mid"] = mid.astype(float)
    df["spread_pct"] = ((df["ask"] - df["bid"]) / df["mid"]).where(good, np.nan).astype(float)
    df["dte"] = df["expiry"].map(lambda d: (d - asof_date).days).astype(int)
    df["T"] = np.where(df["dte"] == 0, 0.5 / 365, df["dte"] / 365.0).astype(float)

    iv = _implied_vols(df["mid"].to_numpy(float), spot, df["strike"].to_numpy(float),
                       df["T"].to_numpy(float), r, df["kind"].to_numpy(), q)
    df["iv"] = iv

    ok = np.isfinite(iv)
    for name in ("delta", "gamma", "vega", "theta"):
        df[name] = np.nan
    for kind in ("call", "put"):
        sel = ok & (df["kind"] == kind).to_numpy()
        if not sel.any():
            continue
        sub = df[sel]
        args = (spot, sub["strike"].to_numpy(), sub["T"].to_numpy(), r,
                sub["iv"].to_numpy(), kind, q)
        for name in ("delta", "gamma", "vega", "theta"):
            df.loc[sel, name] = np.atleast_1d(getattr(bs, name)(*args)).astype(float)
    return df


def pick_expiries(expiries, n: int, near: int = 4) -> list:
    """Choose n expiries: the `near` closest ones, the rest spread evenly out to the last.

    Tickers with daily expiries list dozens of dates; taking just the first n would
    cover only a few weeks and flatten the volatility surface.
    """
    expiries = list(expiries)
    if n <= 0:
        return []
    if len(expiries) <= n:
        return expiries
    near = min(near, n)
    rest = expiries[near:]
    idx = np.linspace(0, len(rest) - 1, n - near).round().astype(int) if n > near else []
    return expiries[:near] + [rest[i] for i in sorted(set(idx))]


def fetch_yahoo(symbol: str, max_expiries: int = 12):
    """Download a chain from Yahoo. Returns (raw, spot, asof, market_state)."""
    import yfinance as yf

    t = yf.Ticker(symbol)
    expiries = tuple(t.options or ())
    if not expiries:
        raise NoOptionsError(f"No listed options found for {symbol}.")
    frames = []
    spot = np.nan
    asof = None
    market_state = ""
    for exp in pick_expiries(expiries, max_expiries):
        oc = t.option_chain(exp)
        for kind, side in (("call", oc.calls), ("put", oc.puts)):
            if side is None or len(side) == 0:
                continue
            frames.append(pd.DataFrame({
                "contract": side["contractSymbol"].to_numpy(),
                "kind": kind,
                "expiry": datetime.strptime(exp, "%Y-%m-%d").date(),
                "strike": side["strike"].to_numpy(),
                "bid": side["bid"].to_numpy(),
                "ask": side["ask"].to_numpy(),
                "last": side["lastPrice"].to_numpy(),
                "volume": side["volume"].to_numpy(),
                "open_interest": side["openInterest"].to_numpy(),
                "iv_yahoo": side["impliedVolatility"].to_numpy(),
            }))
        if asof is None:
            und = oc.underlying or {}
            spot = und.get("regularMarketPrice", np.nan)
            ts = und.get("regularMarketTime")
            if ts is not None:
                asof = datetime.fromtimestamp(float(ts), tz=timezone.utc)
            market_state = str(und.get("marketState", ""))
    if asof is None:
        asof = datetime.now(timezone.utc)
    raw = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=RAW_COLUMNS)
    return raw, float(spot), asof, market_state


def load_chain(symbol: str, max_expiries: int = 12, fetch=None,
               r: float = 0.04, q: float = 0.0) -> ChainSnapshot:
    """Fetch and clean a chain. `fetch` defaults to the module's `fetch_yahoo`."""
    symbol = (symbol or "").strip().upper()
    if not symbol:
        raise ValueError("Symbol must not be blank.")
    if fetch is None:
        fetch = fetch_yahoo  # looked up at call time so tests can monkeypatch it
    try:
        raw, spot, asof, market_state = fetch(symbol, max_expiries)
    except ChainError:
        raise
    except Exception as exc:
        raise ChainUnavailableError(
            f"Could not load the option chain for {symbol}: {exc}") from exc
    if raw is None or len(raw) == 0:
        raise NoOptionsError(f"No listed options found for {symbol}.")
    quotes = clean_chain(raw, spot, asof, r=r, q=q)
    return ChainSnapshot(symbol=symbol, spot=spot, asof=asof,
                         market_state=market_state, quotes=quotes)


def _search_yahoo(query: str):
    import yfinance as yf
    return yf.Search(query, max_results=20).quotes


def search_tickers(query: str, fetch=None, limit: int = 8) -> list[dict]:
    """Search stocks and ETFs by name or symbol; network errors give []."""
    query = (query or "").strip()
    if not query:
        return []
    if fetch is None:
        fetch = _search_yahoo
    try:
        hits = fetch(query) or []
    except Exception:
        return []
    out = []
    for h in hits:
        if h.get("quoteType") not in ("EQUITY", "ETF") or not h.get("symbol"):
            continue
        out.append(dict(symbol=h["symbol"],
                        name=h.get("shortname") or h.get("longname") or h["symbol"],
                        type=h["quoteType"]))
        if len(out) >= limit:
            break
    return out
