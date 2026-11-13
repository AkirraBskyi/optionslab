"""v2 stage D: optionslab.portfolio (see SPEC.md, section v2)."""
import copy
import math
from datetime import timedelta

import numpy as np
import pandas as pd
import pytest

from optionslab import chain, portfolio as pf
from helpers import ASOF, R, SPOT, contract_of, make_raw

FEE = 0.65


def snap_at(spot, sigma=0.25, asof=ASOF):
    q = chain.clean_chain(make_raw(spot=spot, sigma=sigma, asof=ASOF), spot, asof, r=R)
    return chain.ChainSnapshot("TEST", spot, asof, "REGULAR", q)


def call100(quotes, dte=30):
    return contract_of(quotes, "call", 100.0, dte)


def put100(quotes, dte=30):
    return contract_of(quotes, "put", 100.0, dte)


def state(account):
    return copy.deepcopy((account.cash, account.positions, account.trades))


# ---------- opening ----------

def test_new_account_defaults():
    acc = pf.new_account()
    assert acc.start_cash == acc.cash == 100_000.0
    assert acc.positions == [] and acc.trades == []
    assert acc.fees.option_per_contract == FEE


def test_open_long_call_fills_at_ask(quotes):
    acc = pf.new_account()
    c = call100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, 2)], quotes, ASOF)
    assert acc.cash == pytest.approx(100_000 - 2 * 100 * c.ask - 2 * FEE)
    assert pos.status == "open" and pos.symbol == "TEST" and pos in acc.positions
    leg = pos.legs[0]
    assert (leg.contract, leg.kind, leg.strike, leg.qty) == (c.contract, "call", 100.0, 2)
    assert leg.entry_price == pytest.approx(c.ask) and leg.exit_price is None
    assert leg.expiry == c.expiry.isoformat()
    assert pos.option_cash == pytest.approx(-2 * 100 * c.ask)
    assert pos.costs == pytest.approx(2 * FEE)
    assert pos.hedge_shares == 0 and pos.hedge_cash == 0
    assert len(acc.trades) == 1
    t = acc.trades[0]
    assert t["instrument"] == "option" and t["qty"] == 2 and t["position_id"] == pos.id
    assert t["price"] == pytest.approx(c.ask) and t["cost"] == pytest.approx(2 * FEE)


def test_open_short_put_fills_at_bid(quotes):
    acc = pf.new_account()
    p = put100(quotes)
    pos = pf.open_position(acc, "TEST", [(p.contract, -1)], quotes, ASOF)
    assert acc.cash == pytest.approx(100_000 + 100 * p.bid - FEE)
    assert pos.legs[0].entry_price == pytest.approx(p.bid)
    assert pos.option_cash == pytest.approx(100 * p.bid)


def test_open_straddle_is_one_position(quotes):
    acc = pf.new_account()
    c, p = call100(quotes), put100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, 1), (p.contract, 1)], quotes, ASOF,
                           name="Long straddle")
    assert len(acc.positions) == 1 and len(pos.legs) == 2 and len(acc.trades) == 2
    assert pos.name == "Long straddle"
    assert pos.costs == pytest.approx(2 * FEE)


def test_position_ids_are_unique(quotes):
    acc = pf.new_account()
    c = call100(quotes)
    ids = {pf.open_position(acc, "TEST", [(c.contract, 1)], quotes, ASOF).id for _ in range(3)}
    assert len(ids) == 3


@pytest.mark.parametrize("legs", [[], [("C", 0)], [("C", 1), ("C", 1)]])
def test_open_bad_legs_raise_value_error(quotes, legs):
    acc = pf.new_account()
    c = call100(quotes).contract
    legs = [(c, q) for _, q in legs]
    before = state(acc)
    with pytest.raises(ValueError):
        pf.open_position(acc, "TEST", legs, quotes, ASOF)
    assert state(acc) == before


def test_open_unknown_contract(quotes):
    acc = pf.new_account()
    with pytest.raises(pf.QuoteError):
        pf.open_position(acc, "TEST", [("NOPE", 1)], quotes, ASOF)


