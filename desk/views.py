"""Rows for the window's tables: plain JSON-friendly dicts built from Desk data."""
from __future__ import annotations

import math
from datetime import datetime

import numpy as np

from optionslab import portfolio as pf


def _num(x, digits=2):
    """Rounded float, or None for NaN so the browser shows an empty cell."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, digits) if math.isfinite(x) else None


def rule_text(rule):
    if not rule:
        return "Manual"
    if rule.get("type") == "time":
        return f"Every {rule['every_minutes']:g} min"
    if rule.get("type") == "band":
        return f"Delta band ±{rule['band']:g}"
    return "Manual"


def chain_rows(snapshot, expiry, window=0.2):
    """Calls on the left, puts on the right, one row per strike near the spot."""
    q = snapshot.quotes
    q = q[(q["expiry"] == expiry) & (np.abs(q["strike"] / snapshot.spot - 1) <= window)]
    strikes = sorted(q["strike"].unique())
    if not strikes:
        return []
    atm = min(strikes, key=lambda k: abs(k - snapshot.spot))
    rows = []
    for strike in strikes:
        row = {"strike": float(strike), "atm": bool(strike == atm)}
        for prefix, kind in (("c", "call"), ("p", "put")):
            side = q[(q["strike"] == strike) & (q["kind"] == kind)]
            o = side.iloc[0] if len(side) else {}
            row.update({
                f"{prefix}_contract": o.get("contract") if len(side) else None,
                f"{prefix}_bid": _num(o.get("bid")), f"{prefix}_ask": _num(o.get("ask")),
                f"{prefix}_iv": _num(o.get("iv", np.nan) * 100 if len(side) else None, 1),
                f"{prefix}_delta": _num(o.get("delta"), 3),
                f"{prefix}_volume": _num(o.get("volume"), 0),
                f"{prefix}_oi": _num(o.get("open_interest"), 0)})
        rows.append(row)
    return rows


def leg_rows(snapshot, legs):
    """Trade-ticket rows for [(contract, signed qty), ...]; unknown contracts are dropped."""
    rows = []
    for contract, qty in legs:
        match = snapshot.quotes[snapshot.quotes["contract"] == contract]
        if len(match) == 0 or not qty:
            continue
        o = match.iloc[0]
        rows.append({"contract": contract, "side": "Buy" if qty > 0 else "Sell", "qty": abs(int(qty)),
                     "kind": o["kind"], "strike": float(o["strike"]), "expiry": o["expiry"].isoformat(),
                     "bid": _num(o["bid"]), "ask": _num(o["ask"]), "iv": _num(o["iv"] * 100, 1),
                     "delta": _num(o["delta"], 3)})
    return rows


def legs_from_rows(rows):
    """Back from (possibly user-edited) ticket rows to [(contract, signed qty), ...]."""
    legs = []
    for row in rows or []:
        try:
            qty = int(float(row.get("qty")))
        except (TypeError, ValueError):
            continue
        if qty < 1 or not row.get("contract"):
            continue
        legs.append((row["contract"], qty if row.get("side") != "Sell" else -qty))
    return legs


def _legs_text(pos, open_only=True):
    legs = pos.open_legs() if open_only else pos.legs
    return ", ".join(f"{leg.qty:+d} {leg.kind[0].upper()}{leg.strike:g} {leg.expiry[5:]}" for leg in legs)


def position_rows(desk):
    marks = desk.marks()
    by_id = {p.id: p for p in desk.account.positions}
    rows = []
    for _, m in marks.iterrows():
        pos = by_id[int(m["position_id"])]
        rows.append({
            "id": pos.id, "name": pos.name, "symbol": pos.symbol, "legs": _legs_text(pos),
            "option_pnl": _num(m["option_pnl"]), "hedge_pnl": _num(m["hedge_pnl"]),
            "costs": _num(m["costs"]), "total_pnl": _num(m["total_pnl"]),
            "delta": _num(m["delta"], 1), "hedge_shares": _num(m["hedge_shares"], 1),
            "net_delta": _num(m["net_delta"], 1), "gamma": _num(m["gamma"], 2),
            "theta": _num(m["theta"] / 365, 2), "vega": _num(m["vega"] / 100, 2),
            "rule": rule_text(pos.hedge_rule), "stale": bool(m["stale"])})
    return rows


def closed_rows(desk):
    rows = []
    for pos in reversed(desk.account.positions):
        if pos.status == "open":
            continue
        rows.append({"id": pos.id, "name": pos.name, "symbol": pos.symbol,
                     "legs": _legs_text(pos, open_only=False), "status": pos.status,
                     "closed_at": _when(pos.closed_at),
                     "option_pnl": _num(pos.option_cash), "hedge_pnl": _num(pos.hedge_cash),
                     "costs": _num(pos.costs),
                     "total_pnl": _num(pos.option_cash + pos.hedge_cash - pos.costs)})
    return rows


def _when(t):
    if t is None:
        return ""
    if isinstance(t, str):
        try:
            t = datetime.fromisoformat(t)
        except ValueError:
            return t
    return t.astimezone().strftime("%Y-%m-%d %H:%M")


def trade_rows(desk, limit=300):
    rows = []
    for t in reversed(desk.account.trades[-limit:]):
        rows.append({"time": _when(t["time"]), "position_id": t["position_id"], "symbol": t["symbol"],
                     "instrument": t["instrument"],
                     "contract": t["contract"] if t["instrument"] == "option" else "shares",
                     "qty": _num(t["qty"], 2), "price": _num(t["price"]), "cost": _num(t["cost"]),
                     "reason": t["reason"]})
    return rows


def leg_detail_rows(desk, pos_id):
    """Per-leg view of one open position: entry, current mid, P&L, greeks."""
    pos = desk._pos(pos_id)
    snap = desk.peek(pos.symbol)
    rows = []
    for leg in pos.legs:
        row = {"contract": leg.contract, "kind": leg.kind, "strike": leg.strike, "expiry": leg.expiry,
               "qty": leg.qty, "entry": _num(leg.entry_price), "now": None, "pnl": None,
               "iv": None, "delta": None}
        if leg.exit_price is not None:
            row["now"] = _num(leg.exit_price)
            row["pnl"] = _num(leg.qty * pf.MULTIPLIER * (leg.exit_price - leg.entry_price))
        elif snap is not None:
            match = snap.quotes[snap.quotes["contract"] == leg.contract]
            if len(match):
                o = match.iloc[0]
                price = o["mid"] if math.isfinite(o["mid"]) else o["last"]
                row.update(now=_num(price), iv=_num(o["iv"] * 100, 1),
                           delta=_num(leg.qty * pf.MULTIPLIER * o["delta"], 1),
                           pnl=_num(leg.qty * pf.MULTIPLIER * (price - leg.entry_price)))
        rows.append(row)
    return rows
