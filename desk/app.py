"""OptionsLab Desk: the desktop window (Dash). All logic lives in desk.state / optionslab."""
from __future__ import annotations

import threading
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from dash import Dash, Input, Output, State, ctx, dash_table, dcc, html, no_update
from dash.dash_table.Format import Format, Scheme
from dash.exceptions import PreventUpdate

from desk import figures as fg
from desk import guide, strategies, views
from optionslab import chain, surface

REFRESH_SECONDS = 60
MIN_SURFACE_DAYS = 7
MAX_SPREAD = 0.5  # quotes wider than 50% of their price are left out of volatility charts
DEFAULT_SYMBOL = "SPY"
STATE_TEXT = {"REGULAR": "Market open", "PRE": "Pre-market", "PREPRE": "Pre-market",
              "POST": "After hours", "POSTPOST": "After hours", "CLOSED": "Market closed"}


# ---------- small building blocks ----------

def money(x, signed=False):
    if x is None or not np.isfinite(x):
        return "—"
    sign = "-" if x < 0 else ("+" if signed else "")
    return f"{sign}${abs(x):,.2f}"


def num(digits=2):
    return dict(type="numeric", format=Format(precision=digits, scheme=Scheme.fixed, group=","))


def col(name, cid, digits=None, **extra):
    c = {"name": name, "id": cid, **extra}
    if digits is not None:
        c.update(num(digits))
    return c


TABLE_STYLE = dict(
    style_as_list_view=True,
    style_header={"backgroundColor": fg.PANEL, "color": fg.MUTED, "fontWeight": "600",
                  "border": "none", "borderBottom": f"1px solid {fg.GRID}", "fontSize": "12px"},
    style_cell={"backgroundColor": fg.BG, "color": fg.TEXT, "border": "none",
                "borderBottom": f"1px solid {fg.GRID}", "fontSize": "13px", "padding": "6px 10px",
                "fontFamily": "Inter, Segoe UI, sans-serif", "textAlign": "right"},
    style_table={"overflowX": "auto"},
    css=[{"selector": ".dash-spreadsheet tr:hover td", "rule": f"background-color: {fg.PANEL} !important;"}],
)


def pnl_colors(columns):
    rules = []
    for c in columns:
        rules.append({"if": {"filter_query": f"{{{c}}} > 0", "column_id": c}, "color": fg.GREEN})
        rules.append({"if": {"filter_query": f"{{{c}}} < 0", "column_id": c}, "color": fg.RED})
    return rules


def table(tid, columns, conditional=(), **kw):
    opts = dict(TABLE_STYLE)
    opts.update(kw)
    left = [{"if": {"column_id": c["id"]}, "textAlign": "left"} for c in columns
            if c.get("type") != "numeric"]
    return dash_table.DataTable(id=tid, columns=columns, data=[], style_cell_conditional=left,
                                style_data_conditional=list(conditional), **opts)


def card(title, *children, cls=""):
    return html.Div([html.Div(title, className="card-title") if title else None, *children],
                    className=f"card {cls}")


def graph(gid, height):
    return dcc.Graph(id=gid, figure=fg._empty("Loading…", height), config={"displaylogo": False},
                     style={"height": f"{height}px"})


def bi(en, ru):
    """The same words in both languages; CSS shows the one chosen in the top bar."""
    return [html.Span(en, className="t-en"), html.Span(ru, className="t-ru")]


def md(text, cls=""):
    return html.Div([dcc.Markdown(text["en"], className="t-en md"), dcc.Markdown(text["ru"], className="t-ru md")],
                    className=cls)


def help_box(key):
    """The "?" under a chart or table: what it is and how to use it."""
    return html.Details([
        html.Summary([html.Span("?", className="q"),
                      *bi("What is this and how do I use it", "Что это и как этим пользоваться")]),
        md(guide.HELP[key], "help-text"),
    ], className="help", id=f"help-{key}")


def stat(label, sid):
    return html.Div([html.Div(label, className="stat-label"), html.Div("—", id=sid, className="stat-value")],
                    className="stat")


def field(label, control, hint=None):
    return html.Div([html.Label(label), control, html.Div(hint, className="hint") if hint else None],
                    className="field")


def rule_controls(prefix):
    return html.Div([
        field("Re-hedge rule", dcc.Dropdown(
            id=f"{prefix}-rule-type", clearable=False, value="none",
            options=[{"label": "Manual only", "value": "none"},
                     {"label": "Every N minutes", "value": "time"},
                     {"label": "When delta leaves a band", "value": "band"}])),
        field("N minutes / band in shares", dcc.Input(id=f"{prefix}-rule-param", type="number", value=30, min=1),
              "Runs only while this window is open and the market is open."),
    ], className="row")


def read_rule(kind, param):
    if kind == "time" and param:
        return {"type": "time", "every_minutes": float(param)}
    if kind == "band" and param:
        return {"type": "band", "band": float(param)}
    return None


# ---------- layout ----------

