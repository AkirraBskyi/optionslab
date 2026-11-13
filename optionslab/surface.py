"""Volatility surface and heat-map grids from a cleaned chain (v2 stage C).

Pure functions over the DataFrame returned by `chain.clean_chain`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

_METRICS = ("volume", "open_interest", "spread_pct")
_KINDS = ("call", "put", "both")


def otm_quotes(quotes: pd.DataFrame, spot: float) -> pd.DataFrame:
    """Puts below spot and calls at/above spot, with a finite implied vol."""
    otm = ((quotes["kind"] == "put") & (quotes["strike"] < spot)) | \
          ((quotes["kind"] == "call") & (quotes["strike"] >= spot))
    return quotes[otm & np.isfinite(quotes["iv"])]


def _grid(df: pd.DataFrame, axes: pd.DataFrame, value: str, agg):
    strikes = np.array(sorted(axes["strike"].unique()), dtype=float)
    expiries = sorted(axes["expiry"].unique())
    z = np.full((len(expiries), len(strikes)), np.nan)
    if len(df) and len(strikes):
        piv = df.pivot_table(index="expiry", columns="strike", values=value, aggfunc=agg)
        piv = piv.reindex(index=expiries, columns=strikes)
        z = piv.to_numpy(dtype=float)
    return strikes, expiries, z


def iv_grid(quotes: pd.DataFrame, spot: float, moneyness=(0.8, 1.2)):
    """Implied vol on (expiry x strike) from OTM options; NaN where missing."""
    lo, hi = moneyness
    tol = 1e-9
    m = quotes["strike"] / spot
    inside = quotes[(m >= lo - tol) & (m <= hi + tol)]
    return _grid(otm_quotes(inside, spot), inside, "iv", "mean")


def heat_grid(quotes: pd.DataFrame, metric: str, kind: str):
    """Grid of volume / open interest / spread for calls, puts or both."""
    if metric not in _METRICS:
        raise ValueError(f"Unknown metric {metric!r}; expected one of {_METRICS}.")
    if kind not in _KINDS:
        raise ValueError(f"Unknown kind {kind!r}; expected one of {_KINDS}.")
    sel = quotes if kind == "both" else quotes[quotes["kind"] == kind]
    if metric == "spread_pct":
        agg = "mean"  # mean skips NaN
    else:
        agg = "sum"
    strikes, expiries, z = _grid(sel, quotes, metric, agg)
    return strikes, expiries, z


def smile(quotes: pd.DataFrame, spot: float, expiry) -> pd.DataFrame:
    """OTM implied vol by strike for one expiry."""
    otm = otm_quotes(quotes, spot)
    otm = otm[otm["expiry"] == expiry].sort_values("strike")
    return otm[["strike", "iv"]].reset_index(drop=True)


def term_structure(quotes: pd.DataFrame, spot: float) -> pd.DataFrame:
    """IV of the OTM strike closest to spot for each expiry."""
    otm = otm_quotes(quotes, spot)
    rows = []
    for expiry, g in otm.groupby("expiry", sort=True):
        best = g.iloc[(g["strike"] - spot).abs().argmin()]
        rows.append(dict(expiry=expiry, dte=int(best["dte"]), iv=float(best["iv"])))
    return pd.DataFrame(rows, columns=["expiry", "dte", "iv"])
