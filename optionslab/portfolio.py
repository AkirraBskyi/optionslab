"""Virtual paper-trading account: option positions (strategies) with a stock hedge.

Accounting per position (all amounts in dollars):
- option_cash: net cash flow of option trades at fill prices (x100 x qty);
- hedge_cash:  -shares x spot of stock trades (spread-free price);
- costs:       commissions and the stock half-spread;
- total_pnl  = option_cash + option_value + hedge_cash + hedge_shares x spot - costs.
Closed/expired positions have no open legs and no shares, so their total_pnl is realized.

Every operation validates first and only then mutates the account, so an operation
that raises leaves the account unchanged. Quotes are any DataFrame with columns
contract, kind, expiry (date), strike, bid, ask, mid, last, iv, delta, gamma, vega, theta;
snapshots are any objects with `.spot` and `.quotes`.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from optionslab import bs

MULTIPLIER = 100
NEUTRAL_EPS = 1e-9
MARK_COLUMNS = ["position_id", "symbol", "name", "spot", "option_value", "option_pnl",
                "hedge_pnl", "hedge_shares", "costs", "total_pnl", "delta", "net_delta",
                "gamma", "vega", "theta", "stale"]


# ---------- errors ----------

class PortfolioError(Exception):
    """Base error of the portfolio module."""


class QuoteError(PortfolioError):
    """A needed quote is missing or unusable."""


class InsufficientFundsError(PortfolioError):
    """The trade would leave cash below zero."""


class AccountFileError(PortfolioError):
    """The account file is corrupted or incomplete."""


# ---------- data ----------

@dataclass
class Fees:
    option_per_contract: float = 0.65
    stock_per_share: float = 0.005
    stock_half_spread_bps: float = 1.0


@dataclass
class Leg:
    contract: str
    kind: str
    strike: float
    expiry: str  # ISO date
    qty: int     # contracts; sign = long/short
    entry_price: float
    exit_price: float | None = None


@dataclass
class Position:
    id: int
    symbol: str
    name: str
    legs: list
    hedge_shares: float = 0.0
    option_cash: float = 0.0
    hedge_cash: float = 0.0
    costs: float = 0.0
    status: str = "open"
    opened_at: datetime | None = None
    closed_at: datetime | None = None
    hedge_rule: dict | None = None
    last_hedge_at: datetime | None = None

    def open_legs(self):
        return [leg for leg in self.legs if leg.exit_price is None]


@dataclass
class Account:
    start_cash: float
    cash: float
    positions: list = field(default_factory=list)
    trades: list = field(default_factory=list)
    fees: Fees = field(default_factory=Fees)


def new_account(start_cash=100_000.0, fees=None):
    start_cash = float(start_cash)
    return Account(start_cash=start_cash, cash=start_cash,
                   fees=fees if fees is not None else Fees())


# ---------- helpers ----------

def _finite(x):
    try:
        return x is not None and math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def _to_date(x):
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    if isinstance(x, pd.Timestamp):
        return x.date()
    return date.fromisoformat(str(x)[:10])


def _quote_row(quotes, contract):
    if quotes is None:
        raise QuoteError(f"no quotes for contract {contract}")
    rows = quotes[quotes["contract"] == contract]
    if len(rows) == 0:
        raise QuoteError(f"contract {contract} is not in the quotes")
    return rows.iloc[0]


def _get_position(account, pos_id, need_open=True):
    for pos in account.positions:
        if pos.id == pos_id:
            if need_open and pos.status != "open":
                raise PortfolioError(f"position {pos_id} is {pos.status}")
            return pos
    raise PortfolioError(f"position {pos_id} not found")


def _next_id(account):
    return max((p.id for p in account.positions), default=0) + 1


def _trade(now, pos, instrument, contract, qty, price, cost, reason):
    return {"time": now.isoformat() if isinstance(now, (datetime, date)) else str(now),
            "position_id": pos.id, "symbol": pos.symbol, "instrument": instrument,
            "contract": contract, "qty": qty, "price": float(price), "cost": float(cost),
            "reason": reason}


def _stock_cost(fees, shares, spot):
    return abs(shares) * (spot * fees.stock_half_spread_bps / 1e4 + fees.stock_per_share)


def _check_funds(account, new_cash):
    if new_cash < 0:
        raise InsufficientFundsError(
            f"trade needs ${account.cash - new_cash:,.2f}, cash is ${account.cash:,.2f}")


def _apply_stock(account, pos, shares, spot, now, reason, check_funds=True):
    """Validate and apply a stock trade; returns the journal entry."""
    shares = float(shares)
    spot = float(spot)
    if not _finite(shares):
        raise ValueError("shares must be a finite number")
    if not _finite(spot) or spot <= 0:
        raise ValueError("spot must be a positive number")
    cost = _stock_cost(account.fees, shares, spot)
    new_cash = account.cash - shares * spot - cost
    if check_funds:
        _check_funds(account, new_cash)
    account.cash = new_cash
    pos.hedge_shares += shares
    pos.hedge_cash -= shares * spot
    pos.costs += cost
    pos.last_hedge_at = now
    trade = _trade(now, pos, "stock", pos.symbol, shares, spot, cost, reason)
    account.trades.append(trade)
    return trade


# ---------- opening ----------

def open_position(account, symbol, legs, quotes, now, name=None, hedge_rule=None):
    """Open a multi-leg position; legs = [(contract, qty), ...]. Buy at ask, sell at bid."""
    if not legs:
        raise ValueError("a position needs at least one leg")
    seen = set()
    parsed = []
    for contract, qty in legs:
        if not _finite(qty) or float(qty) != int(qty):
            raise ValueError(f"qty must be a whole number, got {qty!r}")
        qty = int(qty)
        if qty == 0:
            raise ValueError(f"qty of {contract} is zero")
        if contract in seen:
            raise ValueError(f"contract {contract} appears twice")
        seen.add(contract)
        parsed.append((contract, qty))

    fills = []
    for contract, qty in parsed:
        row = _quote_row(quotes, contract)
        side = "ask" if qty > 0 else "bid"
        price = row[side]
        if not _finite(price) or float(price) <= 0:
            raise QuoteError(f"{contract}: no usable {side} to {'buy' if qty > 0 else 'sell'}")
        fills.append((contract, qty, float(price), row))

    fee = account.fees.option_per_contract
    flow = sum(-qty * MULTIPLIER * price for _, qty, price, _ in fills)
    costs = sum(abs(qty) * fee for _, qty, _, _ in fills)
    new_cash = account.cash + flow - costs
    _check_funds(account, new_cash)

    pos_id = _next_id(account)
    pos = Position(id=pos_id, symbol=symbol,
                   name=name if name is not None else f"{symbol} #{pos_id}",
                   legs=[], opened_at=now,
                   hedge_rule=dict(hedge_rule) if hedge_rule is not None else None)
    for contract, qty, price, row in fills:
        pos.legs.append(Leg(contract=contract, kind=str(row["kind"]), strike=float(row["strike"]),
                            expiry=_to_date(row["expiry"]).isoformat(), qty=qty,
                            entry_price=price))
        pos.option_cash -= qty * MULTIPLIER * price
        pos.costs += abs(qty) * fee
        account.trades.append(_trade(now, pos, "option", contract, qty, price,
                                     abs(qty) * fee, "open"))
    account.cash = new_cash
    account.positions.append(pos)
    return pos


# ---------- hedging ----------

def hedge_trade(account, pos_id, shares, spot, now, reason="manual"):
    """Buy (shares > 0) or sell (shares < 0) stock for a position's hedge."""
    pos = _get_position(account, pos_id)
    return _apply_stock(account, pos, shares, spot, now, reason)