def test_open_buy_needs_ask_and_sell_needs_bid(quotes):
    acc = pf.new_account()
    c = call100(quotes).contract
    q = quotes.copy()
    q.loc[q.contract == c, "ask"] = np.nan
    with pytest.raises(pf.QuoteError):
        pf.open_position(acc, "TEST", [(c, 1)], q, ASOF)
    q = quotes.copy()
    q.loc[q.contract == c, "bid"] = 0.0
    with pytest.raises(pf.QuoteError):
        pf.open_position(acc, "TEST", [(c, -1)], q, ASOF)
    assert acc.cash == 100_000 and acc.positions == [] and acc.trades == []


def test_failed_second_leg_leaves_account_untouched(quotes):
    acc = pf.new_account()
    before = state(acc)
    with pytest.raises(pf.QuoteError):
        pf.open_position(acc, "TEST", [(call100(quotes).contract, 1), ("NOPE", 1)], quotes, ASOF)
    assert state(acc) == before


def test_open_insufficient_funds(quotes):
    acc = pf.new_account(start_cash=100.0)
    before = state(acc)
    with pytest.raises(pf.InsufficientFundsError):
        pf.open_position(acc, "TEST", [(call100(quotes).contract, 1)], quotes, ASOF)
    assert state(acc) == before


# ---------- hedging ----------

def test_hedge_trade_buy_and_sell(quotes):
    acc = pf.new_account()
    pos = pf.open_position(acc, "TEST", [(call100(quotes).contract, 1)], quotes, ASOF)
    cash0, costs0 = acc.cash, pos.costs
    trade = pf.hedge_trade(acc, pos.id, -50, SPOT, ASOF)
    cost = 50 * (SPOT * 1e-4 + 0.005)
    assert trade["instrument"] == "stock" and trade["qty"] == -50 and trade["reason"] == "manual"
    assert trade["cost"] == pytest.approx(cost)
    assert pos.hedge_shares == -50
    assert pos.hedge_cash == pytest.approx(50 * SPOT)
    assert pos.costs == pytest.approx(costs0 + cost)
    assert acc.cash == pytest.approx(cash0 + 50 * SPOT - cost)
    assert pos.last_hedge_at == ASOF
    pf.hedge_trade(acc, pos.id, 20, 101.0, ASOF)
    assert pos.hedge_shares == -30
    assert pos.hedge_cash == pytest.approx(50 * SPOT - 20 * 101.0)


def test_hedge_trade_insufficient_funds(quotes):
    acc = pf.new_account()
    pos = pf.open_position(acc, "TEST", [(call100(quotes).contract, 1)], quotes, ASOF)
    before = state(acc)
    with pytest.raises(pf.InsufficientFundsError):
        pf.hedge_trade(acc, pos.id, 5000, SPOT, ASOF)
    assert state(acc) == before


def test_hedge_trade_unknown_or_closed_position(quotes):
    acc = pf.new_account()
    with pytest.raises(pf.PortfolioError):
        pf.hedge_trade(acc, 999, 10, SPOT, ASOF)
    pos = pf.open_position(acc, "TEST", [(call100(quotes).contract, 1)], quotes, ASOF)
    pf.close_position(acc, pos.id, quotes, SPOT, ASOF)
    with pytest.raises(pf.PortfolioError):
        pf.hedge_trade(acc, pos.id, 10, SPOT, ASOF)


def test_option_delta_and_hedge_to_neutral(quotes):
    acc = pf.new_account()
    c, p = call100(quotes), contract_of(quotes, "put", 95.0, 30)
    pos = pf.open_position(acc, "TEST", [(c.contract, 2), (p.contract, -1)], quotes, ASOF)
    expected = 2 * 100 * c.delta - 100 * p.delta
    assert pf.option_delta(pos, quotes) == pytest.approx(expected)
    trade = pf.hedge_to_neutral(acc, pos.id, quotes, SPOT, ASOF, reason="rule")
    assert trade["qty"] == pytest.approx(-expected) and trade["reason"] == "rule"
    assert pos.hedge_shares == pytest.approx(-expected)
    assert pf.hedge_to_neutral(acc, pos.id, quotes, SPOT, ASOF) is None
    assert len([t for t in acc.trades if t["instrument"] == "stock"]) == 1


