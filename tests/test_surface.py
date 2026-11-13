"""v2 stage C: optionslab.surface (see SPEC.md, section v2)."""
import numpy as np
import pytest

from optionslab import chain, surface
from helpers import ASOF, R, SPOT, make_raw


def test_otm_quotes_picks_puts_below_and_calls_at_or_above(quotes):
    otm = surface.otm_quotes(quotes, SPOT)
    assert (otm[otm.strike < SPOT].kind == "put").all()
    assert (otm[otm.strike >= SPOT].kind == "call").all()
    assert otm.iv.notna().all()
    assert len(otm) == 7 * 3  # one row per strike per expiry


def test_iv_grid_shape_and_values(quotes):
    strikes, expiries, z = surface.iv_grid(quotes, SPOT)
    assert list(strikes) == [85.0, 90.0, 95.0, 100.0, 105.0, 110.0, 115.0]
    assert len(expiries) == 3 and list(expiries) == sorted(expiries)
    assert z.shape == (3, 7)
    assert np.allclose(z, 0.25, rtol=1e-3)


def test_iv_grid_moneyness_filter(quotes):
    strikes, _, z = surface.iv_grid(quotes, SPOT, moneyness=(0.9, 1.1))
    assert list(strikes) == [90.0, 95.0, 100.0, 105.0, 110.0]
    assert z.shape == (3, 5)


def test_iv_grid_shows_skew():
    q = chain.clean_chain(make_raw(skew=0.5), SPOT, ASOF, r=R)
    strikes, _, z = surface.iv_grid(q, SPOT, moneyness=(0.9, 1.1))
    assert np.all(np.diff(z[1]) < 0)  # vol falls as strike rises
    assert z[1][list(strikes).index(100.0)] == pytest.approx(0.25, rel=1e-3)


def test_iv_grid_missing_quote_is_nan(raw):
    raw.loc[(raw.strike == 90) & (raw.kind == "put"), "bid"] = 0.0
    q = chain.clean_chain(raw, SPOT, ASOF, r=R)
    strikes, _, z = surface.iv_grid(q, SPOT)
    col = list(strikes).index(90.0)
    assert np.isnan(z[:, col]).all()
    assert np.isfinite(z[:, col + 1]).all()


def test_iv_grid_empty(quotes):
    strikes, expiries, z = surface.iv_grid(quotes.iloc[0:0], SPOT)
    assert len(strikes) == 0 and len(expiries) == 0 and z.shape == (0, 0)


@pytest.mark.parametrize("kind", ["call", "put"])
def test_heat_grid_volume_single_kind(quotes, kind):
    strikes, expiries, z = surface.heat_grid(quotes, "volume", kind)
    assert z.shape == (len(expiries), len(strikes)) == (3, 7)
    assert np.allclose(z[0], 10.0 * np.asarray(strikes))


def test_heat_grid_both_sums_volume_and_oi(quotes):
    strikes, _, z = surface.heat_grid(quotes, "volume", "both")
    assert np.allclose(z[0], 20.0 * np.asarray(strikes))
    _, expiries, oi = surface.heat_grid(quotes, "open_interest", "both")
    assert np.allclose(oi[:, 0], [2 * (100 + d) for d in (30, 60, 90)])


def test_heat_grid_spread_is_averaged(quotes):
    _, _, z = surface.heat_grid(quotes, "spread_pct", "both")
    assert np.nanmax(z) == pytest.approx(0.04, rel=1e-2)
    assert np.nanmin(z) == pytest.approx(0.04, rel=1e-2)


@pytest.mark.parametrize("metric,kind", [("banana", "call"), ("volume", "banana")])
def test_heat_grid_bad_arguments(quotes, metric, kind):
    with pytest.raises(ValueError):
        surface.heat_grid(quotes, metric, kind)


def test_smile(quotes):
    expiry = sorted(quotes.expiry.unique())[1]
    s = surface.smile(quotes, SPOT, expiry)
    assert list(s.columns) == ["strike", "iv"]
    assert list(s.strike) == sorted(s.strike) and len(s) == 7


def test_smile_unknown_expiry_is_empty(quotes):
    from datetime import date
    assert len(surface.smile(quotes, SPOT, date(2030, 1, 1))) == 0


def test_term_structure():
    q = chain.clean_chain(make_raw(strikes=(90, 99, 104, 110)), SPOT, ASOF, r=R)
    ts = surface.term_structure(q, SPOT)
    assert list(ts.columns) == ["expiry", "dte", "iv"]
    assert list(ts.dte) == [30, 60, 90]
    assert np.allclose(ts.iv, 0.25, rtol=1e-3)
