"""Black-Scholes-Merton price and Greeks with a continuous dividend yield.

Conventions: T in years; vega is per 1.00 of volatility; theta is per year
(dV/dt = -dV/dT). Inputs may be scalars or numpy arrays (broadcast); all-scalar
input returns a python float.
"""
import math

import numpy as np
from scipy.optimize import brentq
from scipy.special import ndtr

__all__ = ["price", "delta", "gamma", "vega", "theta", "implied_vol"]

_SQRT_2PI = np.sqrt(2.0 * np.pi)


def _pdf(x):
    return np.exp(-0.5 * x * x) / _SQRT_2PI


def _prepare(S, K, T, r, sigma, kind, q):
    if kind not in ("call", "put"):
        raise ValueError(f"kind must be 'call' or 'put', got {kind!r}")
    arrs = np.broadcast_arrays(*(np.asarray(a, dtype=float) for a in (S, K, T, r, sigma, q)))
    if np.any(arrs[0] <= 0) or np.any(arrs[1] <= 0):
        raise ValueError("S and K must be positive")
    scalar = all(np.ndim(a) == 0 for a in (S, K, T, r, sigma, q))
    return arrs, scalar, 1.0 if kind == "call" else -1.0


def _out(x, scalar):
    return float(x) if scalar else np.asarray(x, dtype=float)


def _core(S, K, T, r, sigma, q, phi):
    """Return (price, delta, gamma, vega, theta) arrays; phi is +1 (call) or -1 (put)."""
    live = T > 0
    diffusive = live & (sigma > 0)
    flat = live & ~diffusive  # sigma <= 0: deterministic limit
    Ts = np.where(live, T, 1.0)
    ss = np.where(diffusive, sigma, 1.0)
    sq = np.sqrt(Ts)
    dfq = np.exp(-q * Ts)
    dfr = np.exp(-r * Ts)

    # Diffusive regime
    d1 = (np.log(S / K) + (r - q + 0.5 * ss**2) * Ts) / (ss * sq)
    d2 = d1 - ss * sq
    Nd1, Nd2 = ndtr(phi * d1), ndtr(phi * d2)
    pdf1 = _pdf(d1)
    p_d = phi * (S * dfq * Nd1 - K * dfr * Nd2)
    del_d = phi * dfq * Nd1
    gam_d = dfq * pdf1 / (S * ss * sq)
    veg_d = S * dfq * pdf1 * sq
    the_d = (-S * dfq * pdf1 * ss / (2 * sq)
             - phi * r * K * dfr * Nd2
             + phi * q * S * dfq * Nd1)

    # Zero-vol limit: payoff on the discounted forward
    intrinsic_f = phi * (S * dfq - K * dfr)
    itm = intrinsic_f > 0
    p_f = np.maximum(intrinsic_f, 0.0)
    del_f = np.where(itm, phi * dfq, np.where(intrinsic_f == 0, 0.5 * phi * dfq, 0.0))
    the_f = np.where(itm, phi * (r * K * dfr - q * S * dfq) * -1.0, 0.0)

    # Expired
    p_e = np.maximum(phi * (S - K), 0.0)
    del_e = np.where(phi * (S - K) > 0, phi, np.where(S == K, 0.5 * phi, 0.0))

    zero = np.zeros_like(p_d)
    pr = np.where(diffusive, p_d, np.where(flat, p_f, p_e))
    de = np.where(diffusive, del_d, np.where(flat, del_f, del_e))
    ga = np.where(diffusive, gam_d, zero)
    ve = np.where(diffusive, veg_d, zero)
    th = np.where(diffusive, the_d, np.where(flat, the_f, zero))
    return pr, de, ga, ve, th


def _greek(index, S, K, T, r, sigma, kind, q):
    (S, K, T, r, sigma, q), scalar, phi = _prepare(S, K, T, r, sigma, kind, q)
    with np.errstate(all="ignore"):
        res = _core(S, K, T, r, sigma, q, phi)[index]
    return _out(res, scalar)


def price(S, K, T, r, sigma, kind, q=0.0):
    """Option price."""
    return _greek(0, S, K, T, r, sigma, kind, q)


def delta(S, K, T, r, sigma, kind, q=0.0):
    """dV/dS."""
    return _greek(1, S, K, T, r, sigma, kind, q)


def gamma(S, K, T, r, sigma, kind, q=0.0):
    """d2V/dS2."""
    return _greek(2, S, K, T, r, sigma, kind, q)


def vega(S, K, T, r, sigma, kind, q=0.0):
    """dV/dsigma per 1.00 of volatility."""
    return _greek(3, S, K, T, r, sigma, kind, q)


def theta(S, K, T, r, sigma, kind, q=0.0):
    """dV/dt per year (= -dV/dT)."""
    return _greek(4, S, K, T, r, sigma, kind, q)


IV_MIN, IV_MAX = 1e-4, 5.0


def implied_vol(price_, S, K, T, r, kind, q=0.0):
    """Volatility at which the model price equals ``price_`` (scalars only).

    Returns NaN when there is nothing to invert: expired option, bad price, a price
    at or outside the no-arbitrage bounds, or a root outside [IV_MIN, IV_MAX].
    """
    if kind not in ("call", "put"):
        raise ValueError(f"kind must be 'call' or 'put', got {kind!r}")
    price_, S, K, T = float(price_), float(S), float(K), float(T)
    if not (T > 0 and math.isfinite(price_) and price_ > 0 and S > 0 and K > 0):
        return float("nan")
    fwd, strike = S * math.exp(-q * T), K * math.exp(-r * T)
    lower = max(0.0, fwd - strike) if kind == "call" else max(0.0, strike - fwd)
    upper = fwd if kind == "call" else strike
    if not (lower < price_ < upper):
        return float("nan")

    def gap(sigma):
        return float(price(S, K, T, r, sigma, kind, q=q)) - price_

    if gap(IV_MIN) > 0 or gap(IV_MAX) < 0:
        return float("nan")
    return float(brentq(gap, IV_MIN, IV_MAX, xtol=1e-10, rtol=1e-10, maxiter=200))
