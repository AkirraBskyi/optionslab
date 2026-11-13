"""OptionsLab: Streamlit interface for studying delta hedging."""
from datetime import date

import streamlit as st

from optionslab import charts, data
from optionslab.engine import HedgeConfig, run_hedge
from optionslab.sim import SimParams, run_simulation

LABELS = {"call": "Call", "put": "Put", "straddle": "Straddle (call + put)",
          "long": "Long (buy)", "short": "Short (sell)",
          "single": "Single option", "rolling": "Rolling (reopen at expiry)",
          "time": "Every N bars", "band": "When delta drifts (band)"}


def label(value):
    return LABELS.get(value, value)


def money(x):
    return f"-${-x:,.0f}" if x < -0.5 else f"${abs(x):,.0f}"


def show(fig, key):
    st.plotly_chart(fig, width="stretch", key=key)


def sidebar_config():
    """Strategy settings shared by both tabs, returned as a HedgeConfig."""
    sb = st.sidebar
    sb.header("Strategy")
    kind = sb.selectbox("Option", ["call", "put", "straddle"], key="cfg_kind", format_func=label,
                        help="Call gains when the stock rises, put when it falls; "
                             "a straddle is both at the same strike.")
    side = sb.selectbox("Position", ["long", "short"], key="cfg_side", format_func=label,
                        help="Long: you bought the option. Short: you sold it.")
    contracts = sb.number_input("Contracts", min_value=1, value=1, step=1, key="cfg_contracts",
                                help="One contract covers 100 shares.")
    moneyness = sb.number_input("Strike / spot", min_value=0.5, max_value=1.5, value=1.0,
                                step=0.01, key="cfg_moneyness",
                                help="1.00 = strike at today's price; above 1 = strike higher than the price.")
    tenor = sb.number_input("Days to expiry", min_value=1, max_value=365, value=30, step=1,
                            key="cfg_tenor", help="Calendar days from opening until the option expires.")
    mode = sb.selectbox("Mode", ["single", "rolling"], key="cfg_mode", format_func=label,
                        help="Single: one option, held until expiry. Rolling: open a new one each time it expires.")
    rehedge = sb.selectbox("Rehedge rule", ["time", "band"], key="cfg_rehedge", format_func=label,
                           help="When to trade stock to bring the position back to delta-neutral.")
    every, band = 1, 5.0
    if rehedge == "time":
        every = sb.number_input("Rehedge every N bars", min_value=1, value=1, step=1,
                                key="cfg_rehedge_every", help="1 = hedge on every bar (every day).")
    else:
        band = sb.number_input("Delta band (shares per contract)", min_value=0.0, value=5.0,
                               key="cfg_delta_band",
                               help="Hedge only when leftover delta exceeds this many shares per contract.")
    with sb.expander("Rates & costs"):
        r = st.number_input("Interest rate, %", value=4.0, step=0.1, key="cfg_r",
                            help="Yearly rate earned or paid on cash.")
        q = st.number_input("Dividend yield, %", value=1.3, step=0.1, key="cfg_q",
                            help="Yearly dividends paid by the stock; you receive them on shares you hold.")
        comm = st.number_input("Stock commission, $/share", value=0.005, step=0.001, format="%.4f",
                               key="cfg_stock_commission", help="Fee paid per share traded.")
        spread = st.number_input("Stock half-spread, bps", value=1.0, step=0.5, key="cfg_stock_spread_bps",
                                 help="Half the gap between buy and sell price, in hundredths of a percent.")
        opt_spread = st.number_input("Option half-spread, %", value=1.0, step=0.1,
                                     key="cfg_option_spread_pct",
                                     help="Half the buy/sell gap on options, as a percent of the trade value.")
        fee = st.number_input("Option fee, $/contract", value=0.65, step=0.05, key="cfg_option_fee",
                              help="Broker fee per option contract traded.")
    return HedgeConfig(kind=kind, side=side, contracts=contracts, moneyness=moneyness,
                       tenor_days=int(tenor), mode=mode, rehedge=rehedge,
                       rehedge_every=int(every), delta_band=band, r=r / 100, q=q / 100,
                       stock_commission=comm, stock_half_spread_bps=spread,
                       option_half_spread_pct=opt_spread / 100, option_fee=fee)


