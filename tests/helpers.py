"""Helpers for v2 tests: a synthetic option chain with known volatility."""
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from optionslab import bs

ASOF = datetime(2026, 11, 13, 15, 0, tzinfo=timezone.utc)
SPOT = 100.0
R = 0.04


def make_raw(spot=SPOT, sigma=0.25, strikes=(85, 90, 95, 100, 105, 110, 115),
             dtes=(30, 60, 90), asof=ASOF, symbol="TEST", skew=0.0):
    """Raw chain rows priced by Black-Scholes; bid/ask are mid -/+ 2%.

    skew > 0 makes implied vol rise for lower strikes: sigma + skew * (1 - K/spot).
    """
    rows = []
    for dte in dtes:
        expiry = asof.date() + timedelta(days=dte)
        for k in strikes:
            vol = sigma + skew * (1 - k / spot)
            for kind in ("call", "put"):
                mid = float(bs.price(spot, float(k), dte / 365, R, vol, kind))
                rows.append(dict(
                    contract=f"{symbol}{expiry:%y%m%d}{kind[0].upper()}{int(k * 1000):08d}",
                    kind=kind, expiry=expiry, strike=float(k),
                    bid=mid * 0.98, ask=mid * 1.02, last=mid,
                    volume=10.0 * k, open_interest=100.0 + dte, iv_yahoo=vol))
    return pd.DataFrame(rows)


def contract_of(quotes, kind, strike, dte):
    q = quotes[(quotes.kind == kind) & (quotes.strike == strike) & (quotes.dte == dte)]
    assert len(q) == 1, (kind, strike, dte)
    return q.iloc[0]