CHAIN_COLUMNS = [
    col("OI", "c_oi", 0), col("Volume", "c_volume", 0), col("Delta", "c_delta", 3), col("IV %", "c_iv", 1),
    col("Bid", "c_bid", 2), col("Ask", "c_ask", 2),
    col("Strike", "strike", 2),
    col("Bid", "p_bid", 2), col("Ask", "p_ask", 2), col("IV %", "p_iv", 1), col("Delta", "p_delta", 3),
    col("Volume", "p_volume", 0), col("OI", "p_oi", 0),
]
for _c in CHAIN_COLUMNS:
    _c["name"] = ["Strike" if _c["id"] == "strike" else ("Calls" if _c["id"].startswith("c_") else "Puts"),
                  _c["name"]]

LEG_COLUMNS = [
    col("Side", "side", presentation="dropdown", editable=True), col("Qty", "qty", 0, editable=True),
    col("Type", "kind"), col("Strike", "strike", 2), col("Expiry", "expiry"),
    col("Bid", "bid", 2), col("Ask", "ask", 2), col("IV %", "iv", 1), col("Delta", "delta", 3),
]

POSITION_COLUMNS = [
    col("#", "id", 0), col("Position", "name"), col("Ticker", "symbol"), col("Legs", "legs"),
    col("Option P&L", "option_pnl", 2), col("Hedge P&L", "hedge_pnl", 2), col("Costs", "costs", 2),
    col("Total P&L", "total_pnl", 2), col("Option delta", "delta", 1), col("Hedge shares", "hedge_shares", 1),
    col("Net delta", "net_delta", 1), col("Gamma", "gamma", 2), col("Theta / day", "theta", 2),
    col("Vega / 1%", "vega", 2), col("Hedge rule", "rule"),
]

LEG_DETAIL_COLUMNS = [
    col("Contract", "contract"), col("Type", "kind"), col("Strike", "strike", 2), col("Expiry", "expiry"),
    col("Qty", "qty", 0), col("Entry", "entry", 2), col("Now", "now", 2), col("P&L", "pnl", 2),
    col("IV %", "iv", 1), col("Delta", "delta", 1),
]

CLOSED_COLUMNS = [
    col("#", "id", 0), col("Position", "name"), col("Ticker", "symbol"), col("Legs", "legs"),
    col("Status", "status"), col("Closed", "closed_at"), col("Option P&L", "option_pnl", 2),
    col("Hedge P&L", "hedge_pnl", 2), col("Costs", "costs", 2), col("Total P&L", "total_pnl", 2),
]

TRADE_COLUMNS = [
    col("Time", "time"), col("Pos #", "position_id", 0), col("Ticker", "symbol"), col("What", "contract"),
    col("Qty", "qty", 2), col("Price", "price", 2), col("Cost", "cost", 2), col("Why", "reason"),
]


def market_tab():
    return html.Div([
        card(None, html.Div([
            dcc.RadioItems(id="period", value="6mo", inline=True, className="pills",
                           options=[{"label": l, "value": v} for l, v in
                                    [("1M", "1mo"), ("3M", "3mo"), ("6M", "6mo"), ("1Y", "1y"), ("5Y", "5y")]]),
        ], className="row"), graph("price-fig", 340), help_box(guide.GRAPH_HELP["price-fig"])),
        card("Option chain", html.Div([
            field("Expiry", dcc.Dropdown(id="chain-expiry", clearable=False)),
            field("Strikes around the price", dcc.Dropdown(
                id="chain-window", clearable=False, value=0.1,
                options=[{"label": "±5%", "value": 0.05}, {"label": "±10%", "value": 0.1},
                         {"label": "±20%", "value": 0.2}, {"label": "All", "value": 10}])),
            html.Div("Click an Ask to buy that option or a Bid to sell it — it goes to the Trade tab.",
                     className="hint grow"),
        ], className="row"), html.Div(id="chain-msg", className="msg"),
            table("chain-table", CHAIN_COLUMNS, merge_duplicate_headers=True, page_size=400,
                  fixed_rows={"headers": True}, style_table={"height": "520px", "overflowY": "auto"},
                  conditional=[
                      {"if": {"column_id": "strike"}, "backgroundColor": fg.PANEL, "fontWeight": "700",
                       "textAlign": "center"},
                      {"if": {"filter_query": "{atm} eq true"}, "borderTop": f"2px solid {fg.AMBER}"},
                      *[{"if": {"column_id": c}, "color": fg.RED, "cursor": "pointer"} for c in ("c_bid", "p_bid")],
                      *[{"if": {"column_id": c}, "color": fg.GREEN, "cursor": "pointer"} for c in ("c_ask", "p_ask")],
                  ]), help_box("chain")),
    ], className="tab-body")