def test_option_delta_nan_raises(quotes):
    acc = pf.new_account()
    c = call100(quotes).contract
    pos = pf.open_position(acc, "TEST", [(c, 1)], quotes, ASOF)
    q = quotes.copy()
    q.loc[q.contract == c, "delta"] = np.nan
    with pytest.raises(pf.QuoteError):
        pf.option_delta(pos, q)


def test_auto_hedge_band_rule(quotes, snapshot):
    acc = pf.new_account()
    c = call100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, 1)], quotes, ASOF,
                           hedge_rule={"type": "band", "band": 10})
    trades = pf.auto_hedge(acc, {"TEST": snapshot}, ASOF)
    assert len(trades) == 1 and trades[0]["reason"] == "rule"
    assert pos.hedge_shares == pytest.approx(-100 * c.delta)
    assert pf.auto_hedge(acc, {"TEST": snapshot}, ASOF + timedelta(hours=1)) == []


def test_auto_hedge_time_rule(quotes, snapshot):
    acc = pf.new_account()
    pos = pf.open_position(acc, "TEST", [(call100(quotes).contract, 1)], quotes, ASOF,
                           hedge_rule={"type": "time", "every_minutes": 30})
    assert pf.auto_hedge(acc, {"TEST": snapshot}, ASOF + timedelta(minutes=10)) == []
    t1 = ASOF + timedelta(minutes=31)
    assert len(pf.auto_hedge(acc, {"TEST": snapshot}, t1)) == 1
    assert pos.last_hedge_at == t1
    assert pf.auto_hedge(acc, {"TEST": snapshot}, t1 + timedelta(minutes=10)) == []


def test_auto_hedge_skips_positions_without_rule_or_snapshot(quotes, snapshot):
    acc = pf.new_account()
    c = call100(quotes).contract
    pf.open_position(acc, "TEST", [(c, 1)], quotes, ASOF)
    pf.open_position(acc, "TEST", [(c, 1)], quotes, ASOF, hedge_rule={"type": "band", "band": 1})
    assert pf.auto_hedge(acc, {}, ASOF) == []
    assert len(pf.auto_hedge(acc, {"TEST": snapshot}, ASOF)) == 1


# ---------- marking and the accounting identity ----------

def check_identity(acc, snaps):
    marks = pf.mark(acc, snaps)
    s = pf.summary(acc, snaps)
    equity = acc.cash
    if len(marks):
        spot = marks["symbol"].map(lambda sym: snaps[sym].spot)
        equity += marks.option_value.sum() + (marks.hedge_shares * spot).sum()
    assert s["equity"] == pytest.approx(equity, abs=1e-6)
    assert s["cash"] == pytest.approx(acc.cash)
    assert s["total_pnl"] == pytest.approx(s["equity"] - acc.start_cash, abs=1e-6)
    open_total = marks.total_pnl.sum() if len(marks) else 0.0
    assert s["total_pnl"] == pytest.approx(open_total + s["realized_pnl"], abs=1e-6)
    return marks, s


def test_mark_right_after_open(quotes, snapshot):
    acc = pf.new_account()
    c = call100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, 1)], quotes, ASOF)
    marks, s = check_identity(acc, {"TEST": snapshot})
    row = marks.iloc[0]
    assert row.position_id == pos.id and row.symbol == "TEST" and not row.stale
    assert row.option_value == pytest.approx(100 * c.mid)
    assert row.option_pnl == pytest.approx(-100 * (c.ask - c.mid))
    assert row.hedge_pnl == 0 and row.costs == pytest.approx(FEE)
    assert row.total_pnl == pytest.approx(row.option_pnl - FEE)
    assert row.delta == pytest.approx(100 * c.delta) == pytest.approx(row.net_delta)
    assert row.gamma == pytest.approx(100 * c.gamma)
    assert row.vega == pytest.approx(100 * c.vega)
    assert row.theta == pytest.approx(100 * c.theta)
    assert s["realized_pnl"] == 0