def option_delta(position, quotes):
    """Share-equivalent delta of the open legs: sum of qty x 100 x delta."""
    total = 0.0
    for leg in position.open_legs():
        d = _quote_row(quotes, leg.contract)["delta"]
        if not _finite(d):
            raise QuoteError(f"{leg.contract}: delta is not available")
        total += leg.qty * MULTIPLIER * float(d)
    return total


def hedge_to_neutral(account, pos_id, quotes, spot, now, reason="manual"):
    """Trade stock so that option delta + hedge shares = 0; None if already neutral."""
    pos = _get_position(account, pos_id)
    shares = -(option_delta(pos, quotes) + pos.hedge_shares)
    if abs(shares) < NEUTRAL_EPS:
        return None
    return _apply_stock(account, pos, shares, spot, now, reason)


def auto_hedge(account, snapshots, now):
    """Apply each open position's hedge rule; returns the trades made."""
    trades = []
    for pos in account.positions:
        rule = pos.hedge_rule
        if pos.status != "open" or not rule or pos.symbol not in snapshots:
            continue
        snap = snapshots[pos.symbol]
        try:
            if rule.get("type") == "time":
                since = pos.last_hedge_at or pos.opened_at
                if since is not None and (now - since).total_seconds() < 60 * float(rule["every_minutes"]):
                    continue
            elif rule.get("type") == "band":
                net = option_delta(pos, snap.quotes) + pos.hedge_shares
                if abs(net) <= float(rule["band"]):
                    continue
            else:
                continue
            trade = hedge_to_neutral(account, pos.id, snap.quotes, snap.spot, now, reason="rule")
        except (PortfolioError, ValueError):
            continue
        if trade is not None:
            trades.append(trade)
    return trades


