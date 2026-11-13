"""Stage 5 acceptance tests for optionslab.charts (pure plotly figure builders)."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest

from optionslab import charts
from optionslab.engine import HedgeConfig, run_hedge
from optionslab.sim import SimParams, gbm_paths, run_simulation


@pytest.fixture(scope="module")
def result():
    path = gbm_paths(100.0, 0.05, 0.25, n_days=120, n_paths=1, seed=7)[0]
    return run_hedge(path, 0.20, HedgeConfig(kind="straddle", mode="rolling"))


def trace(fig, name):
    found = [t for t in fig.data if t.name == name]
    assert found, f"no trace named {name!r}; have {[t.name for t in fig.data]}"
    return found[0]


def test_price_chart_marks_every_hedge_trade(result):
    fig = charts.price_chart(result)
    assert isinstance(fig, go.Figure)
    assert len(trace(fig, "Stock price").y) == len(result.frame)
    n_hedges = int((result.trades["type"] == "hedge").sum())
    assert len(trace(fig, "Hedge trade").x) == n_hedges
    n_opens = int((result.trades["type"] == "open_option").sum())
    assert len(trace(fig, "Option opened").x) == n_opens


def test_option_chart_has_value_and_delta(result):
    fig = charts.option_chart(result)
    assert isinstance(fig, go.Figure)
    np.testing.assert_allclose(trace(fig, "Option value").y, result.frame["option_value"])
    np.testing.assert_allclose(trace(fig, "Option delta").y, result.frame["delta"])
    np.testing.assert_allclose(trace(fig, "Hedge shares").y, result.frame["hedge_shares"])


def test_pnl_chart_matches_frame(result):
    fig = charts.pnl_chart(result)
    np.testing.assert_allclose(trace(fig, "Total P&L").y, result.frame["pnl"])


def test_breakdown_chart_matches_summary(result):
    fig = charts.breakdown_chart(result.summary)
    assert isinstance(fig, go.Figure)
    bar = fig.data[0]
    assert list(bar.x) == ["Option", "Stock hedge", "Carry", "Costs", "Total"]
    s = result.summary
    expected = [s["option_pnl"], s["hedge_pnl"], s["carry"], -s["costs"], s["total_pnl"]]
    np.testing.assert_allclose(bar.y, expected)
    # the four components add up to the total
    assert sum(bar.y[:4]) == pytest.approx(bar.y[4], abs=1e-6)


def test_histogram_chart_uses_all_paths():
    sim = run_simulation(HedgeConfig(), SimParams(n_paths=40, seed=3))
    fig = charts.histogram_chart(sim.pnl, sim.summary)
    assert isinstance(fig, go.Figure)
    hist = [t for t in fig.data if t.type == "histogram"]
    assert len(hist) == 1 and len(hist[0].x) == 40


def test_paths_chart_limits_number_of_lines():
    paths = gbm_paths(100.0, 0.0, 0.2, n_days=30, n_paths=200, seed=1)
    fig = charts.paths_chart(paths, max_lines=25)
    assert len(fig.data) == 25
    assert len(charts.paths_chart(paths[:5], max_lines=25).data) == 5


def test_realized_vol_is_backward_looking():
    rng = np.random.default_rng(0)
    spot = 100 * np.exp(np.cumsum(rng.normal(0, 0.2 / np.sqrt(252), 600)))
    rv = charts.realized_vol(spot, window=21)
    assert len(rv) == len(spot)
    assert np.all(np.isnan(rv[:21])) and np.all(np.isfinite(rv[21:]))
    assert np.nanmean(rv) == pytest.approx(0.2, rel=0.1)
    # no look-ahead: changing the future must not change the past
    spot2 = spot.copy()
    spot2[300:] *= 1.5
    np.testing.assert_array_equal(rv[:300], charts.realized_vol(spot2, window=21)[:300])


def test_vol_chart_has_implied_and_realized():
    dates = pd.bdate_range("2020-01-01", periods=100)
    rng = np.random.default_rng(1)
    spot = 300 * np.exp(np.cumsum(rng.normal(0, 0.01, 100)))
    iv = np.full(100, 0.18)
    fig = charts.vol_chart(dates, spot, iv, window=21)
    np.testing.assert_allclose(trace(fig, "Implied vol (VIX)").y, iv * 100)
    assert len(trace(fig, "Realized vol (21d)").y) == 100
