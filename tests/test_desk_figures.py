"""v2 stage E: desk.figures - Plotly figures built from plain data."""
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from desk import figures as fg
from optionslab import surface
from helpers import ASOF, SPOT


def test_fill_gaps_interpolates_inside_rows_only():
    z = np.array([[np.nan, 1.0, np.nan, 3.0, np.nan],
                  [np.nan, np.nan, np.nan, np.nan, np.nan]])
    out = fg.fill_gaps(z)
    assert np.allclose(out[0, 1:4], [1.0, 2.0, 3.0])
    assert np.isnan(out[0, 0]) and np.isnan(out[0, 4]) and np.isnan(out[1]).all()
    assert np.isnan(z[0, 2])  # input untouched


def test_despike_removes_needles_only():
    row = np.array([0.30, 0.28, 0.26, 0.60, 0.22, 0.20, 0.19, np.nan, 0.18])
    out = fg.despike(np.array([row, row * 0 + 0.2]))
    assert np.isnan(out[0, 3]) and np.isnan(out[0, 7])
    keep = [0, 1, 2, 4, 5, 6, 8]
    assert np.allclose(out[0, keep], row[keep])   # a smooth skew is left alone
    assert np.allclose(out[1][np.isfinite(row)], 0.2)
    assert row[3] == 0.60                          # input untouched


def test_breakevens():
    grid = np.array([90.0, 100.0, 110.0, 120.0])
    assert fg.breakevens(grid, np.array([-10.0, 10.0, 10.0, -30.0])) == pytest.approx([95.0, 112.5])
    assert fg.breakevens(grid, np.array([1.0, 2.0, 3.0, 4.0])) == []


def test_surface_figure(quotes):
    strikes, expiries, z = surface.iv_grid(quotes, SPOT)
    fig = fg.surface_figure(strikes, expiries, z, SPOT, ASOF.date())
    surf = fig.data[0]
    assert surf.type == "surface"
    assert list(surf.x) == list(strikes)
    assert list(surf.y) == [30, 60, 90]                    # days to expiry
    assert np.allclose(np.asarray(surf.z), z * 100)        # shown in percent
    assert fig.layout.scene.xaxis.title.text and fig.layout.scene.zaxis.title.text
    assert fig.layout.uirevision  # keeps the camera when data refreshes


def test_surface_figure_empty():
    fig = fg.surface_figure(np.array([]), [], np.zeros((0, 0)), SPOT, ASOF.date())
    assert len(fig.data) == 0 and fig.layout.annotations


def test_smile_figure(quotes):
    expiries = sorted(quotes.expiry.unique())
    smiles = {e: surface.smile(quotes, SPOT, e) for e in expiries[:2]}
    fig = fg.smile_figure(smiles, SPOT, ASOF.date())
    assert len(fig.data) == 2 and all(t.type == "scatter" for t in fig.data)
    assert list(fig.data[0].x) == list(smiles[expiries[0]].strike)
    assert "30d" in fig.data[0].name


def test_term_figure(quotes):
    fig = fg.term_figure(surface.term_structure(quotes, SPOT))
    assert list(fig.data[0].x) == [30, 60, 90]
    assert np.allclose(fig.data[0].y, 25.0, rtol=1e-3)


@pytest.mark.parametrize("metric", ["volume", "open_interest", "spread_pct"])
def test_heat_figure(quotes, metric):
    strikes, expiries, z = surface.heat_grid(quotes, metric, "both")
    fig = fg.heat_figure(strikes, expiries, z, metric, SPOT, ASOF.date())
    assert fig.data[0].type == "heatmap"
    assert np.asarray(fig.data[0].z).shape == z.shape
    assert len(fig.data[0].y) == 3


def test_payoff_figure():
    grid = np.linspace(80, 120, 41)
    expiry = np.abs(grid - 100) * 100 - 500
    now = expiry + 150
    fig = fg.payoff_figure(grid, expiry, now, SPOT)
    names = [t.name for t in fig.data if t.showlegend is not False]  # shaded zones have no legend entry
    assert names == ["At expiry", "Today"]
    assert list(fig.data[0].y) == list(expiry)
    marked = sorted(shape.x0 for shape in fig.layout.shapes if shape.x0 == shape.x1)
    assert marked == pytest.approx([95.0, 100.0, 105.0])  # two breakevens and the spot
    labels = [a.text for a in fig.layout.annotations]
    assert labels == ["breakeven 95.00", "breakeven 105.00", "now 100.00"]


def test_price_figure_candles_and_line():
    days = [date(2026, 11, 2) + timedelta(days=i) for i in range(5)]
    ohlc = pd.DataFrame({"date": days, "open": 100.0, "high": 102.0, "low": 99.0,
                         "close": [100, 101, 102, 101, 103.0], "volume": 1e6})
    assert fg.price_figure(ohlc, "TEST").data[0].type == "candlestick"
    assert fg.price_figure(ohlc[["date", "close"]], "TEST").data[0].type == "scatter"
    assert fg.price_figure(ohlc.iloc[0:0], "TEST").layout.annotations


