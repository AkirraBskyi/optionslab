"""v2 stage E: desk.strategies - strategy templates turned into option legs."""
import pytest

from desk import strategies as st
from helpers import SPOT, contract_of


def expiry_of(quotes, dte=30):
    return quotes[quotes.dte == dte].expiry.iloc[0]


def names(quotes, *specs):
    return [(contract_of(quotes, kind, strike, 30).contract, qty) for kind, strike, qty in specs]


def test_templates_are_listed():
    assert set(st.TEMPLATES) == {"call", "put", "straddle", "strangle", "call_spread", "put_spread"}
    assert all(isinstance(label, str) and label for label in st.TEMPLATES.values())


@pytest.mark.parametrize("template,side,expected", [
    ("call", "long", [("call", 100.0, 1)]),
    ("call", "short", [("call", 100.0, -1)]),
    ("put", "long", [("put", 100.0, 1)]),
    ("straddle", "long", [("call", 100.0, 1), ("put", 100.0, 1)]),
    ("straddle", "short", [("call", 100.0, -1), ("put", 100.0, -1)]),
    ("strangle", "long", [("call", 105.0, 1), ("put", 95.0, 1)]),
    ("call_spread", "long", [("call", 100.0, 1), ("call", 105.0, -1)]),
    ("call_spread", "short", [("call", 100.0, -1), ("call", 105.0, 1)]),
    ("put_spread", "long", [("put", 100.0, 1), ("put", 95.0, -1)]),
])
def test_build_legs(quotes, template, side, expected):
    legs = st.build_legs(template, quotes, SPOT, expiry_of(quotes), side=side)
    assert sorted(legs) == sorted(names(quotes, *expected))


def test_quantity_and_width(quotes):
    legs = st.build_legs("strangle", quotes, SPOT, expiry_of(quotes), side="short", qty=3, width=0.10)
    assert sorted(legs) == sorted(names(quotes, ("call", 110.0, -3), ("put", 90.0, -3)))


def test_atm_is_nearest_strike(quotes):
    legs = st.build_legs("call", quotes, 103.4, expiry_of(quotes))
    assert legs == names(quotes, ("call", 105.0, 1))


def test_explicit_strike(quotes):
    legs = st.build_legs("put", quotes, SPOT, expiry_of(quotes), strike=90.0)
    assert legs == names(quotes, ("put", 90.0, 1))


def test_width_beyond_listed_strikes_uses_the_last_one(quotes):
    legs = st.build_legs("call_spread", quotes, SPOT, expiry_of(quotes), width=0.50)
    assert sorted(legs) == sorted(names(quotes, ("call", 100.0, 1), ("call", 115.0, -1)))


@pytest.mark.parametrize("kwargs", [
    dict(template="banana"), dict(side="sideways"), dict(qty=0), dict(qty=-2),
])
def test_bad_arguments(quotes, kwargs):
    args = dict(template="call", side="long", qty=1)
    args.update(kwargs)
    with pytest.raises(ValueError):
        st.build_legs(args.pop("template"), quotes, SPOT, expiry_of(quotes), **args)


def test_unknown_expiry(quotes):
    from datetime import date
    with pytest.raises(ValueError):
        st.build_legs("call", quotes, SPOT, date(2031, 1, 1))


def test_spread_needs_two_different_strikes(quotes):
    one_strike = quotes[quotes.strike == 100.0]
    with pytest.raises(ValueError):
        st.build_legs("call_spread", one_strike, SPOT, expiry_of(quotes))


def test_describe(quotes):
    legs = st.build_legs("straddle", quotes, SPOT, expiry_of(quotes), side="short")
    text = st.describe("straddle", "short")
    assert text == "Short straddle"
    assert st.describe("call_spread", "long") == "Long call spread"
