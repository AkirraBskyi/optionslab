"""Monte-Carlo simulation of delta-hedged option P&L on GBM stock paths."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .engine import HedgeConfig, HedgeResult, run_hedge

_DT = 1 / 252
_EXPIRY_EPS = 1e-12  # must match the engine's expiry tolerance


def gbm_paths(s0, mu, sigma, n_days, n_paths, seed=None) -> np.ndarray:
    """Exact log-normal GBM paths, shape ``(n_paths, n_days + 1)``, step 1/252 year."""
    if s0 <= 0:
        raise ValueError("s0 must be positive")
    if sigma < 0:
        raise ValueError("sigma must be non-negative")
    if n_days < 1:
        raise ValueError("n_days must be >= 1")
    if n_paths < 1:
        raise ValueError("n_paths must be >= 1")
    rng = np.random.default_rng(seed)
    z = rng.standard_normal((n_paths, n_days))
    log_ret = (mu - 0.5 * sigma**2) * _DT + sigma * math.sqrt(_DT) * z
    out = np.empty((n_paths, n_days + 1))
    out[:, 0] = s0
    out[:, 1:] = s0 * np.exp(np.cumsum(log_ret, axis=1))
    return out


@dataclass(frozen=True)
class SimParams:
    s0: float = 100.0
    mu: float = 0.05            # annual drift of the stock
    realized_vol: float = 0.20  # vol the stock actually moves with
    implied_vol: float = 0.20   # vol the option is priced/hedged with
    n_days: int | None = None   # trading days; None -> auto
    n_paths: int = 1000
    seed: int | None = 0

    def __post_init__(self):
        if self.n_paths < 1:
            raise ValueError("n_paths must be >= 1")
        if self.realized_vol < 0 or self.implied_vol < 0:
            raise ValueError("volatilities must be non-negative")
        if self.s0 <= 0:
            raise ValueError("s0 must be positive")
        if self.n_days is not None and self.n_days < 1:
            raise ValueError("n_days must be >= 1")


@dataclass
class SimResult:
    pnl: np.ndarray
    paths: np.ndarray
    summary: dict
    config: HedgeConfig
    params: SimParams

    def path_result(self, i: int) -> HedgeResult:
        """Re-run path ``i`` and return the detailed hedge result."""
        n = len(self.paths)
        if not -n <= i < n:
            raise IndexError(f"path index {i} out of range for {n} paths")
        return run_hedge(self.paths[i], self.params.implied_vol, self.config, dt=_DT)


def _auto_horizon(config: HedgeConfig) -> int:
    if config.mode == "rolling":
        return 252
    tenor = config.tenor_days / 365.0
    n = max(1, math.ceil(tenor / _DT) - 1)
    while tenor - n * _DT > _EXPIRY_EPS:  # first bar where the engine sees expiry
        n += 1
    return n


def run_simulation(config: HedgeConfig, params: SimParams) -> SimResult:
    """Simulate stock paths and delta-hedge the option along each one."""
    n_days = params.n_days if params.n_days is not None else _auto_horizon(config)
    paths = gbm_paths(params.s0, params.mu, params.realized_vol, n_days,
                      params.n_paths, params.seed)
    results = [run_hedge(p, params.implied_vol, config, dt=_DT) for p in paths]
    pnl = np.array([r.summary["total_pnl"] for r in results], dtype=float)
    costs = np.array([r.summary["costs"] for r in results], dtype=float)
    reh = np.array([r.summary["n_rehedges"] for r in results], dtype=float)
    n = len(pnl)
    std = float(pnl.std(ddof=1)) if n > 1 else 0.0
    summary = {
        "mean": float(pnl.mean()),
        "median": float(np.median(pnl)),
        "std": std,
        "std_error": std / math.sqrt(n),
        "win_rate": float((pnl > 0).mean()),
        "q05": float(np.quantile(pnl, 0.05)),
        "q95": float(np.quantile(pnl, 0.95)),
        "worst": float(pnl.min()),
        "best": float(pnl.max()),
        "mean_costs": float(costs.mean()),
        "mean_rehedges": float(reh.mean()),
        "n_paths": int(n),
    }
    return SimResult(pnl=pnl, paths=paths, summary=summary, config=config, params=params)
