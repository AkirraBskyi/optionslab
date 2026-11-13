"""Stage 2 acceptance tests for optionslab.engine (see SPEC.md)."""
import numpy as np
import pandas as pd
import pytest

from optionslab import bs
from optionslab.engine import HedgeConfig, run_hedge

NO_COSTS = dict(stock_commission=0.0, stock_half_spread_bps=0.0,
                option_half_spread_pct=0.0, option_fee=0.0)


def gbm(n, sigma, dt, seed=0, s0=100.0, mu=0.0):
    rng = np.random.default_rng(seed)
    z = rng.standard_normal(n)
    steps = (mu - 0.5 * sigma**2) * dt + sigma * np.sqrt(dt) * z
    return s0 * np.exp(np.concatenate([[0.0], np.cumsum(steps)]))


def daily(n=120, sigma=0.2, seed=1):
    return gbm(n, sigma, 1 / 252, seed=seed)


# ---------- theory ----------

@pytest.mark.parametrize("kind", ["call", "put", "straddle"])
def test_pnl_matches_gamma_formula(kind):
    """No costs, r=q=0, fine steps: P&L = sum 0.5*Gamma*S^2*(ret^2 - iv^2*dt)."""
    n, tenor, iv = 5000, 30, 0.20
    dt = (tenor / 365) / n
    spot = gbm(n, 0.30, dt, seed=7)
    cfg = HedgeConfig(kind=kind, side="long", tenor_days=tenor, r=0.0, q=0.0, **NO_COSTS)
    res = run_hedge(spot, iv, cfg, dt=dt)
    assert res.summary["truncated"] is False
    f = res.frame
    assert len(f) == n + 1
    ret = spot[1:] / spot[:-1] - 1
    theory = np.sum(0.5 * f["gamma"].to_numpy()[:-1] * spot[:-1] ** 2 * (ret**2 - iv**2 * dt))
    assert theory > 0  # realised vol above implied: long gamma earns
    assert res.summary["total_pnl"] == pytest.approx(theory, rel=0.05)


def test_short_is_mirror_of_long_without_costs():
    spot = daily()
    long_ = run_hedge(spot, 0.2, HedgeConfig(side="long", **NO_COSTS))
    short = run_hedge(spot, 0.2, HedgeConfig(side="short", **NO_COSTS))
    np.testing.assert_allclose(short.frame["pnl"], -long_.frame["pnl"], atol=1e-8)


@pytest.mark.parametrize("side", ["long", "short"])
def test_costs_only_reduce_pnl(side):
    spot = daily()
    free = run_hedge(spot, 0.2, HedgeConfig(side=side, mode="rolling", **NO_COSTS))
    paid = run_hedge(spot, 0.2, HedgeConfig(side=side, mode="rolling"))
    assert free.summary["costs"] == pytest.approx(0.0, abs=1e-12)
    assert paid.summary["costs"] > 0
    assert paid.summary["total_pnl"] < free.summary["total_pnl"]


# ---------- no look-ahead ----------

@pytest.mark.parametrize("rehedge", ["time", "band"])
@pytest.mark.parametrize("mode", ["single", "rolling"])
def test_future_prices_do_not_change_past_rows(rehedge, mode):
    spot = daily(n=120)
    iv = np.full(spot.shape, 0.2)
    k = 15
    spot2, iv2 = spot.copy(), iv.copy()
    spot2[k + 1:] *= 1.37
    iv2[k + 1:] = 0.55
    cfg = HedgeConfig(mode=mode, rehedge=rehedge, delta_band=3.0, tenor_days=60)
    a = run_hedge(spot, iv, cfg).frame.iloc[: k + 1]
    b = run_hedge(spot2, iv2, cfg).frame.iloc[: k + 1]
    pd.testing.assert_frame_equal(a, b)


# ---------- accounting ----------

@pytest.mark.parametrize("mode", ["single", "rolling"])
@pytest.mark.parametrize("kind,side", [("call", "long"), ("put", "short"), ("straddle", "long")])
def test_accounting_identity(mode, kind, side):
    res = run_hedge(daily(), 0.22, HedgeConfig(kind=kind, side=side, mode=mode, contracts=3))
    f, s = res.frame, res.summary
    equity = f["cash"] + f["option_value"] + f["hedge_shares"] * f["spot"]
    np.testing.assert_allclose(f["equity"], equity, atol=1e-6)
    np.testing.assert_allclose(f["pnl"], f["equity"], atol=1e-6)  # starting capital is 0
    assert s["total_pnl"] == pytest.approx(f["pnl"].iloc[-1], abs=1e-6)
    parts = s["option_pnl"] + s["hedge_pnl"] + s["carry"] - s["costs"]
    assert s["total_pnl"] == pytest.approx(parts, abs=1e-6)
    # everything is closed at the end
    assert f["hedge_shares"].iloc[-1] == pytest.approx(0.0, abs=1e-9)
    assert f["option_value"].iloc[-1] == pytest.approx(0.0, abs=1e-9)


def test_frame_columns_and_trades():
    res = run_hedge(daily(), 0.2, HedgeConfig())
    for col in ["spot", "iv", "option_value", "delta", "gamma", "hedge_shares", "cash", "equity", "pnl"]:
        assert col in res.frame.columns
    for col in ["bar", "type", "qty", "price", "cost"]:
        assert col in res.trades.columns
    assert set(res.trades["type"]) <= {"open_option", "close_option", "expire_option", "hedge"}
    assert res.trades["type"].iloc[0] == "open_option"


