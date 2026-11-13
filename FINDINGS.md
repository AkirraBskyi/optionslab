# Findings

What the lab shows, with numbers. Every figure below can be reproduced in the app
or with the engine directly (settings are listed next to each result).

Position size is one contract (100 shares). Default costs are on unless stated:
stock $0.005/share + 1 bp half-spread, option 1% half-spread + $0.65 per contract.

## 1. A hedged option is a bet on volatility, not on direction

Once the delta is hedged, the stock's direction mostly cancels out. What is left is

    P&L ≈ Σ ½ · Γ · S² · (realized move² − implied variance · dt)

so the buyer wins when the stock moves **more** than the option price assumed, and the
seller wins when it moves **less**.

Simulator, long ATM straddle, 30 days, stock at $100, option priced at 20% implied
volatility, 2,000 paths, daily hedge, no costs:

| Stock's actual volatility | Mean P&L | Profitable paths |
|---|---|---|
| 15% (below implied) | −$115 | 4% |
| 20% (equal to implied) | +$1 (± $2) | 50% |
| 25% (above implied) | +$117 | 88% |

With equal volatilities the average is zero within the statistical error — the hedge
removes the edge entirely, which is the Black–Scholes argument seen in practice.

## 2. Costs turn a fair bet into a losing one

Same setup with default costs, volatilities equal: mean P&L drops from +$1 to **−$10**
and the share of profitable paths from 50% to 43%. About $12 of costs per 30-day
straddle is enough to decide the sign.

## 3. Hedging less often does not change the average — it changes the risk

Long ATM call, 30 days, volatilities equal, default costs, 2,000 paths:

| Re-hedge rule | Mean P&L | Std. deviation | Costs | Re-hedges |
|---|---|---|---|---|
| Every day | −$6 | $43 | $6.8 | 20 |
| Every 5 days | −$8 | $88 | $5.6 | 4 |
| Never (initial hedge only) | −$9 | $168 | $4.6 | 0 |
| Delta band, 5 shares | −$6 | $44 | $6.5 | 11 |
| Delta band, 15 shares | −$6 | $57 | $5.9 | 4 |

The mean barely moves; the spread of outcomes doubles and quadruples. A delta band
gets almost the same risk as daily hedging with half the trades.

## 4. On SPY, implied volatility was usually above what followed

SPY daily closes, January 2005 – November 2026 (5,500 trading days):

- average VIX: **19.1%**; average volatility realized over the following 21 days: **15.6%**
- VIX was above the subsequently realized volatility on **83%** of days

This gap is the variance risk premium: option buyers pay for insurance, sellers are
paid for carrying crash risk.

## 5. So the hedged seller made money — in the model

Short ATM straddle, 30 days, rolled at each expiry (263 rolls), daily hedge, default
costs, option priced by Black–Scholes with implied volatility = VIX:

| | Short straddle | Long straddle |
|---|---|---|
| Total P&L | +$72,100 | −$89,600 |
| of which option leg | +$71,400 | −$71,400 |
| of which stock hedge | −$8,600 | +$8,600 |
| of which carry (interest, dividends) | +$15,500 | −$20,600 |
| Costs paid | $6,200 | $6,200 |
| Worst peak-to-trough drawdown | −$4,000 | −$90,700 |

The seller was profitable in 21 of 22 calendar years (2008 was the loss). The worst
episode was February–March 2020: about −$4,000 in five weeks, more than two years of
average gains up to that point (about $1,600 a year in 2005–2019).

## Read this before believing section 5

These are **model prices, not market quotes**, and the model flatters the seller:

- **VIX is not the at-the-money implied volatility.** It is a blend across strikes that
  includes expensive downside puts, and it usually sits a few points above the ATM
  level. A real ATM straddle is sold for less than this backtest assumes, so the true
  edge is smaller.
- **Hedging happens once a day at the close.** Gaps and intraday moves are not hedged.
- **The position is 1 contract throughout**, so later years weigh more simply because
  SPY's price is higher (the notional grew about sixfold).
- **No margin, no early exercise, no discrete dividends**, constant interest rate.
- 22 years contain only two large crashes. The strategy's risk is exactly the kind of
  event that a short sample under-represents.

The takeaway is the mechanism — who gets paid and for what — not the dollar figure.
This is an educational tool, not investment advice.
