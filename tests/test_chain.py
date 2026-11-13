"""v2 stage B: optionslab.chain (see SPEC.md, section v2). No network."""
from datetime import timedelta

import numpy as np
import pandas as pd
import pytest

from optionslab import bs, chain
from helpers import ASOF, R, SPOT, contract_of, make_raw

NEW_COLS = ["mid", "spread_pct", "dte", "T", "iv", "delta", "gamma", "vega", "theta"]


def test_clean_adds_columns_and_keeps_rows(raw, quotes):
    assert len(quotes) == len(raw)
    for col in list(raw.columns) + NEW_COLS:
        assert col in quotes.columns


def test_mid_spread_dte(quotes):
    row = contract_of(quotes, "call", 100.0, 30)
    assert row.mid == pytest.approx((row.bid + row.ask) / 2)
    assert row.spread_pct == pytest.approx(0.04, rel=1e-3)
    assert row["T"] == pytest.approx(30 / 365)


def test_iv_recovered_from_mid(quotes):
    liquid = quotes[(quotes.strike >= 90) & (quotes.strike <= 110)]
    assert np.allclose(liquid.iv, 0.25, rtol=1e-3)


def test_greeks_match_bs(quotes):
    row = contract_of(quotes, "put", 95.0, 30)
    args = (SPOT, 95.0, 30 / 365, R, row.iv, "put")
    assert row.delta == pytest.approx(float(bs.delta(*args)), abs=1e-9)
    assert row.gamma == pytest.approx(float(bs.gamma(*args)), abs=1e-9)
    assert row.vega == pytest.approx(float(bs.vega(*args)), abs=1e-9)
    assert row.theta == pytest.approx(float(bs.theta(*args)), abs=1e-9)
    assert -1 < row.delta < 0


def test_sorted(quotes):
    key = quotes[["expiry", "strike", "kind"]].apply(tuple, axis=1).tolist()
    assert key == sorted(key)
    assert quotes.index.tolist() == list(range(len(quotes)))


def test_zero_bid_gives_nan_mid_and_iv(raw):
    raw.loc[0, "bid"] = 0.0
    q = chain.clean_chain(raw, SPOT, ASOF, r=R)
    row = q[q.contract == raw.loc[0, "contract"]].iloc[0]
    assert np.isnan(row.mid) and np.isnan(row.iv) and np.isnan(row.delta)
    assert np.isnan(row.spread_pct)


def test_crossed_quote_gives_nan_mid(raw):
    raw.loc[3, "ask"] = raw.loc[3, "bid"] * 0.5
    q = chain.clean_chain(raw, SPOT, ASOF, r=R)
    assert np.isnan(q[q.contract == raw.loc[3, "contract"]].iloc[0].mid)


def test_nan_volume_becomes_zero(raw):
    raw.loc[1, "volume"] = np.nan
    raw.loc[2, "open_interest"] = np.nan
    q = chain.clean_chain(raw, SPOT, ASOF, r=R)
    assert q.volume.notna().all() and q.open_interest.notna().all()
    assert q[q.contract == raw.loc[1, "contract"]].iloc[0].volume == 0


def test_drops_expired_and_bad_strikes(raw):
    raw.loc[0, "expiry"] = ASOF.date() - timedelta(days=1)
    raw.loc[1, "strike"] = 0.0
    q = chain.clean_chain(raw, SPOT, ASOF, r=R)
    assert len(q) == len(raw) - 2


def test_same_day_expiry_is_kept_with_positive_T():
    q = chain.clean_chain(make_raw(dtes=(0, 30)), SPOT, ASOF, r=R)
    today = q[q.dte == 0]
    assert len(today) > 0
    assert np.allclose(today["T"], 0.5 / 365)


def test_clean_does_not_mutate_input(raw):
    before = raw.copy()
    chain.clean_chain(raw, SPOT, ASOF, r=R)
    pd.testing.assert_frame_equal(raw, before)


def test_empty_raw_gives_empty_frame_with_columns(raw):
    q = chain.clean_chain(raw.iloc[0:0], SPOT, ASOF, r=R)
    assert len(q) == 0
    for col in NEW_COLS:
        assert col in q.columns