# ---------- closing ----------

def close_position(account, pos_id, quotes, spot, now):
    """Close all open legs (long at bid, short at ask) and flatten the hedge."""
    pos = _get_position(account, pos_id)
    fee = account.fees.option_per_contract
    fills = []
    for leg in pos.open_legs():
        row = _quote_row(quotes, leg.contract)
        if leg.qty > 0:
            price = row["bid"]
            if not _finite(price) or float(price) < 0:
                raise QuoteError(f"{leg.contract}: no usable bid to sell")
        else:
            price = row["ask"]
            if not _finite(price) or float(price) <= 0:
                raise QuoteError(f"{leg.contract}: no usable ask to buy back")
        fills.append((leg, float(price)))

    shares = -pos.hedge_shares
    if shares != 0 and (not _finite(spot) or float(spot) <= 0):
        raise ValueError("spot must be a positive number")
    # Closing is never rejected for lack of cash: it only reduces risk, and a paper
    # account must always be able to get out of a position.

    for leg, price in fills:
        leg.exit_price = price
        pos.option_cash += leg.qty * MULTIPLIER * price
        pos.costs += abs(leg.qty) * fee
        account.cash += leg.qty * MULTIPLIER * price - abs(leg.qty) * fee
        account.trades.append(_trade(now, pos, "option", leg.contract, -leg.qty, price,
                                     abs(leg.qty) * fee, "close"))
    if shares != 0:
        _apply_stock(account, pos, shares, spot, now, "close", check_funds=False)
    pos.hedge_shares = 0.0
    pos.status = "closed"
    pos.closed_at = now
    return pos


# ---------- expiry ----------

def _close_lookup(series):
    """{date: price} of finite closes from a Series indexed by dates."""
    out = {}
    if series is None:
        return out
    for k, v in series.items():
        try:
            d = _to_date(k)
        except (TypeError, ValueError):
            continue
        if _finite(v):
            out[d] = float(v)
    return out


