"""Desk: all the window's actions and cached market data, without any UI."""
import copy
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from optionslab import chain, portfolio as pf

HISTORY_COLUMNS = ["date", "open", "high", "low", "close", "volume"]


def _default_history(symbol, period):
    import yfinance as yf  # lazy: only needed for live data
    df = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=False)
    return pd.DataFrame({
        "date": [d.date() for d in df.index],
        "open": df["Open"].to_numpy(), "high": df["High"].to_numpy(),
        "low": df["Low"].to_numpy(), "close": df["Close"].to_numpy(),
        "volume": df["Volume"].to_numpy()})


def _default_track(symbol, since):
    """Prices since `since`: 5-minute bars for a fresh position, coarser for older ones."""
    import yfinance as yf  # lazy: only needed for live data
    age = (datetime.now(timezone.utc) - since).days
    period, interval = ("5d", "5m") if age <= 3 else (("1mo", "30m") if age <= 25 else ("1y", "1d"))
    df = yf.Ticker(symbol).history(period=period, interval=interval, auto_adjust=False)
    return pd.DataFrame({"time": list(df.index), "price": df["Close"].to_numpy()})


class Desk:
    def __init__(self, store_path, chain_fetch=None, history_fetch=None, clock=None, track_fetch=None):
        self.store_path = Path(store_path)
        self.chain_fetch = chain_fetch
        self.history_fetch = history_fetch or _default_history
        self.track_fetch = track_fetch or _default_track
        self._tracks = {}
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.snapshots = {}
        self.notice = None
        self.account = self._load_account()

    # ---------- storage ----------

    def _load_account(self):
        if not self.store_path.exists():
            return pf.new_account(100_000.0)
        try:
            return pf.load(self.store_path)
        except pf.AccountFileError:
            stamp = self.clock().strftime("%Y%m%d-%H%M%S")
            stem = self.store_path.stem
            backup = self.store_path.with_name(f"{stem}.broken-{stamp}.json")
            n = 1
            while backup.exists():
                backup = self.store_path.with_name(f"{stem}.broken-{stamp}-{n}.json")
                n += 1
            self.store_path.rename(backup)
            self.notice = (f"The saved account file was unreadable. It was kept as "
                           f"{backup.name} and a new account was started.")
            return pf.new_account(100_000.0)

    def _save(self):
        pf.save(self.account, self.store_path)

    # ---------- market data ----------

    def history(self, symbol, period="6mo"):
        try:
            df = self.history_fetch(symbol.strip().upper(), period)
            if df is None:
                raise ValueError("no data")
            return df
        except Exception:
            return pd.DataFrame({c: [] for c in HISTORY_COLUMNS})

    def position_trades(self, pos_id):
        """Journal entries of one position (open or closed), oldest first."""
        return [t for t in self.account.trades if t["position_id"] == pos_id]

    def track(self, pos_id):
        """Underlying price from two hours before the position was opened: DataFrame[time, price].

        Cached for a minute; an empty frame when the data source fails.
        """
        pos = next((p for p in self.account.positions if p.id == pos_id), None)
        if pos is None:
            raise pf.PortfolioError(f"no position #{pos_id}")
        now = self.clock()
        cached = self._tracks.get(pos_id)
        if cached is not None and abs((now - cached[0]).total_seconds()) < 60:
            return cached[1]
        try:
            since = pd.Timestamp(pos.opened_at)
            since = since.tz_localize("UTC") if since.tzinfo is None else since.tz_convert("UTC")
            raw = self.track_fetch(pos.symbol, pos.opened_at)
            times = pd.to_datetime(pd.Series(list(raw["time"]), dtype="object"), utc=True)
            df = pd.DataFrame({"time": times, "price": pd.to_numeric(pd.Series(list(raw["price"])))})
            df = df[(df["time"] >= since - pd.Timedelta(hours=2)) & df["price"].notna()].reset_index(drop=True)
        except Exception:
            df = pd.DataFrame({"time": pd.Series([], dtype="datetime64[ns, UTC]"),
                               "price": pd.Series([], dtype=float)})
        self._tracks[pos_id] = (now, df)
        return df

    def snapshot(self, symbol, refresh=False):
        symbol = symbol.strip().upper()
        if refresh or symbol not in self.snapshots:
            self.snapshots[symbol] = chain.load_chain(symbol, fetch=self.chain_fetch)
        return self.snapshots[symbol]

    def peek(self, symbol):
        """Cached snapshot or None; never touches the network."""
        return self.snapshots.get((symbol or "").strip().upper())

    def _pos(self, pos_id):
        for p in self.account.positions:
            if p.id == pos_id:
                return p
        raise pf.PortfolioError(f"No position with id {pos_id}.")

    # ---------- actions ----------

    def open(self, symbol, legs, name=None, hedge_rule=None, hedge_now=False):
        snap = self.snapshot(symbol)
        now = self.clock()
        backup = copy.deepcopy(self.account)
        try:
            pos = pf.open_position(self.account, snap.symbol, legs, snap.quotes, now,
                                   name=name, hedge_rule=hedge_rule)
            if hedge_now:
                pf.hedge_to_neutral(self.account, pos.id, snap.quotes, snap.spot, now, reason="open")
        except BaseException:
            self.account.__dict__.update(backup.__dict__)
            raise
        self._save()
        return pos

    def hedge(self, pos_id, shares):
        pos = self._pos(pos_id)
        snap = self.snapshot(pos.symbol)
        pf.hedge_trade(self.account, pos_id, shares, snap.spot, self.clock())
        self._save()

    def hedge_neutral(self, pos_id):
        pos = self._pos(pos_id)
        snap = self.snapshot(pos.symbol)
        pf.hedge_to_neutral(self.account, pos_id, snap.quotes, snap.spot, self.clock())
        self._save()

    def set_rule(self, pos_id, rule):
        pos = self._pos(pos_id)
        pos.hedge_rule = dict(rule) if rule is not None else None
        self._save()

    def close(self, pos_id):
        pos = self._pos(pos_id)
        snap = self.snapshot(pos.symbol)
        pf.close_position(self.account, pos_id, snap.quotes, snap.spot, self.clock())
        self._save()

    def reset(self, start_cash):
        if not start_cash or float(start_cash) <= 0:
            raise ValueError("Starting cash must be positive.")
        self.account = pf.new_account(float(start_cash))
        self._tracks = {}  # position numbers start again from 1
        self._save()

    # ---------- periodic update ----------

    def tick(self, watch=None):
        now = self.clock()
        symbols = {p.symbol for p in self.account.positions if p.status == "open"}
        if watch:
            symbols.add(watch.strip().upper())
        errors, fresh = {}, {}
        for sym in sorted(symbols):
            try:
                fresh[sym] = self.snapshot(sym, refresh=True)
            except Exception as exc:
                errors[sym] = str(exc)

        today = now.date()
        closes = {}
        for p in self.account.positions:
            if p.status != "open" or p.symbol in closes:
                continue
            if any(pd.Timestamp(leg.expiry).date() < today for leg in p.open_legs()):
                try:
                    df = self.history_fetch(p.symbol, "3mo")
                    closes[p.symbol] = pd.Series(list(df["close"]), index=list(df["date"]), dtype=float)
                except Exception:
                    continue
        settled = pf.settle_expired(self.account, closes, today, now)

        regular = {s: sn for s, sn in fresh.items() if sn.market_state == "REGULAR"}
        trades = pf.auto_hedge(self.account, regular, now)
        if trades or settled:
            self._save()
        return {"trades": trades, "settled": settled, "errors": errors}

    # ---------- views ----------

    def marks(self):
        return pf.mark(self.account, self.snapshots)

    def summary(self):
        return pf.summary(self.account, self.snapshots)

    def _curves(self, pos, snap, n, span):
        if span is None:  # wide enough to show every strike with room around it
            far = max((abs(leg.strike / snap.spot - 1) for leg in pos.legs), default=0.0)
            span = min(0.5, max(0.10, 2.0 * far))
        grid = np.linspace(snap.spot * (1 - span), snap.spot * (1 + span), n)
        return {"grid": grid,
                "expiry": pf.payoff_curve(pos, grid, snap.quotes, at="expiry"),
                "now": pf.payoff_curve(pos, grid, snap.quotes, at="now", now=self.clock()),
                "spot": snap.spot}

    def payoff(self, pos_id, n=121, span=0.25):
        pos = self._pos(pos_id)
        return self._curves(pos, self.snapshot(pos.symbol), n, span)

    def preview(self, symbol, legs, n=121, span=0.25):
        snap = self.snapshot(symbol)
        trial = copy.deepcopy(self.account)
        trial.cash = 1e12
        pos = pf.open_position(trial, snap.symbol, legs, snap.quotes, self.clock())
        out = self._curves(pos, snap, n, span)
        out["cost"] = -(pos.option_cash) + pos.costs
        for g in ("delta", "gamma", "vega", "theta"):
            total = 0.0
            for leg in pos.legs:
                row = snap.quotes[snap.quotes["contract"] == leg.contract].iloc[0]
                total += leg.qty * pf.MULTIPLIER * float(row[g])
            out[g] = total
        out["max_loss"] = float(np.min(out["expiry"]))
        out["max_profit"] = float(np.max(out["expiry"]))
        return out
