"""Shared fixtures for v2 tests."""
import pytest

from helpers import ASOF, R, SPOT, make_raw


@pytest.fixture
def raw():
    return make_raw()


@pytest.fixture
def quotes(raw):
    from optionslab import chain
    return chain.clean_chain(raw, SPOT, ASOF, r=R, q=0.0)


@pytest.fixture
def snapshot(quotes):
    from optionslab import chain
    return chain.ChainSnapshot(symbol="TEST", spot=SPOT, asof=ASOF,
                               market_state="REGULAR", quotes=quotes)