def settle_expired(account, closes, today, now):
    """Cash-settle legs whose expiry < today at intrinsic value of that day's close.

    When all legs of a position are settled, the hedge is closed at the close of the
    last leg's expiry day and the position becomes "expired". Returns those ids.
    Settlement is mandatory, so it is not rejected for insufficient cash.
    """
    today = _to_date(today)
    fee_free = 0.0
    done = []
    for pos in account.positions:
        if pos.status != "open":
            continue
        prices = _close_lookup(closes.get(pos.symbol))
        for leg in pos.open_legs():
            exp = date.fromisoformat(leg.expiry)
            if exp >= today or exp not in prices:
                continue
            s = prices[exp]
            intrinsic = max(s - leg.strike, 0.0) if leg.kind == "call" else max(leg.strike - s, 0.0)
            leg.exit_price = intrinsic
            pos.option_cash += leg.qty * MULTIPLIER * intrinsic
            account.cash += leg.qty * MULTIPLIER * intrinsic
            account.trades.append(_trade(now, pos, "option", leg.contract, -leg.qty, intrinsic,
                                         fee_free, "expiry"))
        if pos.open_legs():
            continue
        if pos.hedge_shares != 0:
            last = max(date.fromisoformat(leg.expiry) for leg in pos.legs)
            if last not in prices:
                continue  # wait for the close to flatten the hedge
            _apply_stock(account, pos, -pos.hedge_shares, prices[last], now, "expiry",
                         check_funds=False)
            pos.hedge_shares = 0.0
        pos.status = "expired"
        pos.closed_at = now
        done.append(pos.id)
    return done


# ---------- marking ----------

def _mark_position(pos, snap):
    nan = float("nan")
    row = {"position_id": pos.id, "symbol": pos.symbol, "name": pos.name,
           "hedge_shares": pos.hedge_shares, "costs": pos.costs}
    if snap is None:
        row.update(spot=nan, option_value=nan, option_pnl=nan, hedge_pnl=nan, total_pnl=nan,
                   delta=nan, net_delta=nan, gamma=nan, vega=nan, theta=nan, stale=True)
        return row
    spot = float(snap.spot)
    value = 0.0
    greeks = {"delta": 0.0, "gamma": 0.0, "vega": 0.0, "theta": 0.0}
    stale = False
    for leg in pos.open_legs():
        rows = snap.quotes[snap.quotes["contract"] == leg.contract]
        if len(rows) == 0:
            stale = True
            value = nan
            for g in greeks:
                greeks[g] = nan
            continue
        q = rows.iloc[0]
        price = q["mid"]
        if not _finite(price):
            stale = True
            price = q["last"]
        value += leg.qty * MULTIPLIER * (float(price) if _finite(price) else nan)
        for g in greeks:
            greeks[g] += leg.qty * MULTIPLIER * (float(q[g]) if _finite(q[g]) else nan)
    option_pnl = pos.option_cash + value
    hedge_pnl = pos.hedge_cash + pos.hedge_shares * spot
    row.update(spot=spot, option_value=value, option_pnl=option_pnl, hedge_pnl=hedge_pnl,
               total_pnl=option_pnl + hedge_pnl - pos.costs, net_delta=greeks["delta"] + pos.hedge_shares,
               stale=stale, **greeks)
    return row


def mark(account, snapshots):
    """Mark-to-market table of open positions (options at mid, last as stale fallback)."""
    rows = [_mark_position(pos, snapshots.get(pos.symbol))
            for pos in account.positions if pos.status == "open"]
    return pd.DataFrame(rows, columns=MARK_COLUMNS)


def summary(account, snapshots):
    """Account totals: cash, equity, total_pnl, realized_pnl."""
    marks = mark(account, snapshots)
    equity = account.cash
    if len(marks):
        equity += float((marks["option_value"] + marks["hedge_shares"] * marks["spot"]).sum(skipna=False))
    realized = sum(p.option_cash + p.hedge_cash - p.costs
                   for p in account.positions if p.status != "open")
    return {"cash": account.cash, "equity": equity,
            "total_pnl": equity - account.start_cash, "realized_pnl": realized}


# ---------- payoff ----------

def _leg_iv(quotes, leg):
    iv = _quote_row(quotes, leg.contract)["iv"]
    if not _finite(iv):
        raise QuoteError(f"{leg.contract}: implied volatility is not available")
    return float(iv)