def pnl_metrics(summary):
    cols = st.columns(6)
    cols[0].metric("Total P&L", money(summary['total_pnl']))
    cols[1].metric("Option P&L", money(summary['option_pnl']))
    cols[2].metric("Stock hedge P&L", money(summary['hedge_pnl']))
    cols[3].metric("Carry", money(summary['carry']))
    cols[4].metric("Costs", money(summary['costs']))
    cols[5].metric("Rehedges", f"{summary['n_rehedges']}")


def simulator_tab(cfg):
    st.caption("Realized vol is how the stock really moves; implied vol is the volatility "
               "the option is priced and hedged with.")
    c = st.columns(6)
    s0 = c[0].number_input("Start price, $", min_value=0.01, value=100.0, step=1.0, key="sim_s0")
    mu = c[1].number_input("Stock drift, %/yr", value=5.0, step=1.0, key="sim_mu",
                           help="Average yearly return of the simulated stock.")
    rv = c[2].number_input("Realized vol, %", min_value=0.1, value=20.0, step=1.0, key="sim_realized_vol",
                           help="How much the stock actually moves, per year.")
    iv = c[3].number_input("Implied vol, %", min_value=0.1, value=20.0, step=1.0, key="sim_implied_vol",
                           help="The volatility the option is priced with.")
    n_paths = c[4].number_input("Paths", min_value=10, max_value=5000, value=500, step=10,
                                key="sim_n_paths", help="How many random price paths to simulate.")
    seed = c[5].number_input("Seed", min_value=0, value=0, step=1, key="sim_seed",
                             help="Same seed gives the same random paths.")

    if st.button("Run simulation", type="primary", key="sim_run"):
        try:
            params = SimParams(s0=s0, mu=mu / 100, realized_vol=rv / 100, implied_vol=iv / 100,
                               n_paths=int(n_paths), seed=int(seed))
            with st.spinner("Simulating..."):
                st.session_state["sim_result"] = run_simulation(cfg, params)
        except ValueError as e:
            st.session_state.pop("sim_result", None)
            st.error(str(e))

    sim = st.session_state.get("sim_result")
    if sim is None:
        st.info("Choose settings and press Run simulation.")
        return
    if sim.config != cfg:
        st.caption("Settings changed — press Run to update.")

    s = sim.summary
    cols = st.columns(6)
    cols[0].metric("Mean P&L", money(s["mean"]))
    cols[0].caption(f"± ${s['std_error']:,.0f} std. error")
    cols[1].metric("Win rate", f"{s['win_rate'] * 100:.0f}%")
    cols[2].metric("Median P&L", money(s["median"]))
    cols[3].metric("5% worst case", money(s["q05"]))
    cols[4].metric("Avg costs", money(s["mean_costs"]))
    cols[5].metric("Avg rehedges", f"{s['mean_rehedges']:.1f}")

    p, side = sim.params, sim.config.side
    if abs(p.realized_vol - p.implied_vol) < 1e-9:
        st.write("Realized and implied vol are equal, so on average the hedge earns about "
                 "nothing before costs; what is left is mostly noise and costs.")
    else:
        stock_higher = p.realized_vol > p.implied_vol
        long_wins = stock_higher == (side == "long")
        st.write(f"The stock moves {'more' if stock_higher else 'less'} "
                 f"({p.realized_vol:.0%}) than the option price assumes ({p.implied_vol:.0%}), so the "
                 f"{side} position is expected to {'earn' if long_wins else 'lose'} on average.")

    left, right = st.columns(2)
    with left:
        show(charts.histogram_chart(sim.pnl, s), "sim_hist")
    with right:
        show(charts.paths_chart(sim.paths), "sim_paths")

    last = s["n_paths"] - 1
    if st.session_state.get("sim_path", 0) > last:  # a new run may have fewer paths
        st.session_state["sim_path"] = last
    idx = st.number_input("Inspect path #", min_value=0, max_value=last, step=1, key="sim_path",
                          help="Step through single paths to see how the hedge behaved.")
    res = sim.path_result(int(idx))
    a, b = st.columns(2)
    with a:
        show(charts.price_chart(res), "sim_price")
        show(charts.pnl_chart(res), "sim_pnl")
    with b:
        show(charts.option_chart(res), "sim_option")
        show(charts.breakdown_chart(res.summary), "sim_breakdown")