def test_identity_through_a_position_life(quotes, snapshot):
    acc = pf.new_account()
    c, p = call100(quotes), put100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, -1), (p.contract, -1)], quotes, ASOF)
    pf.hedge_to_neutral(acc, pos.id, quotes, SPOT, ASOF)
    other = pf.open_position(acc, "TEST", [(c.contract, 3)], quotes, ASOF)
    check_identity(acc, {"TEST": snapshot})

    up = snap_at(106.0)
    marks, _ = check_identity(acc, {"TEST": up})
    short = marks[marks.position_id == pos.id].iloc[0]
    assert short.net_delta == pytest.approx(short.delta + short.hedge_shares)
    assert short.hedge_pnl == pytest.approx(pos.hedge_shares * (106.0 - SPOT))
    assert short.option_pnl < 0 < short.hedge_pnl  # short straddle loses, hedge helps

    pf.hedge_to_neutral(acc, pos.id, up.quotes, up.spot, ASOF)
    check_identity(acc, {"TEST": up})
    pf.close_position(acc, pos.id, up.quotes, up.spot, ASOF)
    marks, s = check_identity(acc, {"TEST": up})
    assert list(marks.position_id) == [other.id]
    assert s["realized_pnl"] != 0

    pf.close_position(acc, other.id, up.quotes, up.spot, ASOF)
    marks, s = check_identity(acc, {"TEST": up})
    assert len(marks) == 0
    assert s["equity"] == pytest.approx(acc.cash)
    assert s["realized_pnl"] == pytest.approx(acc.cash - acc.start_cash, abs=1e-6)


def test_mark_without_snapshot_is_stale(quotes):
    acc = pf.new_account()
    pf.open_position(acc, "TEST", [(call100(quotes).contract, 1)], quotes, ASOF)
    row = pf.mark(acc, {}).iloc[0]
    assert row.stale and math.isnan(row.total_pnl) and math.isnan(row.option_value)
    assert math.isnan(pf.summary(acc, {})["equity"])


def test_mark_falls_back_to_last_price(quotes, snapshot):
    acc = pf.new_account()
    c = call100(quotes)
    pf.open_position(acc, "TEST", [(c.contract, 1)], quotes, ASOF)
    q = quotes.copy()
    q.loc[q.contract == c.contract, ["bid", "mid"]] = [0.0, np.nan]
    snap = chain.ChainSnapshot("TEST", SPOT, ASOF, "CLOSED", q)
    row = pf.mark(acc, {"TEST": snap}).iloc[0]
    assert row.stale and row.option_value == pytest.approx(100 * c["last"])


def test_mark_empty_account_has_columns():
    marks = pf.mark(pf.new_account(), {})
    assert len(marks) == 0
    for col in ["position_id", "symbol", "name", "option_value", "option_pnl", "hedge_pnl",
                "hedge_shares", "costs", "total_pnl", "delta", "net_delta", "gamma", "vega",
                "theta", "stale"]:
        assert col in marks.columns


# ---------- closing ----------

def test_close_position(quotes):
    acc = pf.new_account()
    c, p = call100(quotes), put100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, 1), (p.contract, -1)], quotes, ASOF)
    pf.hedge_trade(acc, pos.id, -40, SPOT, ASOF)
    later = ASOF + timedelta(hours=2)
    out = pf.close_position(acc, pos.id, quotes, SPOT, later)
    assert out is pos and pos.status == "closed" and pos.closed_at == later
    assert pos.hedge_shares == 0
    assert pos.legs[0].exit_price == pytest.approx(c.bid)   # long leg sold at bid
    assert pos.legs[1].exit_price == pytest.approx(p.ask)   # short leg bought at ask
    hedge_cost = 2 * 40 * (SPOT * 1e-4 + 0.005)
    expected = 100 * (c.bid - c.ask) + 100 * (p.bid - p.ask) - 4 * FEE - hedge_cost
    assert acc.cash - acc.start_cash == pytest.approx(expected)
    assert acc.trades[-1]["instrument"] == "stock" and acc.trades[-1]["qty"] == 40
    with pytest.raises(pf.PortfolioError):
        pf.close_position(acc, pos.id, quotes, SPOT, later)


def test_close_long_leg_with_zero_bid_is_allowed(quotes):
    acc = pf.new_account()
    c = call100(quotes).contract
    pos = pf.open_position(acc, "TEST", [(c, 1)], quotes, ASOF)
    q = quotes.copy()
    q.loc[q.contract == c, "bid"] = 0.0
    pf.close_position(acc, pos.id, q, SPOT, ASOF)
    assert pos.legs[0].exit_price == 0.0 and pos.status == "closed"