def payoff_curve(position, spot_grid, quotes=None, at="expiry", now=None, r=0.04, q=0.0,
                 include_hedge=True):
    """P&L of the position over a grid of underlying prices.

    at="expiry": at the nearest expiry of the open legs (later legs priced by BS with
    their iv and remaining time); at="now": all open legs by BS with current iv and
    T = max(days to expiry, 0.5) / 365.
    """
    if at not in ("expiry", "now"):
        raise ValueError(f"at must be 'expiry' or 'now', got {at!r}")
    grid = np.asarray(spot_grid, dtype=float)
    safe = np.maximum(grid, 1e-12)
    legs = position.open_legs()
    pnl = np.full(grid.shape, position.option_cash - position.costs, dtype=float)

    if at == "expiry":
        if legs:
            nearest = min(date.fromisoformat(leg.expiry) for leg in legs)
            for leg in legs:
                exp = date.fromisoformat(leg.expiry)
                if exp == nearest:
                    value = (np.maximum(grid - leg.strike, 0.0) if leg.kind == "call"
                             else np.maximum(leg.strike - grid, 0.0))
                else:
                    T = (exp - nearest).days / 365
                    value = bs.price(safe, leg.strike, T, r, _leg_iv(quotes, leg), leg.kind, q)
                pnl += leg.qty * MULTIPLIER * value
    else:
        if now is None:
            raise ValueError("at='now' needs `now`")
        today = _to_date(now)
        for leg in legs:
            days = (date.fromisoformat(leg.expiry) - today).days
            T = max(days, 0.5) / 365
            value = bs.price(safe, leg.strike, T, r, _leg_iv(quotes, leg), leg.kind, q)
            pnl += leg.qty * MULTIPLIER * value

    if include_hedge:
        pnl += position.hedge_cash + position.hedge_shares * grid
    return pnl


# ---------- persistence ----------

def _dt_out(x):
    return x.isoformat() if x is not None else None


def _dt_in(x):
    return datetime.fromisoformat(x) if x is not None else None


def _to_json(account):
    data = asdict(account)
    for p in data["positions"]:
        for key in ("opened_at", "closed_at", "last_hedge_at"):
            p[key] = _dt_out(p[key])
    return data


def _from_json(data):
    fees = Fees(**data["fees"])
    positions = []
    for p in data["positions"]:
        legs = [Leg(contract=l["contract"], kind=l["kind"], strike=l["strike"],
                    expiry=l["expiry"], qty=l["qty"], entry_price=l["entry_price"],
                    exit_price=l["exit_price"]) for l in p["legs"]]
        positions.append(Position(
            id=p["id"], symbol=p["symbol"], name=p["name"], legs=legs,
            hedge_shares=p["hedge_shares"], option_cash=p["option_cash"],
            hedge_cash=p["hedge_cash"], costs=p["costs"], status=p["status"],
            opened_at=_dt_in(p["opened_at"]), closed_at=_dt_in(p["closed_at"]),
            hedge_rule=p["hedge_rule"], last_hedge_at=_dt_in(p["last_hedge_at"])))
    trades = [dict(t) for t in data["trades"]]
    return Account(start_cash=data["start_cash"], cash=data["cash"], positions=positions,
                   trades=trades, fees=fees)


def save(account, path):
    """Write the account as JSON via a temp file in the same folder + atomic replace."""
    path = Path(path)
    text = json.dumps(_to_json(account), indent=2)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def load(path):
    """Read an account saved by `save`. Missing file -> FileNotFoundError."""
    path = Path(path)
    with open(path, "r", encoding="utf-8") as fh:
        try:
            text = fh.read()
        except UnicodeDecodeError as exc:
            raise AccountFileError(f"{path}: not a text file") from exc
    try:
        data = json.loads(text)
        return _from_json(data)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise AccountFileError(f"{path}: corrupted account file ({exc})") from exc
