"""Plotly figures for the desktop window. Pure functions: plain data in, figure out."""
from __future__ import annotations

from datetime import datetime

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Dark trading-desk palette, shared with desk/assets/desk.css
BG = "#0f141b"
PANEL = "#161d27"
GRID = "#263142"
TEXT = "#d7dee8"
MUTED = "#8593a6"
ACCENT = "#4c9aff"
GREEN = "#2ebd85"
RED = "#f6465d"
AMBER = "#f0b90b"
SERIES = ["#4c9aff", "#f0b90b", "#2ebd85", "#c77dff", "#ff8c42", "#5ad1e6"]

METRIC_LABELS = {"volume": "Volume today", "open_interest": "Open interest",
                 "spread_pct": "Bid/ask spread, % of price"}


def _style(fig, title=None, height=None):
    fig.update_layout(
        title=dict(text=title, font=dict(size=14), x=0.01, xanchor="left") if title else None,
        paper_bgcolor=BG, plot_bgcolor=BG, font=dict(color=TEXT, size=12),
        margin=dict(l=50, r=20, t=40 if title else 16, b=40), height=height,
        legend=dict(orientation="h", y=1.12, x=1, xanchor="right", bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor=PANEL, font=dict(color=TEXT)),
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    return fig


def _empty(message, height=None):
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False, font=dict(color=MUTED, size=14),
                       xref="paper", yref="paper", x=0.5, y=0.5)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _style(fig, height=height)


def _dte(expiries, today):
    return [(e - today).days for e in expiries]


def fill_gaps(z):
    """Linear interpolation of NaN holes inside each row; edges stay NaN."""
    out = np.array(z, dtype=float, copy=True)
    for row in out:
        ok = np.isfinite(row)
        if ok.sum() < 2:
            continue
        idx = np.arange(len(row))
        first, last = idx[ok][0], idx[ok][-1]
        inside = (idx > first) & (idx < last) & ~ok
        row[inside] = np.interp(idx[inside], idx[ok], row[ok])
    return out


def despike(z, tolerance=0.10):
    """Blank out points that jump away from their neighbours along the strike axis.

    A single stale or one-sided quote shows up as a needle on the surface. A point is
    dropped when it differs from the median of its 5-point neighbourhood by more than
    `tolerance` (as a share of that median).
    """
    out = np.array(z, dtype=float, copy=True)
    for row in out:
        ok = np.flatnonzero(np.isfinite(row))
        if len(ok) < 5:
            continue
        vals = row[ok]
        padded = np.pad(vals, 2, mode="edge")
        med = np.median(np.lib.stride_tricks.sliding_window_view(padded, 5), axis=1)
        bad = np.abs(vals - med) > tolerance * med
        row[ok[bad]] = np.nan
    return out


def breakevens(grid, pnl):
    """Prices where the P&L curve crosses zero (linear interpolation)."""
    grid, pnl = np.asarray(grid, dtype=float), np.asarray(pnl, dtype=float)
    out = []
    for i in range(len(grid) - 1):
        a, b = pnl[i], pnl[i + 1]
        if a == 0:
            out.append(float(grid[i]))
        elif a * b < 0:
            out.append(float(grid[i] + (grid[i + 1] - grid[i]) * a / (a - b)))
    if len(pnl) and pnl[-1] == 0:
        out.append(float(grid[-1]))
    return out


def surface_figure(strikes, expiries, z, spot, today, height=560):
    """3-D implied volatility surface: strike x days to expiry x IV (%)."""
    if len(strikes) == 0 or len(expiries) == 0:
        return _empty("No implied volatility to show", height)
    days = _dte(expiries, today)
    fig = go.Figure(go.Surface(
        x=list(strikes), y=days, z=np.asarray(z, dtype=float) * 100,
        colorscale="Viridis", connectgaps=False,
        colorbar=dict(title="IV, %", thickness=12, len=0.6, tickfont=dict(color=TEXT)),
        contours=dict(z=dict(show=True, usecolormap=True, project_z=True, width=1)),
        hovertemplate="Strike %{x}<br>%{y} days<br>IV %{z:.1f}%<extra></extra>"))
    axis = dict(backgroundcolor=BG, gridcolor=GRID, zerolinecolor=GRID, color=TEXT)
    fig.update_layout(
        scene=dict(xaxis=dict(title="Strike", **axis),
                   yaxis=dict(title="Days to expiry", **axis),
                   zaxis=dict(title="Implied vol, %", **axis),
                   camera=dict(eye=dict(x=-1.45, y=-1.45, z=0.75), center=dict(x=0, y=0, z=-0.12)),
                   aspectratio=dict(x=1.5, y=1.2, z=0.75)),
        uirevision="surface")
    _style(fig, height=height)
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0))
    return fig


