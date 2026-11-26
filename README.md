# OptionsLab

A small lab for one question: **where does the profit or loss of a delta-hedged option
come from?**

Pick a position (long or short call, put or straddle), hedge its delta with the stock,
and watch the result on thousands of simulated paths or on 20+ years of real SPY prices.

![tests](../../actions/workflows/tests.yml/badge.svg)

![History tab: short straddle on SPY](docs/history_pnl.png)

## What it does

- **Simulator** — Monte-Carlo on random stock paths. You set how volatile the stock
  really is and what volatility the option was priced at; the app shows the P&L
  distribution and lets you step through any single path.
- **History** — the same strategy on real SPY daily closes since 2005, with the option
  priced by Black–Scholes at implied volatility = VIX.
- **Methodology** — formulas, engine rules and limitations, inside the app.

Every run breaks the result into option leg, stock hedge, carry and trading costs, so
you can see which part made or lost the money.

## What I learned from it

Full write-up with tables: [FINDINGS.md](FINDINGS.md). In short:

1. A hedged option is a bet on volatility, not direction: with realized = implied
   volatility the average P&L is zero within statistical error.
2. Realistic trading costs alone turn that fair bet negative.
3. Hedging less often does not change the average result — it multiplies the risk.
4. On SPY, VIX was above the volatility that followed on 83% of days since 2005, so in
   the model a hedged option seller was profitable in 21 of 22 years — and lost more
   than two average years of gains in five weeks of March 2020.

![Simulator: P&L distribution](docs/sim_histogram.png)

## Run it

```bash
pip install -r requirements.txt
python -m streamlit run app.py
```

On Windows you can also double-click `run.bat`. The app opens in your browser.
It works offline: a snapshot of SPY/VIX history ships with the repository, and fresh
data is downloaded from Yahoo Finance when a connection is available.

## OptionsLab Desk — the desktop window

A second app for watching the live market and paper-trading it:

![Desk: Trade tab, long straddle payoff and Greeks](docs/desk_trade.png)

```bash
python desktop.py            # or double-click desk.bat on Windows
python desktop.py --browser  # same app in the browser
```

- **Market** — ticker search, price chart and the option chain (bid/ask, implied
  volatility, delta, volume, open interest). Click an ask to buy, a bid to sell.
- **Volatility** — rotatable 3-D implied-volatility surface, smile, term structure and
  a heat map of the chain (volume, open interest, bid/ask width).
- **Trade** — build a call, put, straddle, strangle or vertical spread, see its payoff
  at expiry and today, its Greeks, cost and breakevens before opening it.
- **Positions** — a virtual $100,000 account. Every position shows option P&L, stock
  hedge P&L and costs separately; hedge by hand, to delta-neutral in one click, or by a
  rule (every N minutes / when delta leaves a band). Positions survive restarts and
  expired options are settled in cash. A hedge chart marks every share trade on the
  price line, and a bar chart splits the result into options, hedge and costs.
- **Guide** — how to use the app and a short theory of options (calls and puts,
  implied volatility, the Greeks, delta hedging), in English and Russian. A first-run
  tour walks through the tabs, and every chart has a “?” that explains how to read it.

| Market | Volatility | Positions |
|---|---|---|
| ![Market tab](docs/desk_market.png) | ![Volatility tab](docs/desk_volatility.png) | ![Positions tab](docs/desk_positions.png) |

Quotes come from Yahoo Finance and are delayed about 15 minutes; fills are simulated
(buy at ask, sell at bid, $0.65 per contract). There is no real order book in free data,
so the heat map shows what the chain publishes instead. Implied volatility is solved
from the bid/ask midpoint, not copied from the data vendor.

## How it is built

| File | Role |
|---|---|
| `optionslab/bs.py` | Black–Scholes price and Greeks with dividend yield |
| `optionslab/engine.py` | Hedging engine for one price path: re-hedge rules, costs, carry, expiry and rolling |
| `optionslab/sim.py` | GBM paths, batch runs, statistics |
| `optionslab/data.py` | SPY/VIX loading: disk cache → Yahoo Finance → bundled snapshot |
| `optionslab/charts.py` | Plotly figures |
| `app.py` | Streamlit interface |
| `optionslab/chain.py` | Live option chain: download, cleaning, implied vol and Greeks per quote |
| `optionslab/surface.py` | Volatility surface, smile, term structure and heat-map grids |
| `optionslab/portfolio.py` | Paper account: multi-leg positions, stock hedge, expiry settlement, P&L attribution |
| `desk/` | Desktop window (Dash + pywebview): state, strategy templates, figures, layout |

The numbers are only as good as the engine, so it is tested against theory rather than
against itself:

- prices match the textbook reference (Hull) and put–call parity; Greeks match
  numerical derivatives
- hedged P&L matches the gamma formula `Σ ½·Γ·S²·(move² − σ²·dt)` on a fine time grid
- short is the exact mirror of long when costs are zero; costs can only reduce P&L
- **no look-ahead**: changing future prices never changes past rows of a result
- accounting identity: option + hedge + carry − costs equals the total to 1e-6

```bash
python -m pytest -q
```

## Limitations

- History uses **model option prices** (Black–Scholes with VIX as implied volatility),
  not market quotes: no volatility smile, no real bid/ask. VIX is typically above
  at-the-money implied volatility, which flatters the option seller.
- Daily bars: hedging happens once a day at the close.
- European exercise, continuous dividend yield, constant interest rate, no margin.

This is an educational project, not a trading tool and not investment advice.

## License

[MIT](LICENSE)