# ---------- load_chain ----------

def test_load_chain_uses_fetch(raw):
    calls = []

    def fetch(symbol, max_expiries):
        calls.append((symbol, max_expiries))
        return raw, SPOT, ASOF, "REGULAR"

    snap = chain.load_chain("test", max_expiries=5, fetch=fetch, r=R)
    assert calls == [("TEST", 5)]  # symbol is upper-cased and stripped
    assert isinstance(snap, chain.ChainSnapshot)
    assert snap.symbol == "TEST" and snap.spot == SPOT and snap.asof == ASOF
    assert snap.market_state == "REGULAR"
    assert "iv" in snap.quotes.columns and len(snap.quotes) == len(raw)


def test_load_chain_no_options(raw):
    with pytest.raises(chain.NoOptionsError):
        chain.load_chain("XYZ", fetch=lambda s, n: (raw.iloc[0:0], 10.0, ASOF, "CLOSED"))


def test_load_chain_network_error_is_wrapped():
    def boom(symbol, max_expiries):
        raise ConnectionError("no route to host")

    with pytest.raises(chain.ChainUnavailableError) as err:
        chain.load_chain("SPY", fetch=boom)
    assert "SPY" in str(err.value)


def test_load_chain_passes_through_no_options_from_fetch():
    def fetch(symbol, max_expiries):
        raise chain.NoOptionsError("nothing listed")

    with pytest.raises(chain.NoOptionsError):
        chain.load_chain("SPY", fetch=fetch)


def test_load_chain_blank_symbol():
    with pytest.raises(ValueError):
        chain.load_chain("   ", fetch=lambda s, n: None)


def test_errors_share_base_class():
    assert issubclass(chain.ChainUnavailableError, chain.ChainError)
    assert issubclass(chain.NoOptionsError, chain.ChainError)


# ---------- search_tickers ----------

FAKE_HITS = [
    dict(symbol="PLTR", shortname="Palantir Technologies Inc.", quoteType="EQUITY"),
    dict(symbol="SPLTR=F", shortname="Palantir future", quoteType="FUTURE"),
    dict(symbol="SPY", longname="SPDR S&P 500 ETF", quoteType="ETF"),
    dict(symbol="EURUSD=X", shortname="EUR/USD", quoteType="CURRENCY"),
]


def test_search_filters_to_stocks_and_etfs():
    hits = chain.search_tickers("p", fetch=lambda q: FAKE_HITS)
    assert hits == [
        dict(symbol="PLTR", name="Palantir Technologies Inc.", type="EQUITY"),
        dict(symbol="SPY", name="SPDR S&P 500 ETF", type="ETF"),
    ]


def test_search_limit():
    many = [dict(symbol=f"A{i}", shortname="x", quoteType="EQUITY") for i in range(20)]
    assert len(chain.search_tickers("a", fetch=lambda q: many, limit=3)) == 3


def test_search_blank_query_does_not_fetch():
    def fetch(q):
        raise AssertionError("must not be called")

    assert chain.search_tickers("  ", fetch=fetch) == []


def test_search_network_error_gives_empty_list():
    def boom(q):
        raise ConnectionError("offline")

    assert chain.search_tickers("spy", fetch=boom) == []


# ---------- pick_expiries ----------

def test_pick_expiries_short_list_is_untouched():
    assert chain.pick_expiries(["a", "b", "c"], 12) == ["a", "b", "c"]


def test_pick_expiries_spreads_over_the_whole_list():
    dates = [f"d{i:02d}" for i in range(30)]
    picked = chain.pick_expiries(dates, 12)
    assert len(picked) == 12 and picked == sorted(picked)
    assert picked[:4] == dates[:4] and picked[-1] == dates[-1]
    assert len(set(picked)) == 12


def test_pick_expiries_small_n():
    dates = [f"d{i:02d}" for i in range(30)]
    assert chain.pick_expiries(dates, 2) == dates[:2]
    assert chain.pick_expiries(dates, 0) == []
