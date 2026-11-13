"""v2 stage E: table rows for the window and a smoke test of the Dash app. No network."""
import json

import pandas as pd
import pytest

from desk import views
from desk.app import build_app
from desk.state import Desk
from helpers import ASOF, SPOT, contract_of, make_raw


def fake_chain(symbol, max_expiries):
    return make_raw(symbol=symbol), SPOT, ASOF, "REGULAR"


def fake_history(symbol, period):
    return pd.DataFrame({"date": [ASOF.date()], "close": [SPOT]})


@pytest.fixture
def desk(tmp_path):
    return Desk(tmp_path / "account.json", chain_fetch=fake_chain, history_fetch=fake_history,
                clock=lambda: ASOF)


def test_chain_rows_one_row_per_strike(desk):
    snap = desk.snapshot("TEST")
    expiry = sorted(snap.quotes.expiry.unique())[0]
    rows = views.chain_rows(snap, expiry, window=0.11)
    assert [r["strike"] for r in rows] == [90.0, 95.0, 100.0, 105.0, 110.0]
    row = rows[2]
    call, put = contract_of(snap.quotes, "call", 100.0, 30), contract_of(snap.quotes, "put", 100.0, 30)
    assert row["c_bid"] == pytest.approx(call.bid, abs=0.01) and row["p_ask"] == pytest.approx(put.ask, abs=0.01)
    assert row["c_contract"] == call.contract and row["p_contract"] == put.contract
    assert row["c_iv"] == pytest.approx(25.0, abs=0.1)  # percent
    assert row["atm"] is True and rows[0]["atm"] is False
    json.dumps(rows)  # must be serializable for the browser


def test_leg_rows(desk):
    snap = desk.snapshot("TEST")
    c = contract_of(snap.quotes, "call", 100.0, 30)
    rows = views.leg_rows(snap, [(c.contract, -2), ("MISSING", 1)])
    assert len(rows) == 1 and rows[0]["contract"] == c.contract
    assert rows[0]["side"] == "Sell" and rows[0]["qty"] == 2 and rows[0]["kind"] == "call"
    assert views.legs_from_rows(rows) == [(c.contract, -2)]
    json.dumps(rows)


def test_legs_from_rows_ignores_bad_quantities():
    rows = [dict(contract="A", side="Buy", qty="3"), dict(contract="B", side="Sell", qty=0),
            dict(contract="C", side="Buy", qty="x"), dict(contract="D", side="Sell", qty=1.0)]
    assert views.legs_from_rows(rows) == [("A", 3), ("D", -1)]


def test_position_and_trade_rows(desk):
    snap = desk.snapshot("TEST")
    c = contract_of(snap.quotes, "call", 100.0, 30)
    pos = desk.open("TEST", [(c.contract, 1)], name="Long call", hedge_now=True,
                    hedge_rule={"type": "band", "band": 10})
    rows = views.position_rows(desk)
    assert len(rows) == 1 and rows[0]["id"] == pos.id and rows[0]["name"] == "Long call"
    assert rows[0]["net_delta"] == pytest.approx(0.0, abs=0.01)
    assert rows[0]["rule"] == "Delta band ±10"
    assert rows[0]["total_pnl"] == pytest.approx(desk.marks().iloc[0].total_pnl, abs=0.01)
    trades = views.trade_rows(desk)
    assert len(trades) == 2 and trades[0]["instrument"] == "stock"  # newest first
    desk.close(pos.id)
    assert views.position_rows(desk) == []
    closed = views.closed_rows(desk)
    assert len(closed) == 1 and closed[0]["status"] == "closed"
    json.dumps(rows + trades + closed)


def test_rule_text():
    assert views.rule_text(None) == "Manual"
    assert views.rule_text({"type": "time", "every_minutes": 30}) == "Every 30 min"


def test_app_serves_layout(desk):
    app = build_app(desk)
    client = app.server.test_client()
    assert client.get("/").status_code == 200
    layout = client.get("/_dash-layout")
    assert layout.status_code == 200
    text = layout.get_data(as_text=True)
    for component_id in ["ticker", "price-fig", "chain-table", "surface-fig", "heat-fig",
                         "legs-table", "payoff-fig", "positions-table", "trades-table"]:
        assert f'"{component_id}"' in text, component_id
    assert client.get("/_dash-dependencies").status_code == 200