def test_all_figures_share_the_dark_theme(quotes):
    fig = fg.term_figure(surface.term_structure(quotes, SPOT))
    assert fig.layout.paper_bgcolor == fg.BG and fig.layout.font.color == fg.TEXT


# ---------- v2.1: more detail on the charts ----------

def test_payoff_figure_marks_strikes_and_zones():
    grid = np.linspace(80, 120, 41)
    expiry = np.abs(grid - 100) * 100 - 500
    fig = fg.payoff_figure(grid, expiry, expiry + 150, SPOT, strikes=[100.0, 300.0])
    assert [t.name for t in fig.data if t.showlegend is not False] == ["At expiry", "Today"]
    zones = [t for t in fig.data if t.showlegend is False]
    assert len(zones) == 2 and all(t.fill == "tozeroy" for t in zones)
    assert max(zones[0].y) > 0 and min(zones[0].y) == 0      # profit zone
    assert min(zones[1].y) < 0 and max(zones[1].y) == 0      # loss zone
    labels = [a.text for a in fig.layout.annotations]
    assert "strike 100" in labels and not any("300" in t for t in labels)  # off-chart strikes are skipped


def test_price_figure_adds_moving_average_when_enough_history():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(30)]
    ohlc = pd.DataFrame({"date": days, "open": 100.0, "high": 102.0, "low": 99.0,
                         "close": np.linspace(100, 129, 30), "volume": 1e6})
    fig = fg.price_figure(ohlc, "TEST")
    assert [t.type for t in fig.data] == ["candlestick", "scatter"]
    ma = fig.data[1]
    assert ma.name == "20-day average" and ma.y[-1] == pytest.approx(np.mean(np.linspace(100, 129, 30)[-20:]))
    assert len(fg.price_figure(ohlc.iloc[:10], "TEST").data) == 1


def _trades():
    t0 = ASOF
    mk = lambda minutes, instrument, qty, price, reason: {
        "time": (t0 + timedelta(minutes=minutes)).isoformat(), "position_id": 1, "symbol": "TEST",
        "instrument": instrument, "contract": "C", "qty": qty, "price": price, "cost": 0.5, "reason": reason}
    return [mk(0, "option", 1, 3.2, "open"), mk(0, "stock", -52.0, 100.0, "open"),
            mk(30, "stock", -8.0, 102.0, "band"), mk(60, "stock", 15.0, 99.0, "manual")]


def test_hedge_figure_marks_every_stock_trade():
    track = pd.DataFrame({"time": [ASOF + timedelta(minutes=m) for m in range(0, 90, 10)],
                          "price": np.linspace(100, 101, 9)})
    fig = fg.hedge_figure(track, _trades(), strikes=[100.0, 250.0])
    by_name = {t.name: t for t in fig.data}
    assert {"Price", "Bought shares", "Sold shares", "Shares held"} <= set(by_name)
    assert list(by_name["Sold shares"].y) == [100.0, 102.0] and list(by_name["Bought shares"].y) == [99.0]
    assert by_name["Bought shares"].marker.symbol == "triangle-up"
    assert by_name["Sold shares"].marker.symbol == "triangle-down"
    assert list(by_name["Shares held"].y)[:3] == [-52.0, -60.0, -45.0]   # running hedge after each trade
    assert by_name["Shares held"].yaxis == "y2"
    labels = [a.text for a in fig.layout.annotations]
    assert "opened" in labels and "strike 100" in labels and not any("250" in t for t in labels)


def test_hedge_figure_without_price_history_still_shows_trades():
    fig = fg.hedge_figure(pd.DataFrame({"time": [], "price": []}), _trades())
    by_name = {t.name: t for t in fig.data}
    assert list(by_name["Price"].y) == [100.0, 102.0, 99.0]  # drawn through the trades themselves
    assert len(by_name["Sold shares"].y) == 2


def test_hedge_figure_without_stock_trades_explains_itself():
    fig = fg.hedge_figure(pd.DataFrame({"time": [], "price": []}), _trades()[:1])
    assert fig.layout.annotations and "hedge" in fig.layout.annotations[0].text.lower()


def test_pnl_bars_figure():
    fig = fg.pnl_bars_figure(option_pnl=-120.0, hedge_pnl=200.0, costs=15.0)
    bar = fig.data[0]
    assert bar.type == "bar" and list(bar.x) == ["Options", "Hedge", "Costs", "Total"]
    assert list(bar.y) == pytest.approx([-120.0, 200.0, -15.0, 65.0])
    assert list(bar.marker.color) == [fg.RED, fg.GREEN, fg.RED, fg.GREEN]
    assert fg.pnl_bars_figure(float("nan"), 1.0, 1.0).layout.annotations  # no quotes -> message


def test_hedge_figure_does_not_draw_a_line_through_the_night():
    day1 = [ASOF + timedelta(minutes=5 * i) for i in range(6)]
    day2 = [ASOF + timedelta(hours=18, minutes=5 * i) for i in range(6)]
    track = pd.DataFrame({"time": day1 + day2, "price": np.linspace(100, 101, 12)})
    price = {t.name: t for t in fg.hedge_figure(track, _trades()).data}["Price"]
    assert list(price.y).count(None) == 1 and len(price.y) == 13