def test_position_greeks_are_signed_totals():
    spot = daily()
    iv, T = 0.2, 30 / 365
    c = bs.delta(spot[0], spot[0], T, 0.04, iv, "call", q=0.013)
    p = bs.delta(spot[0], spot[0], T, 0.04, iv, "put", q=0.013)
    g = bs.gamma(spot[0], spot[0], T, 0.04, iv, "call", q=0.013)
    f = run_hedge(spot, iv, HedgeConfig(kind="straddle", side="long", contracts=2)).frame
    assert f["delta"].iloc[0] == pytest.approx(200 * (c + p))
    assert f["gamma"].iloc[0] == pytest.approx(200 * 2 * g)
    f = run_hedge(spot, iv, HedgeConfig(kind="put", side="short")).frame
    assert f["delta"].iloc[0] == pytest.approx(-100 * p)
    assert f["gamma"].iloc[0] == pytest.approx(-100 * g)


# ---------- hedging rules ----------

def test_daily_time_hedge_keeps_position_delta_neutral():
    f = run_hedge(daily(), 0.2, HedgeConfig(tenor_days=90)).frame.iloc[:-1]
    np.testing.assert_allclose(f["hedge_shares"], -f["delta"], atol=1e-9)


def test_rehedge_every_n_bars():
    spot = daily()
    every1 = run_hedge(spot, 0.2, HedgeConfig(tenor_days=90, rehedge_every=1)).summary["n_rehedges"]
    every5 = run_hedge(spot, 0.2, HedgeConfig(tenor_days=90, rehedge_every=5)).summary["n_rehedges"]
    assert every1 > every5 > 0
    assert every5 <= every1 // 5 + 1


def test_band_hedging():
    spot = daily()
    time_n = run_hedge(spot, 0.2, HedgeConfig(tenor_days=90)).summary["n_rehedges"]
    band = run_hedge(spot, 0.2, HedgeConfig(tenor_days=90, rehedge="band", delta_band=10.0, contracts=2))
    assert 0 < band.summary["n_rehedges"] < time_n
    # between rehedges the net delta may drift, but never beyond the band after a bar is processed
    f = band.frame.iloc[:-1]
    assert np.all(np.abs(f["delta"] + f["hedge_shares"]) <= 10.0 * 2 + 1e-9)
    huge = run_hedge(spot, 0.2, HedgeConfig(tenor_days=90, rehedge="band", delta_band=1e6))
    assert huge.summary["n_rehedges"] == 0


# ---------- expiry ----------

def test_single_mode_stops_at_expiry():
    res = run_hedge(daily(n=120), 0.2, HedgeConfig(mode="single", tenor_days=30))
    # 30/365 years at 1/252 per bar -> expires on bar 21
    assert len(res.frame) == 22
    assert res.summary["truncated"] is False
    assert res.trades["type"].iloc[-2:].tolist().count("expire_option") == 1 or \
        "expire_option" in res.trades["type"].tolist()


def test_rolling_opens_next_option_on_expiry_bar():
    res = run_hedge(daily(n=120), 0.2, HedgeConfig(mode="rolling", tenor_days=30))
    t = res.trades
    opens = t.loc[t["type"] == "open_option", "bar"].tolist()
    expiries = t.loc[t["type"] == "expire_option", "bar"].tolist()
    assert len(res.frame) == 121
    assert len(opens) >= 5
    assert opens[1:] == expiries[: len(opens) - 1]  # reopened on the same bar
    assert res.summary["truncated"] is True  # last option is still alive when data ends


def test_data_ends_before_expiry_sets_truncated():
    res = run_hedge(daily(n=10), 0.2, HedgeConfig(tenor_days=30))
    assert res.summary["truncated"] is True
    assert len(res.frame) == 11
    assert "close_option" in res.trades["type"].tolist()


def test_expiry_uses_calendar_days_when_dates_given():
    dates = pd.bdate_range("2024-01-02", periods=60)
    res = run_hedge(daily(n=59), 0.2, HedgeConfig(tenor_days=30), dates=dates)
    last = res.frame.index[-1] if isinstance(res.frame.index, pd.DatetimeIndex) else dates[len(res.frame) - 1]
    assert last == pd.Timestamp("2024-02-01")  # first trading day >= 2024-01-02 + 30 days
    assert res.summary["truncated"] is False


# ---------- validation ----------

@pytest.mark.parametrize("spot", [[], [100.0], [100.0, np.nan, 101.0], [100.0, 0.0, 101.0], [100.0, -1.0]])
def test_bad_spot_raises(spot):
    with pytest.raises(ValueError):
        run_hedge(np.array(spot, dtype=float), 0.2, HedgeConfig())


def test_bad_iv_raises():
    spot = daily(n=20)
    with pytest.raises(ValueError):
        run_hedge(spot, np.full(5, 0.2), HedgeConfig())
    with pytest.raises(ValueError):
        run_hedge(spot, np.full(spot.shape, np.nan), HedgeConfig())
    with pytest.raises(ValueError):
        run_hedge(spot, 0.2, HedgeConfig(), dates=pd.bdate_range("2024-01-02", periods=5))


@pytest.mark.parametrize("bad", [dict(kind="butterfly"), dict(side="flat"), dict(mode="forever"),
                                 dict(rehedge="never"), dict(contracts=0), dict(tenor_days=0),
                                 dict(rehedge_every=0), dict(moneyness=0.0)])
def test_bad_config_raises(bad):
    with pytest.raises(ValueError):
        run_hedge(daily(n=20), 0.2, HedgeConfig(**bad))
