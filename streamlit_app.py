"""Market Sim, Streamlit interface.

A paper-trading replay over the engine that already lives in this repository:
bars come from ``src.core.data_fetcher.DataFetcher`` (Yahoo Finance), signals
from ``src.core.strategy.TradingStrategy``, and the trading rules are the ones
the Flask simulator uses in ``src/api/routes.py``: buy with 95% of cash when the
strategy signals a buy and the book is flat, sell the whole position on a sell
signal.

The Flask app in ``app.py`` is untouched and still works; this file is a second
front end over the same engine.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.core.data_fetcher import DataFetcher
from src.core.strategy import TradingStrategy

st.set_page_config(page_title="Market Sim", page_icon="📈", layout="wide")

INTERVALS = ["1m", "5m", "15m", "30m", "60m", "1d"]
PERIODS = {
    "1m": ["1d", "5d"],
    "5m": ["1d", "5d", "1mo"],
    "15m": ["1d", "5d", "1mo"],
    "30m": ["1d", "5d", "1mo"],
    "60m": ["5d", "1mo", "3mo"],
    "1d": ["1mo", "3mo", "6mo", "1y", "2y"],
}


@st.cache_data(show_spinner=False, ttl=300)
def load_bars(symbol: str, interval: str, period: str) -> pd.DataFrame:
    """Fetch bars through the repository's own data fetcher."""
    fetcher = DataFetcher(
        symbol=symbol, interval=interval, period=period, max_retries=2, retry_delay=2
    )
    return fetcher.get_real_time_data()


