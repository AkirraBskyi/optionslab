# OptionsLab

Public portfolio project: Streamlit app for studying delta hedging of options
(GBM simulator + SPY history backtest). Full spec (Russian): `SPEC.md`.

## Stack
Python 3.10, numpy, pandas, scipy, plotly, streamlit, yfinance, pytest.

## Layout
- `optionslab/bs.py` — Black–Scholes price and Greeks
- `optionslab/engine.py` — single-path hedging engine
- `optionslab/sim.py` — GBM paths, batch runs, statistics
- `optionslab/data.py` — SPY/VIX loading, cache, repo snapshot
- `app.py` — Streamlit UI
- `tests/` — pytest; `data/snapshot/` in git, `data/cache/` ignored

## Conventions
- Code, UI, README, commit messages: English. Talk to the user in Russian,
  in plain language (no programming background).
- Tests before code. No look-ahead: step t may use only data up to t.
- One commit per finished subtask.
- Publishing to GitHub / deploying needs explicit user approval.

## Commands
- Tests: `python -m pytest -q`
- Run app: `python -m streamlit run app.py`
