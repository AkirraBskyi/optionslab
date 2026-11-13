"""Stage 3 acceptance tests for optionslab.sim (see SPEC.md)."""
import numpy as np
import pytest

from optionslab.engine import HedgeConfig
from optionslab.sim import SimParams, gbm_paths, run_simulation

NO_COSTS = dict(stock_commission=0.0, stock_half_spread_bps=0.0,
                option_half_spread_pct=0.0, option_fee=0.0)


# ---------- gbm_paths ----------

def test_gbm_shape_start_and_positivity():
    p = gbm_paths(s0=250.0, mu=0.05, sigma=0.2, n_days=30, n_paths=50, seed=1)
    assert p.shape == (50, 31)
    assert np.all(p[:, 0] == 250.0)
    assert np.all(p > 0) and np.all(np.isfinite(p))


def test_gbm_is_reproducible_by_seed():
    a = gbm_paths(100.0, 0.0, 0.2, 20, 10, seed=42)
    b = gbm_paths(100.0, 0.0, 0.2, 20, 10, seed=42)
    c = gbm_paths(100.0, 0.0, 0.2, 20, 10, seed=43)
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a, c)


def test_gbm_moments():
    sigma, mu = 0.25, 0.08
    p = gbm_paths(100.0, mu, sigma, n_days=252, n_paths=4000, seed=3)
    logret = np.diff(np.log(p), axis=1)
    assert logret.std() * np.sqrt(252) == pytest.approx(sigma, rel=0.01)
    # E[S_T] = S0 * exp(mu * T), T = 1 year
    assert p[:, -1].mean() == pytest.approx(100.0 * np.exp(mu), rel=0.02)


def test_gbm_zero_vol_is_deterministic():
    p = gbm_paths(100.0, 0.10, 0.0, n_days=252, n_paths=3, seed=0)
    np.testing.assert_allclose(p[:, -1], 100.0 * np.exp(0.10), rtol=1e-12)


@pytest.mark.parametrize("bad", [dict(s0=0.0), dict(s0=-1.0), dict(sigma=-0.1),
                                 dict(n_days=0), dict(n_paths=0)])
def test_gbm_bad_inputs_raise(bad):
    args = {**dict(s0=100.0, mu=0.0, sigma=0.2, n_days=10, n_paths=5, seed=0), **bad}
    with pytest.raises(ValueError):
        gbm_paths(**args)


# ---------- run_simulation ----------

def fair_cfg(**kw):
    return HedgeConfig(r=0.0, q=0.0, **{**NO_COSTS, **kw})


def test_fair_vol_gives_zero_mean_pnl():
    res = run_simulation(fair_cfg(), SimParams(mu=0.0, realized_vol=0.2, implied_vol=0.2,
                                                n_paths=2000, seed=11))
    s = res.summary
    assert res.pnl.shape == (2000,)
    assert abs(s["mean"]) < 3 * s["std_error"]
    assert s["std_error"] == pytest.approx(res.pnl.std(ddof=1) / np.sqrt(2000))


@pytest.mark.parametrize("kind", ["call", "put", "straddle"])
def test_realized_above_implied_pays_long_gamma(kind):
    params = SimParams(mu=0.0, realized_vol=0.30, implied_vol=0.20, n_paths=500, seed=5)
    long_ = run_simulation(fair_cfg(kind=kind, side="long"), params)
    short = run_simulation(fair_cfg(kind=kind, side="short"), params)
    assert long_.summary["mean"] > 3 * long_.summary["std_error"]
    assert long_.summary["win_rate"] > 0.5
    np.testing.assert_allclose(short.pnl, -long_.pnl, atol=1e-8)


def test_realized_below_implied_pays_short_gamma():
    params = SimParams(mu=0.0, realized_vol=0.12, implied_vol=0.20, n_paths=500, seed=5)
    short = run_simulation(fair_cfg(side="short"), params)
    assert short.summary["mean"] > 3 * short.summary["std_error"]


def test_simulation_is_reproducible():
    params = SimParams(n_paths=50, seed=9)
    a = run_simulation(HedgeConfig(), params)
    b = run_simulation(HedgeConfig(), params)
    np.testing.assert_array_equal(a.pnl, b.pnl)
    assert a.summary == b.summary


def test_costs_lower_the_mean():
    params = SimParams(n_paths=200, seed=2)
    free = run_simulation(HedgeConfig(**NO_COSTS), params)
    paid = run_simulation(HedgeConfig(), params)
    assert paid.summary["mean"] < free.summary["mean"]
    assert paid.summary["mean_costs"] > 0
    assert free.summary["mean_costs"] == pytest.approx(0.0, abs=1e-12)


def test_summary_is_consistent():
    res = run_simulation(HedgeConfig(), SimParams(n_paths=300, seed=4))
    s, pnl = res.summary, res.pnl
    for key in ["mean", "median", "std", "std_error", "win_rate", "q05", "q95",
                "worst", "best", "mean_costs", "mean_rehedges", "n_paths"]:
        assert key in s
    assert s["n_paths"] == 300
    assert s["worst"] == pnl.min() and s["best"] == pnl.max()
    assert s["worst"] <= s["q05"] <= s["median"] <= s["q95"] <= s["best"]
    assert s["win_rate"] == pytest.approx((pnl > 0).mean())
    assert s["mean"] == pytest.approx(pnl.mean())


def test_default_horizon_covers_expiry_in_single_mode():
    res = run_simulation(HedgeConfig(tenor_days=45), SimParams(n_paths=5, seed=1))
    assert res.paths.shape[0] == 5
    detail = res.path_result(0)
    assert detail.summary["truncated"] is False
    assert detail.summary["total_pnl"] == pytest.approx(res.pnl[0])
    assert len(detail.frame) == res.paths.shape[1]  # no unused bars after expiry


def test_explicit_horizon_with_rolling():
    res = run_simulation(HedgeConfig(mode="rolling"), SimParams(n_days=126, n_paths=5, seed=1))
    assert res.paths.shape == (5, 127)
    opens = (res.path_result(2).trades["type"] == "open_option").sum()
    assert opens >= 5


def test_path_result_index_out_of_range():
    res = run_simulation(HedgeConfig(), SimParams(n_paths=3, seed=1))
    with pytest.raises(IndexError):
        res.path_result(3)


@pytest.mark.parametrize("bad", [dict(n_paths=0), dict(realized_vol=-0.1), dict(implied_vol=-0.1),
                                 dict(s0=0.0), dict(n_days=0)])
def test_bad_params_raise(bad):
    with pytest.raises(ValueError):
        run_simulation(HedgeConfig(), SimParams(**bad))