def volatility_tab():
    return html.Div([
        card("Implied volatility surface — drag to rotate, scroll to zoom", html.Div([
            field("Strikes around the price", dcc.Dropdown(
                id="surf-window", clearable=False, value=0.15,
                options=[{"label": "±10%", "value": 0.1}, {"label": "±15%", "value": 0.15},
                         {"label": "±25%", "value": 0.25}, {"label": "±40%", "value": 0.4}])),
            field("Gaps", dcc.Checklist(id="surf-fill", value=["fill"],
                                        options=[{"label": " Clean bad quotes and fill gaps", "value": "fill"}])),
            html.Div("Built from out-of-the-money options: puts below the price, calls above. "
                     "Higher = the market pays more for protection there. Expiries under a week are shown "
                     "only on the smile chart below.", className="hint grow"),
        ], className="row"), graph("surface-fig", 560), help_box("surface")),
        html.Div([card(None, graph("smile-fig", 320), help_box("smile")),
                  card(None, graph("term-fig", 320), help_box("term"))], className="grid-2"),
        card("Chain heat map — where the activity is", html.Div([
            field("Show", dcc.Dropdown(id="heat-metric", clearable=False, value="open_interest",
                                       options=[{"label": v, "value": k} for k, v in fg.METRIC_LABELS.items()])),
            field("Options", dcc.Dropdown(id="heat-kind", clearable=False, value="both",
                                          options=[{"label": "Calls + puts", "value": "both"},
                                                   {"label": "Calls", "value": "call"},
                                                   {"label": "Puts", "value": "put"}])),
            html.Div("Not a real order book: free data has no depth of market. This shows what the "
                     "chain does publish — traded volume, open contracts and how wide the quotes are.",
                     className="hint grow"),
        ], className="row"), graph("heat-fig", 440), help_box("heat")),
    ], className="tab-body")


def trade_tab():
    return html.Div([
        html.Div([
            card("1 · Build a strategy", html.Div([
                field("Template", dcc.Dropdown(id="tpl", clearable=False, value="straddle", style={"width": "270px"},
                                               options=[{"label": v, "value": k}
                                                        for k, v in strategies.TEMPLATES.items()])),
                field("Direction", dcc.Dropdown(id="tpl-side", clearable=False, value="long",
                                                options=[{"label": "Long (buy)", "value": "long"},
                                                         {"label": "Short (sell)", "value": "short"}])),
                field("Expiry", dcc.Dropdown(id="tpl-expiry", clearable=False)),
            ], className="row"), html.Div([
                field("Contracts", dcc.Input(id="tpl-qty", type="number", value=1, min=1, step=1)),
                field("Wing distance, %", dcc.Input(id="tpl-width", type="number", value=5, min=0.5, step=0.5),
                      "For strangles and spreads."),
                html.Button("Build", id="tpl-build", className="btn primary"),
                html.Button("Clear", id="legs-clear", className="btn"),
            ], className="row end"), help_box("builder")),
            card("2 · Legs", html.Div("Change Side or Qty in the table, remove a leg with ×. "
                                     "Any option from the Market tab can be added by clicking its Bid or Ask.",
                                     className="hint"),
                 table("legs-table", LEG_COLUMNS, row_deletable=True, editable=False,
                       dropdown={"side": {"options": [{"label": s, "value": s} for s in ("Buy", "Sell")],
                                          "clearable": False}},
                       conditional=[{"if": {"filter_query": '{side} = "Buy"', "column_id": "side"}, "color": fg.GREEN},
                                    {"if": {"filter_query": '{side} = "Sell"', "column_id": "side"}, "color": fg.RED}]),
                 help_box("legs")),
            card("3 · Hedge and open", html.Div([
                field("Position name", dcc.Input(id="pos-name", type="text", placeholder="optional")),
                field("At open", dcc.Checklist(id="hedge-now", value=["yes"], options=[
                    {"label": " Delta-hedge with shares right away", "value": "yes"}])),
            ], className="row"), rule_controls("open"),
                html.Div([html.Button("Open virtual position", id="open-btn", className="btn primary big"),
                          html.Div(id="open-msg", className="msg grow")], className="row end"),
                help_box("hedge_open")),
        ], className="col"),
        html.Div([
            card("What you would get", html.Div([
                stat("Cost to open", "pv-cost"), stat("Max loss*", "pv-loss"), stat("Max profit*", "pv-profit"),
                stat("Delta, shares", "pv-delta"), stat("Theta / day", "pv-theta"), stat("Vega / 1%", "pv-vega"),
            ], className="stats"), graph("payoff-fig", 380),
                html.Div("* within the price range of the chart, options only, before any hedge. "
                         "Blue: profit at expiry. Yellow: profit today at the same implied volatility.",
                         className="hint"), html.Div(id="pv-msg", className="msg"), help_box("payoff")),
        ], className="col"),
    ], className="tab-body grid-2")