def test_close_with_missing_quote_changes_nothing(quotes):
    acc = pf.new_account()
    c, p = call100(quotes).contract, put100(quotes).contract
    pos = pf.open_position(acc, "TEST", [(c, 1), (p, -1)], quotes, ASOF)
    pf.hedge_trade(acc, pos.id, -40, SPOT, ASOF)
    before = state(acc)
    q = quotes.copy()
    q.loc[q.contract == p, "ask"] = 0.0  # cannot buy back the short leg
    with pytest.raises(pf.QuoteError):
        pf.close_position(acc, pos.id, q, SPOT, ASOF)
    q = quotes.copy()
    q.loc[q.contract == c, "bid"] = np.nan
    with pytest.raises(pf.QuoteError):
        pf.close_position(acc, pos.id, q, SPOT, ASOF)
    assert state(acc) == before


# ---------- expiry ----------

def closes_for(expiry, price):
    return {"TEST": pd.Series({expiry: price})}


def test_settle_expired_long_call(quotes):
    acc = pf.new_account()
    c = call100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, 1)], quotes, ASOF)
    pf.hedge_trade(acc, pos.id, -50, SPOT, ASOF)
    cash0 = acc.cash
    closes = closes_for(c.expiry, 108.0)
    now = ASOF + timedelta(days=40)

    assert pf.settle_expired(acc, closes, c.expiry, now) == []  # expiry day itself: wait
    assert pos.status == "open"

    assert pf.settle_expired(acc, closes, c.expiry + timedelta(days=1), now) == [pos.id]
    assert pos.status == "expired" and pos.closed_at == now
    assert pos.legs[0].exit_price == pytest.approx(8.0)
    assert pos.hedge_shares == 0
    hedge_cost = 50 * (108.0 * 1e-4 + 0.005)
    assert acc.cash == pytest.approx(cash0 + 800.0 - 50 * 108.0 - hedge_cost)
    assert pf.settle_expired(acc, closes, c.expiry + timedelta(days=2), now) == []


def test_settle_short_put_expiring_worthless(quotes):
    acc = pf.new_account()
    p = put100(quotes)
    pos = pf.open_position(acc, "TEST", [(p.contract, -1)], quotes, ASOF)
    cash0 = acc.cash
    pf.settle_expired(acc, closes_for(p.expiry, 103.0), p.expiry + timedelta(days=3), ASOF)
    assert pos.status == "expired" and pos.legs[0].exit_price == 0.0
    assert acc.cash == pytest.approx(cash0)
    s = pf.summary(acc, {})
    assert s["realized_pnl"] == pytest.approx(100 * p.bid - FEE)


def test_settle_waits_when_close_is_missing(quotes):
    acc = pf.new_account()
    c = call100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, 1)], quotes, ASOF)
    before = state(acc)
    other_day = closes_for(c.expiry - timedelta(days=1), 108.0)
    assert pf.settle_expired(acc, other_day, c.expiry + timedelta(days=1), ASOF) == []
    assert pf.settle_expired(acc, {}, c.expiry + timedelta(days=1), ASOF) == []
    assert state(acc) == before and pos.status == "open"


def test_settle_calendar_position_leg_by_leg(quotes):
    acc = pf.new_account()
    near, far = call100(quotes, 30), call100(quotes, 60)
    pos = pf.open_position(acc, "TEST", [(near.contract, -1), (far.contract, 1)], quotes, ASOF)
    pf.hedge_trade(acc, pos.id, 10, SPOT, ASOF)
    done = pf.settle_expired(acc, closes_for(near.expiry, 95.0), near.expiry + timedelta(days=1), ASOF)
    assert done == [] and pos.status == "open"
    assert pos.legs[0].exit_price == 0.0 and pos.legs[1].exit_price is None
    assert pos.hedge_shares == 10
    assert pf.option_delta(pos, quotes) == pytest.approx(100 * far.delta)  # open legs only


# ---------- payoff ----------

def test_payoff_at_expiry_long_call(quotes):
    acc = pf.new_account()
    c = call100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, 1)], quotes, ASOF)
    grid = np.array([90.0, 100.0, 110.0])
    pnl = pf.payoff_curve(pos, grid)
    assert np.allclose(pnl, 100 * (np.maximum(grid - 100, 0) - c.ask) - FEE)


