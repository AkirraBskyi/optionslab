"""v2 stage E: desk.state.Desk - everything the window does, without the window."""
from datetime import timedelta

import pandas as pd
import pytest

from desk.state import Desk
from optionslab import chain, portfolio as pf
from helpers import ASOF, SPOT, contract_of, make_raw


class Feed:
    """Fake data source: chain, daily closes, a controllable clock."""

    def __init__(self):
        self.spot = SPOT
        self.state = "REGULAR"
        self.now = ASOF
        self.fail = False
        self.calls = 0
        self.closes = pd.Series(dtype=float)

    def chain(self, symbol, max_expiries):
        self.calls += 1
        if self.fail:
            raise ConnectionError("offline")
        if symbol == "NOOPT":
            raise chain.NoOptionsError("no options")
        return make_raw(spot=self.spot, symbol=symbol), self.spot, self.now, self.state

    def history(self, symbol, period):
        return pd.DataFrame({"date": list(self.closes.index), "close": list(self.closes.values)})

    def clock(self):
        return self.now


@pytest.fixture
def feed():
    return Feed()


@pytest.fixture
def desk(feed, tmp_path):
    return Desk(tmp_path / "account.json", chain_fetch=feed.chain, history_fetch=feed.history,
                clock=feed.clock)


def atm_call(desk, symbol="TEST"):
    return contract_of(desk.snapshot(symbol).quotes, "call", 100.0, 30)


def test_starts_with_fresh_account(desk, tmp_path):
    assert desk.account.cash == 100_000.0 and desk.notice is None
    assert not (tmp_path / "account.json").exists()


def test_snapshot_is_cached_until_refresh(desk, feed):
    a = desk.snapshot("test")
    b = desk.snapshot("TEST")
    assert a is b and feed.calls == 1 and a.symbol == "TEST"
    c = desk.snapshot("TEST", refresh=True)
    assert c is not a and feed.calls == 2


def test_snapshot_errors_propagate_and_keep_old_data(desk, feed):
    with pytest.raises(chain.NoOptionsError):
        desk.snapshot("NOOPT")
    old = desk.snapshot("TEST")
    feed.fail = True
    with pytest.raises(chain.ChainUnavailableError):
        desk.snapshot("TEST", refresh=True)
    assert desk.snapshot("TEST") is old  # stale data stays available


def test_open_saves_account(desk, tmp_path):
    c = atm_call(desk)
    pos = desk.open("TEST", [(c.contract, 1)], name="Long call")
    assert pos.name == "Long call" and pos.hedge_shares == 0
    saved = pf.load(tmp_path / "account.json")
    assert saved == desk.account and len(saved.positions) == 1


def test_open_with_immediate_hedge_and_rule(desk):
    c = atm_call(desk)
    pos = desk.open("TEST", [(c.contract, 1)], hedge_now=True,
                    hedge_rule={"type": "band", "band": 10})
    assert pos.hedge_shares == pytest.approx(-100 * c.delta)
    assert pos.hedge_rule == {"type": "band", "band": 10}


def test_state_survives_restart(desk, feed, tmp_path):
    c = atm_call(desk)
    desk.open("TEST", [(c.contract, 2)])
    again = Desk(tmp_path / "account.json", chain_fetch=feed.chain, history_fetch=feed.history,
                 clock=feed.clock)
    assert again.account == desk.account


def test_manual_actions(desk, tmp_path):
    c = atm_call(desk)
    pos = desk.open("TEST", [(c.contract, 1)])
    desk.hedge(pos.id, -25)
    assert pos.hedge_shares == -25
    desk.hedge_neutral(pos.id)
    assert pos.hedge_shares == pytest.approx(-100 * c.delta)
    desk.set_rule(pos.id, {"type": "time", "every_minutes": 15})
    assert pf.load(tmp_path / "account.json").positions[0].hedge_rule == {"type": "time", "every_minutes": 15}
    desk.set_rule(pos.id, None)
    assert pos.hedge_rule is None
    desk.close(pos.id)
    assert pos.status == "closed"
    assert pf.load(tmp_path / "account.json").positions[0].status == "closed"


def test_failed_action_is_not_saved(desk, tmp_path):
    c = atm_call(desk)
    pos = desk.open("TEST", [(c.contract, 1)])
    with pytest.raises(pf.InsufficientFundsError):
        desk.hedge(pos.id, 50_000)
    assert pf.load(tmp_path / "account.json") == desk.account


def test_tick_refreshes_and_auto_hedges_in_regular_hours(desk, feed):
    c = atm_call(desk)
    pos = desk.open("TEST", [(c.contract, 1)], hedge_rule={"type": "band", "band": 5})
    calls = feed.calls
    feed.spot = 104.0
    report = desk.tick()
    assert feed.calls == calls + 1
    assert desk.snapshot("TEST").spot == 104.0
    assert len(report["trades"]) == 1 and report["errors"] == {}
    new_delta = contract_of(desk.snapshot("TEST").quotes, "call", 100.0, 30).delta
    assert pos.hedge_shares == pytest.approx(-100 * new_delta)


@pytest.mark.parametrize("state", ["PRE", "POST", "CLOSED"])
def test_tick_does_not_auto_hedge_outside_regular_hours(desk, feed, state):
    c = atm_call(desk)
    pos = desk.open("TEST", [(c.contract, 1)], hedge_rule={"type": "band", "band": 5})
    feed.state = state
    report = desk.tick()
    assert report["trades"] == [] and pos.hedge_shares == 0