def positions_tab():
    return html.Div([
        card("Open positions", table("positions-table", POSITION_COLUMNS,
                                     conditional=pnl_colors(["option_pnl", "hedge_pnl", "total_pnl"])),
             html.Div(id="positions-empty", className="hint"), help_box("positions")),
        html.Div([
            card("Selected position", field("Position", dcc.Dropdown(id="pos-select", clearable=False)),
                 table("legs-detail", LEG_DETAIL_COLUMNS, conditional=pnl_colors(["pnl"])),
                 html.Div([
                     field("Shares", dcc.Input(id="hedge-shares", type="number", value=10, min=0)),
                     html.Button("Buy shares", id="hedge-buy", className="btn green"),
                     html.Button("Sell shares", id="hedge-sell", className="btn red"),
                     html.Button("Hedge to delta-neutral", id="hedge-neutral", className="btn primary"),
                 ], className="row end"), rule_controls("pos"),
                 html.Div([
                     html.Button("Save rule", id="rule-save", className="btn"),
                     dcc.ConfirmDialogProvider(html.Button("Close position", className="btn red"), id="close-confirm",
                                               message="Close this position at current quotes?"),
                     html.Div(id="action-msg", className="msg grow"),
                 ], className="row end"), help_box("selected")),
            card("Profit / loss of the selected position", graph("pos-payoff-fig", 380),
                 html.Div("Includes the current stock hedge and all costs paid so far.", className="hint"),
                 help_box("pos_payoff")),
        ], className="grid-2"),
        html.Div([
            card("Hedge trades on the price chart", graph("hedge-fig", 420),
                 html.Div("Triangles: where shares were bought (green) or sold (red) for the selected position. "
                          "Below: shares held by the hedge.", className="hint"), help_box("hedge_chart")),
            card("Where the result comes from", graph("pnl-fig", 420),
                 html.Div("Total = Options + Hedge − Costs, at current quotes.", className="hint"),
                 help_box("pnl_bars")),
        ], className="grid-2"),
        card("Closed and expired positions", table("closed-table", CLOSED_COLUMNS, page_size=10,
                                                   conditional=pnl_colors(["option_pnl", "hedge_pnl", "total_pnl"])),
             help_box("closed")),
        card("Trade journal", table("trades-table", TRADE_COLUMNS, page_size=15), help_box("journal")),
        card("Account", html.Div([
            field("Starting cash, $", dcc.Input(id="reset-cash", type="number", value=100000, min=1000, step=1000)),
            dcc.ConfirmDialogProvider(html.Button("Reset account", className="btn red"), id="reset-confirm",
                                      message="Delete all virtual positions and history and start over?"),
            html.Div("Options: buy at ask, sell at bid, $0.65 per contract. Shares: price ± 0.01% and $0.005 "
                     "per share. Expired options settle in cash at the closing price.", className="hint grow"),
        ], className="row end"), help_box("account")),
    ], className="tab-body")


def guide_tab():
    def sections(items):
        return [html.Div([html.H3(bi(s["title"]["en"], s["title"]["ru"])), md(s["text"])], className="section")
                for s in items]

    return html.Div([
        card(bi("How to use the app", "Как пользоваться приложением"), *sections(guide.HOWTO), cls="guide"),
        card(bi("Options in ten minutes", "Опционы за десять минут"), *sections(guide.THEORY), cls="guide"),
    ], className="tab-body grid-2")


def tour_panel():
    return html.Div([
        html.Div([html.Div(id="tour-count", className="tour-count"), html.Div(className="grow"),
                  html.Button("×", id="tour-close", className="tour-x", title="Close")], className="tour-head"),
        html.Div(id="tour-body", className="tour-body"),
        html.Div([html.Button(bi("Back", "Назад"), id="tour-back", className="btn"),
                  html.Div(className="grow"),
                  html.Button(bi("Next", "Дальше"), id="tour-next", className="btn primary")],
                 className="tour-foot"),
    ], id="tour", className="tour hidden")


def layout(desk):
    return html.Div([
        dcc.Interval(id="timer", interval=REFRESH_SECONDS * 1000),
        dcc.Store(id="rev-data"), dcc.Store(id="rev-open"), dcc.Store(id="rev-act"),
        dcc.Store(id="tour-step", storage_type="local", data=0),  # -1 once the tour was closed
        tour_panel(),
        html.Div([
            html.Div([html.Span("Options", className="logo-a"), html.Span("Lab", className="logo-b"),
                      html.Span("Desk", className="logo-c")], className="logo"),
            dcc.Dropdown(id="ticker", value=DEFAULT_SYMBOL, clearable=False, className="ticker",
                         placeholder="Search a ticker or company…",
                         options=[{"label": DEFAULT_SYMBOL, "value": DEFAULT_SYMBOL}]),
            html.Div([html.Div("—", id="spot", className="spot"), html.Div("", id="market-state", className="state")],
                     className="quote"),
            html.Button("Refresh", id="refresh", className="btn"),
            html.Div(className="grow"),
            stat("Equity", "acc-equity"), stat("Cash", "acc-cash"), stat("Total P&L", "acc-pnl"),
            stat("Open positions", "acc-open"),
            dcc.RadioItems(id="lang", value="en", inline=True, className="pills", persistence=True,
                           persistence_type="local",
                           options=[{"label": "EN", "value": "en"}, {"label": "RU", "value": "ru"}]),
            html.Button(bi("Tour", "Тур"), id="tour-open", className="btn"),
        ], className="topbar"),
        html.Div(desk.notice or "", id="status", className="status"),
        dcc.Tabs(id="tabs", value="market", className="tabs", parent_className="tabs-wrap", children=[
            dcc.Tab(label="Market", value="market", children=market_tab(), className="tab", selected_className="tab on"),
            dcc.Tab(label="Volatility", value="vol", children=volatility_tab(), className="tab",
                    selected_className="tab on"),
            dcc.Tab(label="Trade", value="trade", children=trade_tab(), className="tab", selected_className="tab on"),
            dcc.Tab(label="Positions", value="positions", children=positions_tab(), className="tab",
                    selected_className="tab on"),
            dcc.Tab(label="Guide", value="guide", children=guide_tab(), className="tab", selected_className="tab on"),
        ]),
        html.Div("Virtual money only. Quotes: Yahoo Finance, delayed about 15 minutes. "
                 "An educational tool, not trading advice.", className="footer"),
    ], className="app lang-en", id="root")


