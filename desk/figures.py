"""Plotly figures for the desktop window. Pure functions: plain data in, figure out."""
from __future__ import annotations

import numpy as np
import plotly.graph_objects as go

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


def payoff_figure(grid, expiry_pnl, now_pnl, spot, height=360):
    """Position P&L against the underlying price: at expiry and today."""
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
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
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
    fig.update_xaxes(rangeslider_visible=False, rangebreaks=[dict(bounds=["sat", "mon"])])
    fig.update_yaxes(tickprefix="$")
    fig.update_layout(showlegend=False, uirevision=symbol)
    return _style(fig, height=height)
