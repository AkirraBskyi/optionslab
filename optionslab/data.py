"""SPY and VIX daily close history: yfinance download, local cache, bundled snapshot."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT_PATH = ROOT / "data" / "snapshot" / "spy_vix.csv"
CACHE_DIR = ROOT / "data" / "cache"

COLUMNS = ["date", "spy_close", "vix_close"]
DEFAULT_START = "2005-01-01"
MAX_VIX_FFILL = 3
COVER_TOLERANCE = pd.Timedelta(days=5)


class DataUnavailableError(Exception):
    """Raised when no source can provide the requested history."""


def _to_day(values) -> pd.Series:
    dates = pd.to_datetime(values)
    if getattr(dates.dt, "tz", None) is not None:
        dates = dates.dt.tz_localize(None)
    return dates.dt.normalize()


def clean_history(raw: pd.DataFrame) -> pd.DataFrame:
    """Return a sorted, de-duplicated frame with columns date, spy_close, vix_close.

    Non-positive or non-numeric prices become gaps. Rows without SPY are dropped;
    VIX gaps are forward-filled by at most 3 rows (never backfilled), the rest dropped.
    """
    missing = [c for c in COLUMNS if c not in raw.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    df = raw[COLUMNS].copy()
    df["date"] = _to_day(df["date"])
    for col in ("spy_close", "vix_close"):
        prices = pd.to_numeric(df[col], errors="coerce").astype(float)
        df[col] = prices.where(prices > 0, np.nan)
    df = df.dropna(subset=["date"]).sort_values("date", kind="stable")
    df = df.drop_duplicates("date", keep="last")
    df = df.dropna(subset=["spy_close"])
    df["vix_close"] = df["vix_close"].ffill(limit=MAX_VIX_FFILL)
    df = df.dropna(subset=["vix_close"])
    return df.reset_index(drop=True)


def _close_series(raw: pd.DataFrame, name: str) -> pd.Series:
    close = raw["Close"]
    if isinstance(close, pd.DataFrame):  # MultiIndex columns: (field, ticker)
        close = close.iloc[:, 0]
    close = close.copy()
    close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
    return close.rename(name)


def fetch_yfinance(start, end) -> pd.DataFrame:
    """Download raw SPY and ^VIX closes (unadjusted) from yfinance."""
    import yfinance as yf

    end_excl = pd.Timestamp(end) + pd.Timedelta(days=1)  # yfinance end is exclusive
    kw = dict(start=pd.Timestamp(start).strftime("%Y-%m-%d"),
              end=end_excl.strftime("%Y-%m-%d"), auto_adjust=False, progress=False)
    spy = _close_series(yf.download("SPY", **kw), "spy_close")
    vix = _close_series(yf.download("^VIX", **kw), "vix_close")
    out = pd.concat([spy, vix], axis=1, join="outer").sort_index()
    out.index.name = "date"
    return out.reset_index()


def _read_csv(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    try:
        return clean_history(pd.read_csv(path))
    except (ValueError, OSError, pd.errors.ParserError):
        return None


def _slice(df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    out = df[(df["date"] >= start) & (df["date"] <= end)].reset_index(drop=True)
    return out


def _result(df: pd.DataFrame, source: str) -> pd.DataFrame:
    df.attrs["source"] = source
    return df


def load_history(start=None, end=None, *, fetch=None, cache_dir=None,
                 snapshot_path=None, use_network=True) -> pd.DataFrame:
    """Load SPY/VIX closes for [start, end] from cache, network or snapshot.

    The source used is stored in ``df.attrs["source"]``.
    """
    start = pd.Timestamp(DEFAULT_START if start is None else start).normalize()
    end = pd.Timestamp.today().normalize() if end is None else pd.Timestamp(end).normalize()
    if start > end:
        raise ValueError(f"start {start:%Y-%m-%d} is after end {end:%Y-%m-%d}")
    fetch = fetch or fetch_yfinance
    cache_file = Path(CACHE_DIR if cache_dir is None else cache_dir) / "spy_vix.csv"
    snap = Path(SNAPSHOT_PATH if snapshot_path is None else snapshot_path)

    cached = _read_csv(cache_file)
    if cached is not None and not cached.empty:
        if (cached["date"].iloc[0] <= start + COVER_TOLERANCE
                and cached["date"].iloc[-1] >= end - COVER_TOLERANCE):
            out = _slice(cached, start, end)
            if not out.empty:
                return _result(out, "cache")

    if use_network:
        try:
            fresh = clean_history(fetch(start, end))
        except Exception:
            fresh = None
        if fresh is not None and not fresh.empty:
            merged = fresh
            if cached is not None and not cached.empty:
                merged = clean_history(pd.concat([cached, fresh], ignore_index=True))
            try:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                merged.to_csv(cache_file, index=False, date_format="%Y-%m-%d")
            except OSError:
                pass
            out = _slice(merged, start, end)
            if not out.empty:
                return _result(out, "network")

    snapshot = _read_csv(snap)
    if snapshot is not None and not snapshot.empty:
        out = _slice(snapshot, start, end)
        if not out.empty:
            return _result(out, "snapshot")

    msg = (f"No SPY/VIX data available for {start:%Y-%m-%d} to {end:%Y-%m-%d}: "
           "the internet download failed or was disabled")
    if snapshot is not None and not snapshot.empty:
        msg += (f", and the bundled snapshot only covers {snapshot['date'].iloc[0]:%Y-%m-%d} "
                f"to {snapshot['date'].iloc[-1]:%Y-%m-%d}.")
    else:
        msg += ", and no snapshot file was found."
    raise DataUnavailableError(msg)