def test_payoff_at_expiry_straddle_is_v_shaped(quotes):
    acc = pf.new_account()
    pos = pf.open_position(acc, "TEST", [(call100(quotes).contract, 1), (put100(quotes).contract, 1)],
                           quotes, ASOF)
    grid = np.linspace(80, 120, 41)
    pnl = pf.payoff_curve(pos, grid)
    assert grid[np.argmin(pnl)] == pytest.approx(100.0)
    assert pnl[0] > 0 and pnl[-1] > 0 and pnl.min() < 0


def test_payoff_hedge_toggle(quotes):
    acc = pf.new_account()
    pos = pf.open_position(acc, "TEST", [(call100(quotes).contract, 1)], quotes, ASOF)
    pf.hedge_trade(acc, pos.id, -50, SPOT, ASOF)
    grid = np.array([90.0, 110.0])
    with_hedge = pf.payoff_curve(pos, grid, include_hedge=True)
    without = pf.payoff_curve(pos, grid, include_hedge=False)
    assert np.allclose(with_hedge - without, -50 * (grid - SPOT))


def test_payoff_now_matches_mark_at_current_spot(quotes, snapshot):
    acc = pf.new_account()
    pos = pf.open_position(acc, "TEST", [(call100(quotes).contract, 1), (put100(quotes, 60).contract, -2)],
                           quotes, ASOF)
    pf.hedge_to_neutral(acc, pos.id, quotes, SPOT, ASOF)
    total = pf.mark(acc, {"TEST": snapshot}).iloc[0].total_pnl
    pnl = pf.payoff_curve(pos, np.array([SPOT]), quotes=quotes, at="now", now=ASOF, r=R)
    assert pnl[0] == pytest.approx(total, abs=1e-3)


def test_payoff_now_is_smooth_and_above_expiry_for_long_option(quotes):
    acc = pf.new_account()
    pos = pf.open_position(acc, "TEST", [(call100(quotes).contract, 1)], quotes, ASOF)
    grid = np.linspace(90, 110, 21)
    now = pf.payoff_curve(pos, grid, quotes=quotes, at="now", now=ASOF, r=R)
    expiry = pf.payoff_curve(pos, grid)
    assert np.all(now >= expiry - 1e-9)


def test_payoff_bad_mode(quotes):
    acc = pf.new_account()
    pos = pf.open_position(acc, "TEST", [(call100(quotes).contract, 1)], quotes, ASOF)
    with pytest.raises(ValueError):
        pf.payoff_curve(pos, np.array([100.0]), at="banana")


# ---------- persistence ----------

def test_save_load_round_trip(quotes, tmp_path):
    acc = pf.new_account(start_cash=50_000.0)
    c, p = call100(quotes), put100(quotes)
    pos = pf.open_position(acc, "TEST", [(c.contract, 1), (p.contract, -1)], quotes, ASOF,
                           name="Risk reversal", hedge_rule={"type": "band", "band": 5})
    pf.hedge_to_neutral(acc, pos.id, quotes, SPOT, ASOF)
    done = pf.open_position(acc, "TEST", [(c.contract, 1)], quotes, ASOF)
    pf.close_position(acc, done.id, quotes, SPOT, ASOF + timedelta(minutes=5))
    path = tmp_path / "account.json"
    pf.save(acc, path)
    loaded = pf.load(path)
    assert loaded == acc
    assert loaded.positions[0].last_hedge_at == ASOF
    assert [f.name for f in tmp_path.iterdir()] == ["account.json"]  # no temp files left
    new = pf.open_position(loaded, "TEST", [(c.contract, 1)], quotes, ASOF)
    assert new.id not in {pos.id, done.id}


def test_load_corrupted_file(tmp_path):
    path = tmp_path / "account.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(pf.AccountFileError):
        pf.load(path)
    path.write_text('{"cash": 5}', encoding="utf-8")
    with pytest.raises(pf.AccountFileError):
        pf.load(path)


def test_load_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        pf.load(tmp_path / "nope.json")


def test_error_hierarchy():
    for err in (pf.QuoteError, pf.InsufficientFundsError, pf.AccountFileError):
        assert issubclass(err, pf.PortfolioError)
