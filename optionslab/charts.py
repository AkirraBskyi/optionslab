"""Plotly figure builders for the OptionsLab app. Pure functions, no streamlit."""
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ACCENT = "#2f6fed"
GREEN = "#2e9e6b"
RED = "#d64545"
DARK = "#2b2f3a"
GREY = "#8a93a3"
ORANGE = "#e08a2c"
GRID = "#e6e9ef"


def _style(fig, title=None, xtitle=None, ytitle=None, height=340):
    """Shared look: white template, tight margins, unified hover, legend on top."""
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, x=0, font=dict(size=15)) if title else None,
        height=height,
        margin=dict(l=10, r=10, t=60 if title else 40, b=10),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig.update_xaxes(title_text=xtitle, gridcolor=GRID)
    fig.update_yaxes(title_text=ytitle, gridcolor=GRID)
    return fig


def _trade_points(result, trade_type):
    frame, trades = result.frame, result.trades
    sel = trades[trades["type"] == trade_type]
    return frame.index[sel["bar"].to_numpy()], sel["price"].to_numpy()


def price_chart(result):
    fig = go.Figure()
    fig.add_scatter(x=result.frame.index, y=result.frame["spot"], name="Stock price",
                    mode="lines", line=dict(color=DARK, width=1.6))
    x, y = _trade_points(result, "hedge")
    fig.add_scatter(x=x, y=y, name="Hedge trade", mode="markers",
                    marker=dict(color=ACCENT, size=5, opacity=0.35))
    x, y = _trade_points(result, "open_option")
    fig.add_scatter(x=x, y=y, name="Option opened", mode="markers",
                    marker=dict(color=ORANGE, size=11, symbol="diamond",
                                line=dict(color="white", width=1)))
    return _style(fig, "Stock price and trades", None, "Price, $")


def option_chart(result):
    f = result.frame
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_scatter(x=f.index, y=f["option_value"], name="Option value", mode="lines",
                    line=dict(color=ORANGE, width=1.8), secondary_y=False)
    fig.add_scatter(x=f.index, y=f["delta"], name="Option delta", mode="lines",
                    line=dict(color=ACCENT, width=1.4), secondary_y=True)
    fig.add_scatter(x=f.index, y=f["hedge_shares"], name="Hedge shares", mode="lines",
                    line=dict(color=GREY, width=1.4, dash="dot"), secondary_y=True)
    _style(fig, "Option value, delta and hedge")
    fig.update_yaxes(title_text="Option value, $", secondary_y=False)
    fig.update_yaxes(title_text="Shares", secondary_y=True, showgrid=False)
    return fig


def pnl_chart(result):
    f = result.frame
    fig = go.Figure()
    fig.add_scatter(x=f.index, y=f["pnl"], name="Total P&L", mode="lines",
                    line=dict(color=ACCENT, width=2))
    fig.add_hline(y=0, line=dict(color=GREY, width=1, dash="dash"))
    return _style(fig, "Cumulative P&L", None, "P&L, $")


def breakdown_chart(summary):
    names = ["Option", "Stock hedge", "Carry", "Costs", "Total"]
    values = [summary["option_pnl"], summary["hedge_pnl"], summary["carry"],
              -summary["costs"], summary["total_pnl"]]
    colors = [GREEN if v >= 0 else RED for v in values[:4]] + [DARK]
    fig = go.Figure(go.Bar(x=names, y=values, marker_color=colors,
                           text=[f"-${-v:,.0f}" if v < 0 else f"${v:,.0f}" for v in values], textposition="outside",
                           cliponaxis=False, showlegend=False))
    _style(fig, "Where the P&L comes from", None, "P&L, $")
    fig.update_layout(hovermode="closest")
    return fig


def histogram_chart(pnl, summary):
    fig = go.Figure(go.Histogram(x=np.asarray(pnl), nbinsx=40, marker_color=ACCENT,
                                 opacity=0.8, showlegend=False))
    fig.add_vline(x=0, line=dict(color=DARK, width=1.2), annotation_text="zero",
                  annotation_position="top left")
    fig.add_vline(x=summary["mean"], line=dict(color=ORANGE, width=1.6, dash="dash"),
                  annotation_text=f"mean ${summary['mean']:,.0f}",
                  annotation_position="top right")
    _style(fig, "P&L across paths", "Final P&L, $", "Paths")
    fig.update_layout(hovermode="closest", bargap=0.05)
    return fig


def paths_chart(paths, max_lines=50):
    fig = go.Figure()
    for p in np.asarray(paths)[:max_lines]:
        fig.add_scatter(y=p, mode="lines", line=dict(color=ACCENT, width=0.8),
                        opacity=0.3, showlegend=False, hoverinfo="skip")
    _style(fig, "Simulated stock paths", "Trading day", "Price, $")
    fig.update_layout(hovermode=False)
    return fig


def realized_vol(spot, window=21):
    """Annualised std of the last `window` log returns; NaN for the first `window` bars."""
    spot = np.asarray(spot, dtype=float)
    out = np.full(spot.size, np.nan)
    rets = np.diff(np.log(spot))
    for t in range(window, spot.size):
        out[t] = rets[t - window:t].std(ddof=1) * np.sqrt(252)
    return out


def vol_chart(dates, spot, iv, window=21):
    iv = np.broadcast_to(np.asarray(iv, dtype=float), np.asarray(spot).shape)
    fig = go.Figure()
    fig.add_scatter(x=dates, y=iv * 100, name="Implied vol (VIX)", mode="lines",
                    line=dict(color=ORANGE, width=1.6))
    fig.add_scatter(x=dates, y=realized_vol(spot, window) * 100,
                    name=f"Realized vol ({window}d)", mode="lines",
                    line=dict(color=ACCENT, width=1.6))
    return _style(fig, "Implied vs realized volatility", None, "Annualised vol, %")
