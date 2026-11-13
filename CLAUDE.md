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
- `optionslab/charts.py` — plotly figure builders (no streamlit)
- `app.py` — Streamlit UI
- `scripts/update_snapshot.py` — refresh `data/snapshot/spy_vix.csv` (needs network)
- `scripts/make_screenshots.py` — regenerate `docs/*.png` for the README (playwright + Edge)
- `FINDINGS.md` — results write-up; numbers must be re-checked if the engine or snapshot changes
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

## v2 — настольное окно (OptionsLab Desk)

- Запуск: `desk.bat` или `python desktop.py` (`--browser` — в браузере). Счёт: `data/desk/account.json` (вне git).
- `optionslab/chain.py` (доска Yahoo, IV из mid, греки), `surface.py` (сетки IV и тепловой карты),
  `portfolio.py` (виртуальный счёт, чистые функции, тождество учёта).
- `desk/state.py` — класс `Desk`: вся логика окна без UI; `desk/strategies.py` — шаблоны стратегий;
  `desk/guide.py` — тексты тура, вкладки Guide и подсказок «?» (EN+RU); `desk/views.py` — строки таблиц; `desk/figures.py` — графики Plotly; `desk/app.py` — Dash-разметка и колбэки.
- Тесты v2 не ходят в сеть: фейковая доска в `tests/helpers.py`. Dash закреплён на 3.x.
- Проверка глазами: запустить приложение на временном счёте и снять скриншоты через playwright (channel="msedge").