def simulate(signals: pd.DataFrame, initial_cash: float) -> dict:
    """Replay the strategy's signals with the Flask simulator's trading rules."""
    cash = float(initial_cash)
    shares = 0
    trades: list[dict] = []
    equity: list[float] = []
    open_trade: dict | None = None

    for timestamp, row in signals.iterrows():
        price = float(row["price"])
        signal = int(row["signal"])

        if signal == 1 and shares == 0 and cash >= price:
            quantity = int((cash * 0.95) // price)
            if quantity > 0:
                cash -= quantity * price
                shares = quantity
                open_trade = {"time": timestamp, "side": "buy", "price": price, "quantity": quantity}
                trades.append(dict(open_trade, pnl=None))
        elif signal == -1 and shares > 0:
            proceeds = shares * price
            pnl = (price - open_trade["price"]) * shares if open_trade else None
            cash += proceeds
            trades.append(
                {"time": timestamp, "side": "sell", "price": price, "quantity": shares, "pnl": pnl}
            )
            shares = 0
            open_trade = None

        equity.append(cash + shares * price)

    final_value = equity[-1] if equity else float(initial_cash)
    return {
        "trades": trades,
        "equity": pd.Series(equity, index=signals.index),
        "final_value": final_value,
        "open_shares": shares,
        "cash": cash,
    }


def max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return 0.0
    running_peak = equity.cummax()
    drawdown = (equity - running_peak) / running_peak
    return float(drawdown.min() * 100)


st.title("Market Sim")
st.caption(
    "Paper trading on real Yahoo Finance bars. The strategy, the data fetcher and the "
    "trading rules are this repository's own code; no broker account is connected and "
    "no real orders are placed."
)

with st.sidebar:
    st.subheader("Session")
    symbol = st.text_input("Ticker", value="AAPL", max_chars=10).strip().upper()
    interval = st.selectbox("Bar interval", INTERVALS, index=4)
    period = st.selectbox("History", PERIODS[interval], index=len(PERIODS[interval]) - 2)
    initial_cash = st.number_input(
        "Starting balance (USD)", min_value=100.0, max_value=10_000_000.0, value=10_000.0, step=500.0
    )
    with st.expander("Strategy parameters"):
        short_window = st.slider("Short moving average", 3, 50, 5)
        long_window = st.slider("Long moving average", 10, 200, 20)
        profit_threshold = st.slider("Profit target", 0.0, 0.10, 0.015, 0.005, format="%.3f")
        stop_loss = st.slider("Stop loss", 0.0, 0.10, 0.01, 0.005, format="%.3f")
    run = st.button("Run simulation", type="primary", use_container_width=True)

if not symbol:
    st.info("Enter a ticker to run a session.")
    st.stop()

if short_window >= long_window:
    st.warning("The short moving average must be shorter than the long one.")
    st.stop()

try:
    with st.spinner(f"Fetching {interval} bars for {symbol}…"):
        bars = load_bars(symbol, interval, period)
except Exception as exc:  # noqa: BLE001 - surface the provider error as it is
    st.error(f"Could not load market data for {symbol}: {exc}")
    st.stop()

if bars is None or bars.empty:
    st.error(
        f"Yahoo Finance returned no bars for {symbol} at {interval}/{period}. "
        "Check the ticker, or pick a longer history."
    )
    st.stop()

strategy = TradingStrategy(
    short_window=short_window,
    long_window=long_window,
    profit_threshold=profit_threshold,
    stop_loss=stop_loss,
)
result = strategy.generate_signals(bars)

if not result.success or result.signals.empty:
    st.warning(result.error_message or "The strategy could not produce signals for these bars.")
    st.stop()

sim = simulate(result.signals, initial_cash)
trades = sim["trades"]
equity = sim["equity"]
final_value = sim["final_value"]
total_return = (final_value - initial_cash) / initial_cash * 100
buy_hold = (float(result.signals["price"].iloc[-1]) / float(result.signals["price"].iloc[0]) - 1) * 100
closed = [t for t in trades if t["side"] == "sell" and t["pnl"] is not None]
wins = [t for t in closed if t["pnl"] > 0]

first_bar, last_bar = result.signals.index[0], result.signals.index[-1]
st.caption(
    f"{len(result.signals)} bars of {symbol} at {interval}, {first_bar:%d %b %Y %H:%M} to "
    f"{last_bar:%d %b %Y %H:%M}, via the repository's DataFetcher (Yahoo Finance)."
)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Portfolio value", f"${final_value:,.2f}", f"{total_return:+.2f}%")
col2.metric("Buy and hold", f"{buy_hold:+.2f}%", help="Same bars, no trading.")
col3.metric("Max drawdown", f"{max_drawdown(equity):.2f}%")
col4.metric(
    "Trades",
    f"{len(closed)} closed",
    f"{len(wins)} winners" if closed else "no closed trades",
    delta_color="off",
)

price_chart = go.Figure()
price_chart.add_trace(
    go.Scatter(x=result.signals.index, y=result.signals["price"], name="Price", line=dict(width=2))
)
price_chart.add_trace(
    go.Scatter(
        x=result.signals.index,
        y=result.signals["short_ma"],
        name=f"SMA {short_window}",
        line=dict(width=1, dash="dot"),
    )
)
price_chart.add_trace(
    go.Scatter(
        x=result.signals.index,
        y=result.signals["long_ma"],
        name=f"SMA {long_window}",
        line=dict(width=1, dash="dot"),
    )
)
for side, colour, symbol_marker in (("buy", "#16a34a", "triangle-up"), ("sell", "#dc2626", "triangle-down")):
    points = [t for t in trades if t["side"] == side]
    if points:
        price_chart.add_trace(
            go.Scatter(
                x=[p["time"] for p in points],
                y=[p["price"] for p in points],
                mode="markers",
                name=side.capitalize(),
                marker=dict(color=colour, size=11, symbol=symbol_marker),
            )
        )
price_chart.update_layout(
    height=420, margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h", y=1.02)
)
st.plotly_chart(price_chart, use_container_width=True)

equity_chart = go.Figure()
equity_chart.add_trace(
    go.Scatter(x=equity.index, y=equity.values, name="Portfolio value", line=dict(color="#2563eb", width=2))
)
equity_chart.add_hline(y=initial_cash, line_dash="dash", line_color="#94a3b8")
equity_chart.update_layout(
    height=260, margin=dict(l=10, r=10, t=30, b=10), title="Equity curve", showlegend=False
)
st.plotly_chart(equity_chart, use_container_width=True)

left, right = st.columns([3, 2])
with left:
    st.subheader("Trades")
    if trades:
        frame = pd.DataFrame(trades)
        frame["time"] = pd.to_datetime(frame["time"]).dt.strftime("%Y-%m-%d %H:%M")
        frame["price"] = frame["price"].map(lambda v: f"${v:,.2f}")
        frame["pnl"] = frame["pnl"].map(lambda v: "—" if v is None else f"${v:,.2f}")
        st.dataframe(frame, use_container_width=True, hide_index=True)
    else:
        st.write("No trades: the strategy produced no buy signal in this window.")

with right:
    st.subheader("Position")
    st.write(f"Shares held: **{sim['open_shares']}**")
    st.write(f"Cash: **${sim['cash']:,.2f}**")
    st.write(f"Signals: **{result.buy_signals} buy / {result.sell_signals} sell**")
    st.caption(
        "Rules from the Flask simulator: 95% of cash on a buy signal, whole position on a "
        "sell signal, no leverage, no shorting."
    )