def test_tick_reports_errors_without_raising(desk, feed):
    c = atm_call(desk)
    desk.open("TEST", [(c.contract, 1)])
    feed.fail = True
    report = desk.tick()
    assert "TEST" in report["errors"] and report["trades"] == []


def test_tick_also_refreshes_watched_symbol(desk, feed):
    desk.snapshot("AAA")
    calls = feed.calls
    desk.tick(watch="aaa")
    assert feed.calls == calls + 1


def test_tick_settles_expired_positions(desk, feed):
    c = atm_call(desk)
    pos = desk.open("TEST", [(c.contract, 1)])
    feed.closes = pd.Series({c.expiry: 112.0})
    feed.now = ASOF + timedelta(days=45)
    report = desk.tick()
    assert report["settled"] == [pos.id]
    assert pos.status == "expired" and pos.legs[0].exit_price == pytest.approx(12.0)


def test_marks_and_summary(desk):
    c = atm_call(desk)
    desk.open("TEST", [(c.contract, 1)])
    marks = desk.marks()
    assert len(marks) == 1 and not marks.iloc[0].stale
    s = desk.summary()
    assert s["equity"] == pytest.approx(100_000 + marks.iloc[0].total_pnl)


def test_payoff(desk):
    c = atm_call(desk)
    pos = desk.open("TEST", [(c.contract, 1)])
    out = desk.payoff(pos.id)
    assert set(out) >= {"grid", "expiry", "now", "spot"}
    assert len(out["grid"]) == len(out["expiry"]) == len(out["now"]) > 20
    assert out["grid"][0] < SPOT < out["grid"][-1] and out["spot"] == SPOT


def test_payoff_range_adapts_to_strikes(desk):
    q = desk.snapshot("TEST").quotes
    near = desk.open("TEST", [(contract_of(q, "call", 100.0, 30).contract, 1)])
    wide = desk.open("TEST", [(contract_of(q, "put", 85.0, 30).contract, 1)])
    a, b = desk.payoff(near.id, span=None), desk.payoff(wide.id, span=None)
    assert a["grid"][0] == pytest.approx(90.0) and a["grid"][-1] == pytest.approx(110.0)
    assert b["grid"][0] == pytest.approx(70.0) and b["grid"][-1] == pytest.approx(130.0)


def test_preview_does_not_touch_account(desk):
    c = atm_call(desk)
    out = desk.preview("TEST", [(c.contract, 1), (contract_of(desk.snapshot("TEST").quotes, "put", 100.0, 30).contract, 1)])
    assert desk.account.positions == [] and desk.account.cash == 100_000.0
    assert out["cost"] == pytest.approx(100 * (c.ask + contract_of(desk.snapshot("TEST").quotes, "put", 100.0, 30).ask) + 1.30)
    assert len(out["grid"]) == len(out["expiry"]) == len(out["now"])
    assert set(out) >= {"delta", "gamma", "vega", "theta", "max_loss", "max_profit"}


def test_reset(desk, tmp_path):
    c = atm_call(desk)
    desk.open("TEST", [(c.contract, 1)])
    desk.reset(25_000.0)
    assert desk.account.cash == desk.account.start_cash == 25_000.0
    assert desk.account.positions == [] and desk.account.trades == []
    assert pf.load(tmp_path / "account.json") == desk.account
    with pytest.raises(ValueError):
        desk.reset(0)


def test_corrupted_file_is_backed_up(feed, tmp_path):
    path = tmp_path / "account.json"
    path.write_text("{broken", encoding="utf-8")
    desk = Desk(path, chain_fetch=feed.chain, history_fetch=feed.history, clock=feed.clock)
    assert desk.account.cash == 100_000.0
    assert desk.notice and "account" in desk.notice.lower()
    backups = [f for f in tmp_path.iterdir() if f.name != "account.json"]
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == "{broken"


# ---------- v2.1: data for the hedge chart ----------

def test_position_trades_and_track(feed, tmp_path):
    asked = []

    def track(symbol, since):
        asked.append((symbol, since))
        times = [ASOF - timedelta(days=5), ASOF - timedelta(hours=1), ASOF + timedelta(minutes=5)]
        return pd.DataFrame({"time": times, "price": [90.0, 99.0, 101.0]})

    desk = Desk(tmp_path / "account.json", chain_fetch=feed.chain, history_fetch=feed.history,
                track_fetch=track, clock=feed.clock)
    c = atm_call(desk)
    pos = desk.open("TEST", [(c.contract, 1)], hedge_now=True)
    other = desk.open("TEST", [(c.contract, 1)])
    desk.hedge(pos.id, 10)
    trades = desk.position_trades(pos.id)
    assert [t["instrument"] for t in trades] == ["option", "stock", "stock"]
    assert all(t["position_id"] == pos.id for t in trades) and other.id != pos.id
    out = desk.track(pos.id)
    assert asked == [("TEST", ASOF)]
    assert list(out["price"]) == [99.0, 101.0]      # only from two hours before the open
    desk.track(pos.id)
    assert len(asked) == 1                           # cached for a minute
    feed.now = ASOF + timedelta(minutes=2)
    desk.track(pos.id)
    assert len(asked) == 2


def test_track_failure_gives_empty_frame(feed, tmp_path):
    def broken(symbol, since):
        raise ConnectionError("offline")

    desk = Desk(tmp_path / "account.json", chain_fetch=feed.chain, history_fetch=feed.history,
                track_fetch=broken, clock=feed.clock)
    pos = desk.open("TEST", [(atm_call(desk).contract, 1)])
    out = desk.track(pos.id)
    assert list(out.columns) == ["time", "price"] and len(out) == 0
