"""Stage 4 acceptance tests for optionslab.data (see SPEC.md). No real network here."""
import numpy as np
import pandas as pd
import pytest

from optionslab import data
from optionslab.data import DataUnavailableError, clean_history, load_history
from optionslab.engine import HedgeConfig, run_hedge

COLS = ["date", "spy_close", "vix_close"]


def raw_frame(start="2020-01-01", periods=300):
    dates = pd.bdate_range(start, periods=periods)
    rng = np.random.default_rng(0)
    return pd.DataFrame({
        "date": dates,
        "spy_close": 300 * np.exp(np.cumsum(rng.normal(0, 0.01, periods))),
        "vix_close": 15 + 5 * rng.random(periods),
    })


class FakeFetch:
    def __init__(self, frame=None, error=None):
        self.frame, self.error, self.calls = frame, error, 0

    def __call__(self, start, end):
        self.calls += 1
        if self.error:
            raise self.error
        return self.frame.copy()


@pytest.fixture
def dirs(tmp_path):
    return dict(cache_dir=tmp_path / "cache", snapshot_path=tmp_path / "snap" / "spy_vix.csv")


def write_snapshot(path, frame):
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)


# ---------- clean_history ----------

def test_clean_sorts_dedupes_and_types():
    raw = raw_frame(periods=10)
    messy = pd.concat([raw.iloc[5:], raw.iloc[:7]]).assign(date=lambda d: d["date"].astype(str))
    out = clean_history(messy)
    assert list(out.columns) == COLS
    assert pd.api.types.is_datetime64_any_dtype(out["date"])
    assert out["date"].is_monotonic_increasing and out["date"].is_unique
    assert len(out) == 10
    assert isinstance(out.index, pd.RangeIndex)


def test_clean_forward_fills_short_vix_gaps_only():
    raw = raw_frame(periods=20)
    raw.loc[3:5, "vix_close"] = np.nan      # 3 missing -> filled from row 2
    raw.loc[10:13, "vix_close"] = np.nan    # 4 missing -> first 3 filled, 4th dropped
    out = clean_history(raw).set_index("date")
    for i in (3, 4, 5):
        assert out.loc[raw["date"][i], "vix_close"] == raw["vix_close"][2]
    for i in (10, 11, 12):
        assert out.loc[raw["date"][i], "vix_close"] == raw["vix_close"][9]
    assert raw["date"][13] not in out.index
    assert len(out) == 19


def test_clean_never_backfills():
    raw = raw_frame(periods=10)
    raw.loc[0:1, "vix_close"] = np.nan
    out = clean_history(raw)
    assert len(out) == 8
    assert out["date"].iloc[0] == raw["date"][2]


def test_clean_drops_bad_prices():
    raw = raw_frame(periods=10)
    raw.loc[4, "spy_close"] = np.nan
    raw.loc[6, "spy_close"] = 0.0
    raw.loc[8, "vix_close"] = -1.0
    out = clean_history(raw)
    assert not out.isna().any().any()
    assert (out["spy_close"] > 0).all() and (out["vix_close"] > 0).all()
    assert raw["date"][4] not in set(out["date"]) and raw["date"][6] not in set(out["date"])


def test_clean_rejects_missing_columns():
    with pytest.raises(ValueError):
        clean_history(pd.DataFrame({"date": ["2020-01-01"], "spy_close": [300.0]}))


# ---------- load_history ----------

def test_network_result_is_returned_sliced_and_cached(dirs):
    fetch = FakeFetch(raw_frame())
    out = load_history("2020-03-02", "2020-06-30", fetch=fetch, **dirs)
    assert fetch.calls == 1
    assert out.attrs["source"] == "network"
    assert list(out.columns) == COLS
    assert out["date"].min() >= pd.Timestamp("2020-03-02")
    assert out["date"].max() <= pd.Timestamp("2020-06-30")
    assert isinstance(out.index, pd.RangeIndex)
    assert any(dirs["cache_dir"].iterdir())


def test_cache_is_used_before_network(dirs):
    load_history("2020-03-02", "2020-06-30", fetch=FakeFetch(raw_frame()), **dirs)
    boom = FakeFetch(error=RuntimeError("must not be called"))
    out = load_history("2020-03-02", "2020-06-30", fetch=boom, **dirs)
    assert boom.calls == 0
    assert out.attrs["source"] == "cache"
    assert len(out) > 50


def test_network_failure_falls_back_to_snapshot(dirs):
    write_snapshot(dirs["snapshot_path"], raw_frame())
    for fetch in (FakeFetch(error=ConnectionError("offline")), FakeFetch(raw_frame().iloc[:0])):
        out = load_history("2020-03-02", "2020-06-30", fetch=fetch, **dirs)
        assert fetch.calls == 1
        assert out.attrs["source"] == "snapshot"
        assert len(out) > 50


def test_use_network_false_never_fetches(dirs):
    write_snapshot(dirs["snapshot_path"], raw_frame())
    fetch = FakeFetch(raw_frame())
    out = load_history("2020-03-02", "2020-06-30", fetch=fetch, use_network=False, **dirs)
    assert fetch.calls == 0
    assert out.attrs["source"] == "snapshot"


def test_no_network_and_no_snapshot_raises_clear_error(dirs):
    with pytest.raises(DataUnavailableError) as e:
        load_history("2020-03-02", "2020-06-30", fetch=FakeFetch(error=ConnectionError("x")), **dirs)
    msg = str(e.value)
    assert "2020-03-02" in msg and "2020-06-30" in msg


def test_range_outside_snapshot_raises(dirs):
    write_snapshot(dirs["snapshot_path"], raw_frame())
    with pytest.raises(DataUnavailableError):
        load_history("2010-01-01", "2010-12-31", use_network=False, **dirs)


def test_start_after_end_raises(dirs):
    with pytest.raises(ValueError):
        load_history("2021-01-01", "2020-01-01", use_network=False, **dirs)


def test_snapshot_data_is_cleaned(dirs):
    raw = raw_frame()
    raw.loc[20:30, "vix_close"] = np.nan
    write_snapshot(dirs["snapshot_path"], raw)
    out = load_history("2020-01-01", "2020-12-31", use_network=False, **dirs)
    assert not out.isna().any().any()


# ---------- repository snapshot + reproducible backtest ----------

def test_repo_snapshot_is_usable(tmp_path):
    assert data.SNAPSHOT_PATH.exists(), "run scripts/update_snapshot.py to create the snapshot"
    out = load_history("2015-01-01", "2024-12-31", use_network=False, cache_dir=tmp_path)
    assert len(out) > 2400
    assert out["vix_close"].between(5, 100).all()
    assert out["spy_close"].between(100, 1000).all()
    assert out["date"].diff().dt.days.max() <= 5  # no holes longer than a long weekend


def test_history_backtest_on_snapshot_is_reproducible(tmp_path):
    h = load_history("2019-01-01", "2020-12-31", use_network=False, cache_dir=tmp_path)
    cfg = HedgeConfig(kind="straddle", side="short", mode="rolling")
    run = lambda: run_hedge(h["spy_close"].to_numpy(), h["vix_close"].to_numpy() / 100, cfg,
                            dates=h["date"])
    a, b = run(), run()
    pd.testing.assert_frame_equal(a.frame, b.frame)
    assert np.isfinite(a.summary["total_pnl"])
    assert len(a.frame) == len(h)
    # March 2020: a hedged short straddle must show a visible drawdown
    crash = a.frame["pnl"].loc["2020-02-19":"2020-03-23"]
    assert crash.min() < crash.iloc[0]