def smile_figure(smiles, spot, today, height=320):
    """IV by strike, one line per expiry. `smiles` = {expiry: DataFrame[strike, iv]}."""
    fig = go.Figure()
    for i, (expiry, df) in enumerate(smiles.items()):
        if len(df) == 0:
            continue
        fig.add_trace(go.Scatter(
            x=list(df["strike"]), y=list(df["iv"] * 100), mode="lines+markers",
            name=f"{(expiry - today).days}d ({expiry:%b %d})",
            line=dict(color=SERIES[i % len(SERIES)], width=2), marker=dict(size=4),
            hovertemplate="Strike %{x}<br>IV %{y:.1f}%<extra></extra>"))
    if not fig.data:
        return _empty("No implied volatility to show", height)
    fig.add_vline(x=spot, line=dict(color=MUTED, dash="dot", width=1))
    fig.update_xaxes(title="Strike")
    fig.update_yaxes(title="Implied vol, %")
    return _style(fig, "Volatility smile", height)


def term_figure(term, height=320):
    """At-the-money IV by days to expiry. `term` = DataFrame[expiry, dte, iv]."""
    if len(term) == 0:
        return _empty("No implied volatility to show", height)
    fig = go.Figure(go.Scatter(
        x=list(term["dte"]), y=list(term["iv"] * 100), mode="lines+markers",
        line=dict(color=ACCENT, width=2), marker=dict(size=6), name="ATM IV",
        hovertemplate="%{x} days<br>IV %{y:.1f}%<extra></extra>"))
    fig.update_xaxes(title="Days to expiry")
    fig.update_yaxes(title="At-the-money IV, %")
    return _style(fig, "Term structure", height)


def heat_figure(strikes, expiries, z, metric, spot, today, height=420):
    """Heat map of the chain: strike x expiry, colored by volume / open interest / spread."""
    if len(strikes) == 0 or len(expiries) == 0:
        return _empty("No quotes to show", height)
    z = np.asarray(z, dtype=float)
    shown = z * 100 if metric == "spread_pct" else z
    labels = [f"{(e - today).days}d · {e:%b %d}" for e in expiries]
    unit = "%" if metric == "spread_pct" else ""
    fig = go.Figure(go.Heatmap(
        x=[str(s if s % 1 else int(s)) for s in strikes], y=labels, z=shown,
        colorscale="Inferno" if metric != "spread_pct" else "Cividis",
        colorbar=dict(thickness=12, tickfont=dict(color=TEXT)), hoverongaps=False,
        hovertemplate="Strike %{x}<br>%{y}<br>%{z:,.1f}" + unit + "<extra></extra>"))
    nearest = int(np.argmin(np.abs(np.asarray(strikes, dtype=float) - spot)))
    fig.add_vline(x=nearest, line=dict(color=TEXT, dash="dot", width=1))
    fig.update_xaxes(title="Strike", type="category", nticks=20)
    fig.update_yaxes(type="category")
    return _style(fig, METRIC_LABELS.get(metric, metric), height)


