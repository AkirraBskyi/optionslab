"""v2 stage A: bs.implied_vol (see SPEC.md, section v2)."""
import math

import numpy as np
import pytest

from optionslab import bs


@pytest.mark.parametrize("kind", ["call", "put"])
@pytest.mark.parametrize("K", [85.0, 100.0, 115.0])
@pytest.mark.parametrize("T", [5 / 365, 30 / 365, 1.0])
@pytest.mark.parametrize("sigma", [0.08, 0.2, 0.6, 1.5])
def test_round_trip(kind, K, T, sigma):
    S, r, q = 100.0, 0.04, 0.013
    p = bs.price(S, K, T, r, sigma, kind, q=q)
    lower = max(0.0, (1 if kind == "call" else -1) * (S * math.exp(-q * T) - K * math.exp(-r * T)))
    if p - lower < 1e-6:  # no time value left to invert
        pytest.skip("price indistinguishable from the no-arbitrage bound")
    assert bs.implied_vol(p, S, K, T, r, kind, q=q) == pytest.approx(sigma, rel=1e-4)


def test_returns_python_float():
    p = bs.price(100.0, 100.0, 0.25, 0.04, 0.2, "call")
    assert isinstance(bs.implied_vol(p, 100.0, 100.0, 0.25, 0.04, "call"), float)


@pytest.mark.parametrize("price", [float("nan"), -1.0, 0.0])
def test_bad_price_is_nan(price):
    assert math.isnan(bs.implied_vol(price, 100.0, 100.0, 0.25, 0.04, "call"))


def test_price_at_or_below_intrinsic_is_nan():
    S, K, T, r = 120.0, 100.0, 0.25, 0.04
    lower = S - K * math.exp(-r * T)
    assert math.isnan(bs.implied_vol(lower, S, K, T, r, "call"))
    assert math.isnan(bs.implied_vol(lower - 0.5, S, K, T, r, "call"))


def test_price_at_or_above_upper_bound_is_nan():
    assert math.isnan(bs.implied_vol(100.0, 100.0, 100.0, 0.25, 0.04, "call"))
    assert math.isnan(bs.implied_vol(150.0, 100.0, 100.0, 0.25, 0.04, "put"))


def test_expired_is_nan():
    assert math.isnan(bs.implied_vol(5.0, 100.0, 100.0, 0.0, 0.04, "call"))


def test_vol_outside_search_range_is_nan():
    p = bs.price(100.0, 100.0, 0.25, 0.04, 8.0, "call")  # sigma = 800%
    assert math.isnan(bs.implied_vol(p, 100.0, 100.0, 0.25, 0.04, "call"))


def test_unknown_kind_raises():
    with pytest.raises(ValueError):
        bs.implied_vol(5.0, 100.0, 100.0, 0.25, 0.04, "banana")


def test_no_numpy_warnings():
    with np.errstate(all="raise"):
        bs.implied_vol(1e-9, 100.0, 300.0, 0.01, 0.04, "call")
