"""Stage 1 acceptance tests for optionslab.bs (see SPEC.md)."""
import numpy as np
import pytest

from optionslab import bs

# Hull, "Options, Futures, and Other Derivatives", classic example
HULL = dict(S=42.0, K=40.0, T=0.5, r=0.10, sigma=0.20)


def test_hull_reference_prices():
    assert bs.price(kind="call", **HULL) == pytest.approx(4.76, abs=0.005)
    assert bs.price(kind="put", **HULL) == pytest.approx(0.81, abs=0.005)


@pytest.mark.parametrize("S", [60.0, 100.0, 140.0])
@pytest.mark.parametrize("T", [0.02, 0.25, 2.0])
@pytest.mark.parametrize("q", [0.0, 0.03])
def test_put_call_parity(S, T, q):
    K, r, sigma = 100.0, 0.04, 0.25
    c = bs.price(S, K, T, r, sigma, "call", q=q)
    p = bs.price(S, K, T, r, sigma, "put", q=q)
    assert c - p == pytest.approx(S * np.exp(-q * T) - K * np.exp(-r * T), abs=1e-9)


@pytest.mark.parametrize("kind", ["call", "put"])
@pytest.mark.parametrize("S", [80.0, 100.0, 125.0])
def test_greeks_match_numerical_derivatives(kind, S):
    K, T, r, sigma, q = 100.0, 0.4, 0.04, 0.22, 0.013
    f = lambda **kw: bs.price(**{**dict(S=S, K=K, T=T, r=r, sigma=sigma, kind=kind, q=q), **kw})
    h = 1e-3
    num_delta = (f(S=S + h) - f(S=S - h)) / (2 * h)
    num_gamma = (f(S=S + h) - 2 * f() + f(S=S - h)) / h**2
    num_vega = (f(sigma=sigma + 1e-5) - f(sigma=sigma - 1e-5)) / 2e-5
    num_theta = -(f(T=T + 1e-5) - f(T=T - 1e-5)) / 2e-5
    assert bs.delta(S, K, T, r, sigma, kind, q=q) == pytest.approx(num_delta, abs=1e-6)
    assert bs.gamma(S, K, T, r, sigma, kind, q=q) == pytest.approx(num_gamma, abs=1e-4)
    assert bs.vega(S, K, T, r, sigma, kind, q=q) == pytest.approx(num_vega, abs=1e-5)
    assert bs.theta(S, K, T, r, sigma, kind, q=q) == pytest.approx(num_theta, abs=1e-5)


def test_call_and_put_share_gamma_and_vega():
    args = (105.0, 100.0, 0.3, 0.04, 0.2)
    assert bs.gamma(*args, "call") == pytest.approx(bs.gamma(*args, "put"))
    assert bs.vega(*args, "call") == pytest.approx(bs.vega(*args, "put"))


def test_expired_option_is_intrinsic():
    for T in (0.0, -0.01):
        assert bs.price(110.0, 100.0, T, 0.04, 0.2, "call") == pytest.approx(10.0)
        assert bs.price(110.0, 100.0, T, 0.04, 0.2, "put") == pytest.approx(0.0)
        assert bs.price(90.0, 100.0, T, 0.04, 0.2, "put") == pytest.approx(10.0)


def test_expired_option_greeks():
    a = (0.0, 0.04, 0.2)
    assert bs.delta(110.0, 100.0, *a, "call") == 1.0
    assert bs.delta(90.0, 100.0, *a, "call") == 0.0
    assert bs.delta(100.0, 100.0, *a, "call") == 0.5
    assert bs.delta(110.0, 100.0, *a, "put") == 0.0
    assert bs.delta(90.0, 100.0, *a, "put") == -1.0
    assert bs.delta(100.0, 100.0, *a, "put") == -0.5
    for fn in (bs.gamma, bs.vega, bs.theta):
        assert fn(110.0, 100.0, *a, "call") == 0.0


@pytest.mark.parametrize("sigma", [0.0, -0.1])
def test_zero_vol_is_deterministic_limit(sigma):
    S, K, T, r = 100.0, 95.0, 1.0, 0.05
    expected_call = S - K * np.exp(-r * T)
    assert bs.price(S, K, T, r, sigma, "call") == pytest.approx(expected_call)
    assert bs.price(S, K, T, r, sigma, "put") == pytest.approx(0.0)
    for fn in (bs.price, bs.delta, bs.gamma, bs.vega, bs.theta):
        for kind in ("call", "put"):
            assert np.isfinite(fn(S, K, T, r, sigma, kind))


def test_vectorised_matches_scalar():
    S = np.array([80.0, 100.0, 120.0])
    T = np.array([0.5, 0.0, 0.1])
    out = bs.price(S, 100.0, T, 0.04, 0.2, "call")
    assert out.shape == (3,)
    for i in range(3):
        assert out[i] == pytest.approx(bs.price(float(S[i]), 100.0, float(T[i]), 0.04, 0.2, "call"))
    d = bs.delta(S, 100.0, T, 0.04, 0.2, "put")
    assert d.shape == (3,) and np.all(np.isfinite(d))


def test_scalar_input_returns_float():
    assert isinstance(bs.price(100.0, 100.0, 0.5, 0.04, 0.2, "call"), float)
    assert isinstance(bs.delta(100.0, 100.0, 0.5, 0.04, 0.2, "call"), float)


@pytest.mark.parametrize("bad", [dict(S=0.0), dict(S=-5.0), dict(K=0.0), dict(kind="straddle")])
def test_invalid_inputs_raise(bad):
    args = {**dict(S=100.0, K=100.0, T=0.5, r=0.04, sigma=0.2, kind="call"), **bad}
    with pytest.raises(ValueError):
        bs.price(**args)