def payoff_figure(grid, expiry_pnl, now_pnl, spot, height=360, strikes=None):
    """Position P&L against the underlying price: at expiry and today.

    Profit and loss zones are shaded; `strikes` inside the price range are marked.
    """
    grid = np.asarray(grid, dtype=float)
    expiry_pnl = np.asarray(expiry_pnl, dtype=float)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=list(grid), y=list(expiry_pnl), name="At expiry", mode="lines",
                             line=dict(color=ACCENT, width=2.5),
                             hovertemplate="Price %{x:.2f}<br>P&L $%{y:,.0f}<extra></extra>"))
    if now_pnl is not None:
        fig.add_trace(go.Scatter(x=list(grid), y=list(np.asarray(now_pnl, dtype=float)),
                                 name="Today", mode="lines",
                                 line=dict(color=AMBER, width=2, dash="dash"),
                                 hovertemplate="Price %{x:.2f}<br>P&L $%{y:,.0f}<extra></extra>"))
    for part, color in ((np.clip(expiry_pnl, 0, None), "rgba(46, 189, 133, 0.13)"),
                        (np.clip(expiry_pnl, None, 0), "rgba(246, 70, 93, 0.13)")):
        fig.add_trace(go.Scatter(x=list(grid), y=list(part), mode="lines", line=dict(width=0),
                                 fill="tozeroy", fillcolor=color, showlegend=False, hoverinfo="skip"))
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    for k in sorted({float(k) for k in (strikes or [])}):
        if not grid[0] <= k <= grid[-1]:
            continue
        fig.add_vline(x=k, line=dict(color=MUTED, dash="dash", width=1))
        fig.add_annotation(x=k, y=0.97, yref="paper", yanchor="top", xanchor="right", xshift=-2,
                           showarrow=False, textangle=-90, text=f"strike {k:g}",
                           font=dict(color=MUTED, size=11))
    for i, level in enumerate(breakevens(grid, expiry_pnl)):
        fig.add_vline(x=level, line=dict(color=GREEN, dash="dot", width=1))
        fig.add_annotation(x=level, y=0.02, yref="paper", yanchor="bottom", showarrow=False,
                           xanchor="right" if i % 2 == 0 else "left", xshift=-4 if i % 2 == 0 else 4,
                           text=f"breakeven {level:,.2f}", font=dict(color=GREEN, size=11))
    fig.add_vline(x=spot, line=dict(color=TEXT, dash="dot", width=1))
    fig.add_annotation(x=spot, y=1.0, yref="paper", yanchor="bottom", showarrow=False,
                       text=f"now {spot:,.2f}", font=dict(color=TEXT, size=11))
    fig.update_xaxes(title="Underlying price at expiry")
    fig.update_yaxes(title="Profit / loss, $", tickprefix="$", tickformat=",.0f")
    return _style(fig, height=height)


def price_figure(history, symbol, height=360):
    """Daily candles (or a close line when OHLC is missing) with volume-free layout."""
    if history is None or len(history) == 0:
        return _empty(f"No price history for {symbol}", height)
    x = list(history["date"])
    if {"open", "high", "low"} <= set(history.columns):
        trace = go.Candlestick(x=x, open=history["open"], high=history["high"],
                               low=history["low"], close=history["close"], name=symbol,
                               increasing_line_color=GREEN, decreasing_line_color=RED)
    else:
        trace = go.Scatter(x=x, y=list(history["close"]), mode="lines", name=symbol,
                           line=dict(color=ACCENT, width=2))
    fig = go.Figure(trace)
    if len(history) >= 20:
        average = history["close"].astype(float).rolling(20).mean()
        fig.add_trace(go.Scatter(x=x, y=list(average), mode="lines", name="20-day average",
                                 line=dict(color=AMBER, width=1.3),
                                 hovertemplate="20-day average $%{y:,.2f}<extra></extra>"))
    fig.update_xaxes(rangeslider_visible=False, rangebreaks=[dict(bounds=["sat", "mon"])])
    fig.update_yaxes(tickprefix="$")
    fig.update_layout(showlegend=False, uirevision=symbol)
    return _style(fig, height=height)


def _local(t):
    """Any timestamp (ISO text, aware or naive datetime) as naive local time for the x axis."""
    if isinstance(t, str):
        t = datetime.fromisoformat(t)
    if hasattr(t, "to_pydatetime"):
        t = t.to_pydatetime()
    return t.astimezone().replace(tzinfo=None) if t.tzinfo is not None else t


def _break_gaps(x, y):
    """Put a hole in the line where the market was closed, so nights are not drawn as straight lines."""
    if len(x) < 3:
        return x, y
    steps = [(b - a).total_seconds() for a, b in zip(x, x[1:])]
    usual = float(np.median(steps))
    out_x, out_y = [x[0]], [y[0]]
    for step, xi, yi in zip(steps, x[1:], y[1:]):
        if usual > 0 and step > 4 * usual:
            out_x.append(out_x[-1])
            out_y.append(None)
        out_x.append(xi)
        out_y.append(yi)
    return out_x, out_y