# ---------- app ----------

def build_app(desk, search=chain.search_tickers):
    app = Dash(__name__, assets_folder=str(Path(__file__).parent / "assets"), title="OptionsLab Desk",
               update_title=None, suppress_callback_exceptions=True)
    app.layout = layout(desk)
    lock = threading.RLock()

    app.clientside_callback("function(lang) { return 'app lang-' + (lang || 'en'); }",
                            Output("root", "className"), Input("lang", "value"))

    @app.callback(Output("tour-step", "data"),
                  Input("tour-next", "n_clicks"), Input("tour-back", "n_clicks"),
                  Input("tour-close", "n_clicks"), Input("tour-open", "n_clicks"),
                  State("tour-step", "data"), prevent_initial_call=True)
    def tour_nav(_next, _back, _close, _open, step):
        action = {"tour-next": "next", "tour-back": "back", "tour-close": "close",
                  "tour-open": "open"}.get(ctx.triggered_id)
        if action is None:
            raise PreventUpdate
        return guide.tour_move(step, action, len(guide.TOUR))

    @app.callback(Output("tour", "className"), Output("tour-body", "children"),
                  Output("tour-count", "children"), Output("tour-next", "children"),
                  Output("tabs", "value"), Input("tour-step", "data"))
    def tour_show(step):
        step = 0 if step is None else int(step)
        if not 0 <= step < len(guide.TOUR):
            return "tour hidden", no_update, no_update, no_update, no_update
        item = guide.TOUR[step]
        last = step == len(guide.TOUR) - 1
        body = [html.H3(bi(item["title"]["en"], item["title"]["ru"])), md(item["text"])]
        return ("tour", body, f"{step + 1} / {len(guide.TOUR)}",
                bi("Done", "Готово") if last else bi("Next", "Дальше"), item["tab"])

    def expiry_options(snap):
        today = snap.asof.date()
        return [{"label": f"{e:%d %b %Y} · {(e - today).days}d", "value": e.isoformat()}
                for e in sorted(snap.quotes["expiry"].unique())]

    def pick(options, current, prefer_days=30, today=None):
        values = [o["value"] for o in options]
        if current in values:
            return current
        if not values:
            return None
        if today is None:
            return values[0]
        return min(values, key=lambda v: abs((date.fromisoformat(v) - today).days - prefer_days))

    # --- ticker search ---
    @app.callback(Output("ticker", "options"), Input("ticker", "search_value"), State("ticker", "value"))
    def search_tickers(text, current):
        if not text or len(text.strip()) < 1:
            raise PreventUpdate
        hits = search(text)
        options = [{"label": f"{h['symbol']} — {h['name']}", "value": h["symbol"]} for h in hits]
        typed = text.strip().upper()
        if typed not in {o["value"] for o in options}:
            options.insert(0, {"label": typed, "value": typed})
        if current and current not in {o["value"] for o in options}:
            options.append({"label": current, "value": current})
        return options

    # --- data loading: symbol change, timer, refresh button ---
    @app.callback(Output("rev-data", "data"), Output("status", "children"),
                  Input("ticker", "value"), Input("timer", "n_intervals"), Input("refresh", "n_clicks"),
                  State("rev-data", "data"))
    def load(symbol, _n, _clicks, rev):
        symbol = (symbol or DEFAULT_SYMBOL).upper()
        messages = [desk.notice] if desk.notice else []
        with lock:
            first = rev is None
            if ctx.triggered_id == "ticker" and not first and desk.peek(symbol) is None:
                try:
                    desk.snapshot(symbol)
                except chain.NoOptionsError:
                    messages.append(f"{symbol} has no listed options. Try another ticker.")
                except chain.ChainError as exc:
                    messages.append(f"Could not load {symbol}: check the internet connection. ({exc})")
            elif ctx.triggered_id != "ticker" or first:
                report = desk.tick(watch=symbol)
                for sym, err in report["errors"].items():
                    old = desk.peek(sym)
                    kept = f" Showing data from {old.asof.astimezone():%H:%M}." if old else ""
                    messages.append(f"{sym}: no fresh data ({err}).{kept}")
                if report["trades"]:
                    messages.append(f"Auto-hedge made {len(report['trades'])} trade(s).")
                if report["settled"]:
                    messages.append(f"{len(report['settled'])} position(s) expired and were settled.")
        return {"symbol": symbol, "n": (rev or {}).get("n", 0) + 1}, " · ".join(messages)

    # --- header ---
    @app.callback(Output("spot", "children"), Output("market-state", "children"),
                  Output("acc-equity", "children"), Output("acc-cash", "children"),
                  Output("acc-pnl", "children"), Output("acc-pnl", "className"), Output("acc-open", "children"),
                  Input("rev-data", "data"), Input("rev-open", "data"), Input("rev-act", "data"))
    def header(rev, _a, _b):
        if not rev:
            raise PreventUpdate
        with lock:
            snap = desk.peek(rev["symbol"])
            s = desk.summary()
            n_open = sum(p.status == "open" for p in desk.account.positions)
        spot = f"{rev['symbol']}  ${snap.spot:,.2f}" if snap else f"{rev['symbol']}  —"
        state = ""
        if snap:
            state = (f"{STATE_TEXT.get(snap.market_state, snap.market_state or 'Unknown')} · "
                     f"quote time {snap.asof.astimezone():%d %b %H:%M}")
        pnl = s["total_pnl"]
        cls = "stat-value " + ("up" if pnl > 0 else "down" if pnl < 0 else "")
        return spot, state, money(s["equity"]), money(s["cash"]), money(pnl, signed=True), cls, str(n_open)

    # --- market tab ---
    @app.callback(Output("price-fig", "figure"), Input("rev-data", "data"), Input("period", "value"))
    def price(rev, period):
        if not rev:
            raise PreventUpdate
        return fg.price_figure(desk.history(rev["symbol"], period), rev["symbol"], 340)

    @app.callback(Output("chain-expiry", "options"), Output("chain-expiry", "value"),
                  Output("tpl-expiry", "options"), Output("tpl-expiry", "value"),
                  Input("rev-data", "data"), State("chain-expiry", "value"), State("tpl-expiry", "value"))
    def expiries(rev, chain_value, tpl_value):
        if not rev:
            raise PreventUpdate
        snap = desk.peek(rev["symbol"])
        if snap is None:
            return [], None, [], None
        options, today = expiry_options(snap), snap.asof.date()
        return options, pick(options, chain_value, 30, today), options, pick(options, tpl_value, 30, today)

    @app.callback(Output("chain-table", "data"), Input("chain-expiry", "value"), Input("chain-window", "value"),
                  Input("rev-data", "data"))
    def chain_table(expiry, window, rev):
        snap = desk.peek(rev["symbol"]) if rev else None
        if snap is None or not expiry:
            return []
        return views.chain_rows(snap, date.fromisoformat(expiry), window or 0.1)

    # --- volatility tab ---
    @app.callback(Output("surface-fig", "figure"), Output("smile-fig", "figure"), Output("term-fig", "figure"),
                  Input("rev-data", "data"), Input("surf-window", "value"), Input("surf-fill", "value"))
    def volatility(rev, window, fill):
        snap = desk.peek(rev["symbol"]) if rev else None
        if snap is None:
            empty = fg._empty("No option data")
            return empty, empty, empty
        today, w = snap.asof.date(), window or 0.15
        quotes = snap.quotes[snap.quotes["dte"] >= 1]  # same-day quotes are too noisy
        if fill:  # quotes with a very wide bid/ask give meaningless implied vols
            quotes = quotes[~(quotes["spread_pct"] > MAX_SPREAD)]
        strikes, exps, z = surface.iv_grid(quotes, snap.spot, (1 - w, 1 + w))
        if fill:
            z = fg.fill_gaps(fg.despike(z))
        picked = sorted(set(np.linspace(0, len(exps) - 1, min(5, len(exps))).round().astype(int))) if exps else []
        smiles = {}
        for i in picked:
            ok = np.isfinite(z[i])
            smiles[exps[i]] = pd.DataFrame({"strike": np.asarray(strikes)[ok], "iv": z[i][ok]})
        term = surface.term_structure(quotes, snap.spot)
        # Options expiring within a week have extreme, jumpy vols at the wings; they stay on
        # the smile chart but are left off the surface so its shape remains readable.
        later = [i for i, e in enumerate(exps) if (e - today).days >= MIN_SURFACE_DAYS]
        if len(later) >= 3:
            exps, z = [exps[i] for i in later], z[later]
        return (fg.surface_figure(strikes, exps, z, snap.spot, today, 560),
                fg.smile_figure(smiles, snap.spot, today, 320), fg.term_figure(term, 320))

    @app.callback(Output("heat-fig", "figure"), Input("rev-data", "data"), Input("heat-metric", "value"),
                  Input("heat-kind", "value"), Input("surf-window", "value"))
    def heat(rev, metric, kind, window):
        snap = desk.peek(rev["symbol"]) if rev else None
        if snap is None:
            return fg._empty("No option data")
        w = window or 0.15
        near = snap.quotes[np.abs(snap.quotes["strike"] / snap.spot - 1) <= w]
        strikes, exps, z = surface.heat_grid(near, metric, kind)
        if len(exps) > 1:  # strikes listed for only a few expiries would stripe the map
            common = np.isfinite(z).mean(axis=0) >= 0.4
            strikes, z = strikes[common], z[:, common]
        return fg.heat_figure(strikes, exps, z, metric, snap.spot, snap.asof.date(), 440)

    # --- trade tab: the ticket (legs table is the state) ---
    @app.callback(Output("legs-table", "data"), Output("chain-msg", "children"), Output("pv-msg", "children"),
                  Input("tpl-build", "n_clicks"), Input("legs-clear", "n_clicks"),
                  Input("chain-table", "active_cell"), Input("ticker", "value"),
                  State("chain-table", "derived_viewport_data"), State("legs-table", "data"),
                  State("tpl", "value"), State("tpl-side", "value"), State("tpl-expiry", "value"),
                  State("tpl-qty", "value"), State("tpl-width", "value"), prevent_initial_call=True)
    def ticket(_build, _clear, cell, symbol, chain_data, rows, tpl, side, expiry, qty, width):
        trigger = ctx.triggered_id
        if trigger in ("legs-clear", "ticker"):
            return [], "", ""
        snap = desk.peek(symbol or DEFAULT_SYMBOL)
        if snap is None:
            return no_update, "", "No option data for this ticker yet."
        if trigger == "tpl-build":
            try:
                legs = strategies.build_legs(tpl, snap.quotes, snap.spot, date.fromisoformat(expiry), side=side,
                                             qty=int(qty or 1), width=float(width or 5) / 100)
            except (ValueError, TypeError) as exc:
                return no_update, "", str(exc)
            return views.leg_rows(snap, legs), "", ""
        if trigger == "chain-table" and cell and chain_data:
            column, row = cell["column_id"], chain_data[cell["row"]]
            if column[2:] not in ("bid", "ask"):
                raise PreventUpdate
            contract = row.get(column[0] + "_contract")
            if not contract:
                raise PreventUpdate
            legs = [leg for leg in views.legs_from_rows(rows) if leg[0] != contract]
            legs.append((contract, 1 if column.endswith("ask") else -1))
            verb = "Buy" if column.endswith("ask") else "Sell"
            kind = "call" if column[0] == "c" else "put"
            return views.leg_rows(snap, legs), f"Added to the Trade tab: {verb} 1 {kind} {row['strike']:g}.", ""
        raise PreventUpdate

    @app.callback(Output("payoff-fig", "figure"), Output("pv-cost", "children"), Output("pv-loss", "children"),
                  Output("pv-profit", "children"), Output("pv-delta", "children"), Output("pv-theta", "children"),
                  Output("pv-vega", "children"),
                  Input("legs-table", "data"), Input("rev-data", "data"))
    def preview(rows, rev):
        blank = (fg._empty("Build a strategy to see its profit and loss", 380),) + ("—",) * 6
        legs = views.legs_from_rows(rows)
        if not rev or not legs:
            return blank
        try:
            with lock:
                p = desk.preview(rev["symbol"], legs, span=None)
        except Exception as exc:  # missing quote, unknown contract after a ticker change, ...
            return (fg._empty(f"Cannot price this ticket: {exc}", 380),) + ("—",) * 6
        cost = money(p["cost"]) if p["cost"] >= 0 else f"{money(-p['cost'])} credit"
        strikes = [r.get("strike") for r in rows or [] if r.get("strike")]
        return (fg.payoff_figure(p["grid"], p["expiry"], p["now"], p["spot"], 380, strikes=strikes), cost,
                money(p["max_loss"]), money(p["max_profit"]), f"{p['delta']:+,.1f}",
                money(p["theta"] / 365, signed=True), money(p["vega"] / 100, signed=True))

    @app.callback(Output("rev-open", "data"), Output("open-msg", "children"),
                  Output("legs-table", "data", allow_duplicate=True),
                  Input("open-btn", "n_clicks"),
                  State("legs-table", "data"), State("ticker", "value"), State("pos-name", "value"),
                  State("hedge-now", "value"), State("open-rule-type", "value"), State("open-rule-param", "value"),
                  State("tpl", "value"), State("tpl-side", "value"), State("rev-open", "data"),
                  prevent_initial_call=True)
    def open_position(_n, rows, symbol, name, hedge_now, rule_type, rule_param, tpl, side, rev):
        legs = views.legs_from_rows(rows)
        if not legs:
            return no_update, "Add at least one leg first.", no_update
        try:
            with lock:
                pos = desk.open(symbol, legs, name=(name or "").strip() or None,
                                hedge_rule=read_rule(rule_type, rule_param), hedge_now=bool(hedge_now))
        except Exception as exc:
            return no_update, f"Not opened: {exc}", no_update
        hedge = f", hedged with {pos.hedge_shares:+,.1f} shares" if pos.hedge_shares else ""
        return (rev or 0) + 1, f"Opened position #{pos.id} “{pos.name}”{hedge}. See the Positions tab.", []

    # --- positions tab ---
    @app.callback(Output("positions-table", "data"), Output("positions-empty", "children"),
                  Output("closed-table", "data"), Output("trades-table", "data"),
                  Output("pos-select", "options"), Output("pos-select", "value"),
                  Input("rev-data", "data"), Input("rev-open", "data"), Input("rev-act", "data"),
                  State("pos-select", "value"))
    def positions(_a, _b, _c, selected):
        with lock:
            rows = views.position_rows(desk)
            closed, trades = views.closed_rows(desk), views.trade_rows(desk)
        options = [{"label": f"#{r['id']} {r['name']} · {r['symbol']}", "value": r["id"]} for r in rows]
        ids = [r["id"] for r in rows]
        value = selected if selected in ids else (ids[-1] if ids else None)
        empty = "" if rows else "No open positions yet. Build one on the Trade tab."
        return rows, empty, closed, trades, options, value

    @app.callback(Output("legs-detail", "data"), Output("pos-payoff-fig", "figure"),
                  Output("hedge-fig", "figure"), Output("pnl-fig", "figure"),
                  Output("pos-rule-type", "value"), Output("pos-rule-param", "value"),
                  Input("pos-select", "value"), Input("rev-data", "data"), Input("rev-act", "data"))
    def position_detail(pos_id, _a, _b):
        nothing = ([], fg._empty("Select a position", 380), fg._empty("Select a position", 420),
                   fg._empty("Select a position", 420), no_update, no_update)
        if pos_id is None:
            return nothing
        try:
            with lock:
                legs = views.leg_detail_rows(desk, pos_id)
                pos = desk._pos(pos_id)
                rule = pos.hedge_rule or {}
                strikes = [leg.strike for leg in pos.legs]
                try:
                    p = desk.payoff(pos_id, span=None)
                    fig = fg.payoff_figure(p["grid"], p["expiry"], p["now"], p["spot"], 380, strikes=strikes)
                except Exception as exc:
                    fig = fg._empty(f"Cannot draw the payoff: {exc}", 380)
                try:
                    hedge = fg.hedge_figure(desk.track(pos_id), desk.position_trades(pos_id), strikes, 420)
                except Exception as exc:
                    hedge = fg._empty(f"Cannot draw the hedge chart: {exc}", 420)
                row = next((r for r in views.position_rows(desk) if r["id"] == pos_id), None)
                bars = fg.pnl_bars_figure(row["option_pnl"], row["hedge_pnl"], row["costs"], 420) if row \
                    else fg._empty("No current quotes for this position", 420)
        except Exception:
            return nothing
        keep_rule = ctx.triggered_id != "pos-select"
        return (legs, fig, hedge, bars, no_update if keep_rule else rule.get("type", "none"),
                no_update if keep_rule else rule.get("every_minutes", rule.get("band", 30)))

    @app.callback(Output("rev-act", "data"), Output("action-msg", "children"),
                  Input("hedge-buy", "n_clicks"), Input("hedge-sell", "n_clicks"), Input("hedge-neutral", "n_clicks"),
                  Input("rule-save", "n_clicks"), Input("close-confirm", "submit_n_clicks"),
                  Input("reset-confirm", "submit_n_clicks"),
                  State("pos-select", "value"), State("hedge-shares", "value"), State("pos-rule-type", "value"),
                  State("pos-rule-param", "value"), State("reset-cash", "value"), State("rev-act", "data"),
                  prevent_initial_call=True)
    def act(_1, _2, _3, _4, _5, _6, pos_id, shares, rule_type, rule_param, reset_cash, rev):
        trigger = ctx.triggered_id
        try:
            with lock:
                if trigger == "reset-confirm":
                    desk.reset(reset_cash)
                    message = "Account reset."
                elif pos_id is None:
                    return no_update, "Select a position first."
                elif trigger in ("hedge-buy", "hedge-sell"):
                    if not shares or shares <= 0:
                        return no_update, "Enter a positive number of shares."
                    desk.hedge(pos_id, shares if trigger == "hedge-buy" else -shares)
                    message = f"{'Bought' if trigger == 'hedge-buy' else 'Sold'} {shares:g} shares."
                elif trigger == "hedge-neutral":
                    before = desk._pos(pos_id).hedge_shares
                    desk.hedge_neutral(pos_id)
                    change = desk._pos(pos_id).hedge_shares - before
                    message = f"Traded {change:+,.1f} shares; the position is delta-neutral." if change \
                        else "Already delta-neutral."
                elif trigger == "rule-save":
                    rule = read_rule(rule_type, rule_param)
                    desk.set_rule(pos_id, rule)
                    message = f"Hedge rule: {views.rule_text(rule)}."
                elif trigger == "close-confirm":
                    desk.close(pos_id)
                    message = f"Position #{pos_id} closed."
                else:
                    raise PreventUpdate
        except PreventUpdate:
            raise
        except Exception as exc:
            return no_update, f"Not done: {exc}"
        return (rev or 0) + 1, message

    return app