def history_tab(cfg):
    c = st.columns(2)
    start = c[0].date_input("Start", value=date(2015, 1, 1), min_value=date(2005, 1, 1), key="hist_start")
    end = c[1].date_input("End", value=date.today(), min_value=date(2005, 1, 1), key="hist_end")

    if st.button("Run backtest", type="primary", key="hist_run"):
        st.session_state.pop("hist_result", None)
        if start > end:
            st.error("Start date must not be after end date.")
        else:
            try:
                with st.spinner("Loading data and running the hedge..."):
                    h = data.load_history(start, end)
                    res = run_hedge(h.spy_close, h.vix_close / 100, cfg, dates=h.date)
                st.session_state["hist_result"] = (res, h.attrs.get("source", "unknown"),
                                                   h.date.iloc[0], h.date.iloc[-1], len(h))
            except (data.DataUnavailableError, ValueError) as e:
                st.error(str(e))

    stored = st.session_state.get("hist_result")
    if stored is None:
        st.info("Pick a period and press Run backtest.")
        return
    res, source, d0, d1, n = stored
    if res.config != cfg:
        st.caption("Settings changed — press Run to update.")

    st.caption(f"Data source: {source} · {d0:%Y-%m-%d} to {d1:%Y-%m-%d} · {n} bars (SPY close, VIX/100).")
    st.info("Option prices here are a model price (Black-Scholes with IV = VIX/100), not real quotes: "
            "no volatility smile, no bid/ask from the market.")
    pnl_metrics(res.summary)
    if res.summary["truncated"]:
        st.caption("The data ended while the last option was still open; it was closed at the model price.")

    f = res.frame
    left, right = st.columns([3, 2])
    with left:
        show(charts.pnl_chart(res), "hist_pnl")
    with right:
        show(charts.breakdown_chart(res.summary), "hist_breakdown")
    show(charts.vol_chart(f.index, f["spot"].to_numpy(), f["iv"].to_numpy()), "hist_vol")
    st.caption("When realized vol is above implied, the long-gamma side (long option) tends to earn; "
               "when it is below, the short side does.")
    show(charts.price_chart(res), "hist_price")
    show(charts.option_chart(res), "hist_option")


def methodology_tab():
    st.markdown("""
### What is delta hedging?
An option's value changes with the stock price. Its **delta** is how many dollars the option gains
per $1 move in the stock. Holding the opposite number of shares makes the position insensitive to
small moves, and the hedge is adjusted as the stock moves and time passes.

### Black–Scholes
""")
    st.latex(r"C = S e^{-qT}N(d_1) - K e^{-rT}N(d_2),\quad "
             r"d_1=\frac{\ln(S/K)+(r-q+\sigma^2/2)T}{\sigma\sqrt T},\; d_2=d_1-\sigma\sqrt T")
    st.markdown("A hedged option earns (or loses) from **gamma**: the P&L over a step is approximately")
    st.latex(r"\mathrm{P\&L} \approx \sum_t \tfrac12\,\Gamma_t S_t^2\,\bigl(r_t^2-\sigma_{impl}^2\,dt\bigr)")
    st.markdown("""
A long option profits when realized moves exceed what implied volatility assumed, and a short one the opposite.

### How the engine works
- Trades happen at the **close of each bar**, using only information up to that bar (no look-ahead).
- Costs: stock commission and half-spread, option half-spread and per-contract fee.
- Carry: interest on cash and dividends on held shares.
- **Single** holds one option to expiry; **rolling** opens a new one at each expiry.
- **Time** rehedging trades every N bars; **band** rehedges when leftover delta exceeds a band.

### Simulator
Stock paths follow geometric Brownian motion with your drift and realized volatility; the option is
priced and hedged with your implied volatility.

### History
Daily SPY closes and the VIX index divided by 100 as implied volatility, run through the same engine.

### Limitations
- History: option prices are modelled (Black-Scholes + VIX), with no volatility smile and no real
  quotes. VIX blends many strikes and usually sits above at-the-money implied volatility, which
  flatters the option seller.
- Daily steps: intraday hedging is not modelled.
- American exercise and discrete dividends are not modelled.

**Educational tool, not investment advice.**
""")


def main():
    st.set_page_config(page_title="OptionsLab", layout="wide")
    st.title("OptionsLab")
    st.caption("A delta-hedging lab: where the P&L of a hedged option comes from. "
               "An educational tool, not trading advice.")
    cfg = sidebar_config()
    tab_sim, tab_hist, tab_method = st.tabs(["Simulator", "History", "Methodology"])
    with tab_sim:
        simulator_tab(cfg)
    with tab_hist:
        history_tab(cfg)
    with tab_method:
        methodology_tab()


main()