def hedge_figure(track, trades, strikes=(), height=420):
    """Underlying price since the position was opened, with every hedge trade marked.

    `track` = DataFrame[time, price] (may be empty), `trades` = the position's journal entries.
    Top panel: price, bought/sold share markers, open/close moments, strikes in range.
    Bottom panel: shares held by the hedge after each trade.
    """
    stock = [t for t in trades if t["instrument"] == "stock"]
    have_track = track is not None and len(track) > 0
    if not stock and not have_track:
        return _empty("No hedge trades yet. Use the hedge buttons or a re-hedge rule.", height)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.72, 0.28], vertical_spacing=0.06)
    stock_x = [_local(t["time"]) for t in stock]
    stock_y = [float(t["price"]) for t in stock]
    if have_track:
        price_x, price_y = [_local(t) for t in track["time"]], [float(p) for p in track["price"]]
        price_x, price_y = _break_gaps(price_x, price_y)
    else:
        price_x, price_y = stock_x, stock_y
    fig.add_trace(go.Scatter(x=price_x, y=price_y, mode="lines", name="Price",
                             line=dict(color=ACCENT, width=2),
                             hovertemplate="%{x|%b %d %H:%M}<br>$%{y:,.2f}<extra></extra>"), row=1, col=1)
    for name, sign, color, symbol in (("Bought shares", 1, GREEN, "triangle-up"),
                                      ("Sold shares", -1, RED, "triangle-down")):
        picked = [i for i, t in enumerate(stock) if np.sign(t["qty"]) == sign]
        fig.add_trace(go.Scatter(
            x=[stock_x[i] for i in picked], y=[stock_y[i] for i in picked], mode="markers", name=name,
            marker=dict(symbol=symbol, size=13, color=color, line=dict(color=BG, width=1)),
            customdata=[[stock[i]["qty"], stock[i]["reason"]] for i in picked],
            hovertemplate="%{customdata[0]:+,.1f} shares at $%{y:,.2f}<br>%{x|%b %d %H:%M} · "
                          "%{customdata[1]}<extra></extra>"), row=1, col=1)
    held = list(np.cumsum([float(t["qty"]) for t in stock]))
    held_x = list(stock_x)
    if held and price_x and price_x[-1] > held_x[-1]:
        held_x.append(price_x[-1])
        held.append(held[-1])
    fig.add_trace(go.Scatter(x=held_x, y=held, mode="lines", name="Shares held", line_shape="hv",
                             line=dict(color=AMBER, width=2), fill="tozeroy",
                             fillcolor="rgba(240, 185, 11, 0.10)",
                             hovertemplate="%{y:+,.1f} shares<extra></extra>"), row=2, col=1)
    for reason, label in (("open", "opened"), ("close", "closed")):
        moments = [t for t in trades if t["reason"] == reason]
        if moments:
            x = _local(moments[0]["time"])
            fig.add_shape(type="line", x0=x, x1=x, y0=0, y1=1, xref="x", yref="paper",
                          line=dict(color=TEXT, dash="dot", width=1))
            fig.add_annotation(x=x, y=1.0, xref="x", yref="paper", yanchor="bottom", showarrow=False,
                               text=label, font=dict(color=TEXT, size=11))
    if price_y:
        seen = [v for v in price_y + stock_y if v is not None]
        low, high = min(seen) * 0.97, max(seen) * 1.03
        for k in sorted({float(k) for k in strikes}):
            if low <= k <= high:
                fig.add_shape(type="line", x0=0, x1=1, y0=k, y1=k, xref="paper", yref="y",
                              line=dict(color=MUTED, dash="dash", width=1))
                fig.add_annotation(x=1.0, y=k, xref="paper", yref="y", xanchor="right", yanchor="bottom",
                                   showarrow=False, text=f"strike {k:g}", font=dict(color=MUTED, size=11))
    if not stock:
        fig.add_annotation(x=0.5, y=0.14, xref="paper", yref="paper", showarrow=False,
                           text="No hedge trades yet", font=dict(color=MUTED, size=12))
    fig.update_yaxes(title="Price", tickprefix="$", row=1, col=1)
    fig.update_yaxes(title="Hedge, shares", row=2, col=1)
    fig.update_layout(hovermode="closest")
    return _style(fig, height=height)


def pnl_bars_figure(option_pnl, hedge_pnl, costs, height=420):
    """Where a position's result comes from: options, hedge, costs and the total."""
    values = [option_pnl, hedge_pnl, costs]
    if any(v is None or not np.isfinite(v) for v in values):
        return _empty("No current quotes for this position", height)
    y = [float(option_pnl), float(hedge_pnl), -float(costs), float(option_pnl + hedge_pnl - costs)]
    fig = go.Figure(go.Bar(
        x=["Options", "Hedge", "Costs", "Total"], y=y,
        marker=dict(color=[GREEN if v >= 0 else RED for v in y]),
        text=[f"{'-' if v < 0 else '+'}${abs(v):,.0f}" for v in y], textposition="outside",
        textfont=dict(color=TEXT), cliponaxis=False,
        hovertemplate="%{x}: $%{y:,.2f}<extra></extra>"))
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.update_yaxes(title="Profit / loss, $", tickprefix="$", tickformat=",.0f")
    fig.update_layout(showlegend=False, bargap=0.45)
    return _style(fig, height=height)
