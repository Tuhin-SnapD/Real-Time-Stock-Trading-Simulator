from datetime import datetime, timezone
import threading
import time

import pandas as pd
from flask import Blueprint, jsonify, request

from ..core.data_fetcher import DataFetcher
from ..core.strategy import TradingStrategy
from ..models.state import get_simulator_state

api_bp = Blueprint("api", __name__, url_prefix="/api")
simulator_state = get_simulator_state()
_worker_lock = threading.Lock()
_worker = None
_metadata = {"error": None, "message": "Choose a stock and start a session to load market data.", "updated_at": None, "position": None, "portfolio_timestamps": []}
_meta_lock = threading.RLock()


def _set_meta(**values):
    with _meta_lock:
        _metadata.update(values)


def _get_meta():
    with _meta_lock:
        return dict(_metadata)


def _set_market_data(data, signals):
    simulator_state.current_data = data
    simulator_state.current_signals = signals
    _set_meta(updated_at=datetime.now(timezone.utc).isoformat())


def _record_trade(side, symbol, price, quantity, timestamp=None):
    simulator_state.add_trade({
        "time": (timestamp or datetime.now(timezone.utc)).isoformat(),
        "symbol": symbol,
        "type": side,
        "price": float(price),
        "quantity": int(quantity),
    })


def run_simulator_background(symbol="AAPL", interval="1m", period="1d", initial_cash=10000, selected_date=None):
    """Fetch market bars and paper trade only when a new provider bar arrives."""
    cash = initial_cash
    shares = 0
    strategy = TradingStrategy(short_window=5, long_window=20, profit_threshold=0.015, stop_loss=0.01)
    fetcher = DataFetcher(symbol, interval, period, max_retries=1, retry_delay=1, start_date=selected_date)
    processed_timestamp = None
    failures = 0
    _set_meta(error=None, message="Connecting to the market data provider…", position=None, updated_at=None, portfolio_timestamps=[])
    simulator_state.clear_portfolio_values()
    simulator_state.clear_trades()
    simulator_state.global_initial_cash = initial_cash
    simulator_state.current_symbol = symbol
    simulator_state.current_interval = interval
    simulator_state.current_period = period
    simulator_state.add_portfolio_value(initial_cash)
    _set_meta(portfolio_timestamps=[datetime.now(timezone.utc).isoformat()])
    try:
        while simulator_state.is_simulator_running:
            data = fetcher.get_real_time_data()
            if data.empty:
                failures += 1
                _set_meta(message="No quote received. Retrying shortly…", error="Yahoo Finance returned no market data. Check the symbol, market hours, and internet connection." if failures >= 3 else None)
                if failures >= 3:
                    break
                time.sleep(5)
                continue

            failures = 0
            signals_result = strategy.generate_signals(data)
            if not signals_result.success or signals_result.signals.empty:
                _set_market_data(data, pd.DataFrame())
                _set_meta(message=signals_result.error_message or "Waiting for enough price bars to calculate the strategy.", error=None)
                time.sleep(5)
                continue

            signals = signals_result.signals
            _set_market_data(data, signals)
            # Do not replay historical trades when a session starts. After the
            # first quote, process every newly arrived bar so polling gaps cannot
            # silently skip a buy or sell event.
            new_rows = signals.iloc[-1:] if processed_timestamp is None else signals.loc[signals.index > processed_timestamp]
            for timestamp, row in new_rows.iterrows():
                processed_timestamp = timestamp
                latest_price = float(row["price"])
                latest_signal = int(row["signal"])
                if latest_signal == 1 and shares == 0 and cash >= latest_price:
                    quantity = int((cash * 0.95) // latest_price)
                    if quantity > 0:
                        cash -= quantity * latest_price
                        shares += quantity
                        _record_trade("buy", symbol, latest_price, quantity, timestamp)
                elif latest_signal == -1 and shares > 0:
                    _record_trade("sell", symbol, latest_price, shares, timestamp)
                    cash += shares * latest_price
                    shares = 0

                portfolio_value = cash + shares * latest_price
                simulator_state.add_portfolio_value(portfolio_value)
                with _meta_lock:
                    _metadata["portfolio_timestamps"].append(datetime.now(timezone.utc).isoformat())
                    _metadata["position"] = {"shares": shares, "cash": cash}

            _set_meta(error=None, message="Monitoring market data. Waiting for a strategy signal on a new bar; trades are not guaranteed each session.")
            time.sleep(10)
    except Exception as exc:
        _set_meta(error=f"Simulation stopped: {exc}", message="The session ended because of an unexpected error.")
    finally:
        simulator_state.is_simulator_running = False
        if not _get_meta().get("error"):
            _set_meta(message="Simulation stopped.")


@api_bp.route("/start-simulator", methods=["POST"])
def start_simulator():
    global _worker
    data = request.get_json(silent=True) or {}
    symbol = str(data.get("symbol", "AAPL")).strip().upper()
    interval = str(data.get("interval", "1m"))
    period = str(data.get("period", "1d"))
    selected_date = data.get("selected_date") or None
    try:
        initial_cash = float(data.get("initial_cash", 10000))
        if not symbol or len(symbol) > 10 or not symbol.replace(".", "").replace("-", "").isalnum():
            raise ValueError("Enter a valid stock symbol.")
        if not 100 <= initial_cash <= 10_000_000:
            raise ValueError("Starting balance must be between $100 and $10,000,000.")
        # Use the fetcher's own supported interval list before launching a worker.
        DataFetcher(symbol=symbol, interval=interval, period=period, max_retries=1, retry_delay=1, start_date=selected_date)
    except (TypeError, ValueError) as exc:
        return jsonify(error=str(exc)), 400

    with _worker_lock:
        if simulator_state.is_simulator_running:
            return jsonify(error="A simulation is already running."), 409
        simulator_state.is_simulator_running = True
        _worker = threading.Thread(target=run_simulator_background, args=(symbol, interval, period, initial_cash, selected_date), daemon=True)
        simulator_state.simulator_thread = _worker
        _worker.start()
    return jsonify(message="Simulation started.", symbol=symbol, interval=interval, initial_cash=initial_cash)


@api_bp.route("/stop-simulator", methods=["POST"])
def stop_simulator():
    simulator_state.is_simulator_running = False
    return jsonify(message="Stop requested.")


@api_bp.route("/simulator-status")
def get_simulator_status():
    meta = _get_meta()
    values = simulator_state.portfolio_values
    return jsonify({
        "is_running": simulator_state.is_simulator_running,
        "symbol": simulator_state.current_symbol,
        "initial_cash": simulator_state.global_initial_cash,
        "current_portfolio_value": float(values[-1]) if values else simulator_state.global_initial_cash,
        "total_trades": len(simulator_state.trades_list),
        "error": meta["error"], "message": meta["message"], "updated_at": meta["updated_at"], "position": meta["position"],
    })


@api_bp.route("/stock-data")
def get_stock_data():
    data = simulator_state.current_data
    signals = simulator_state.current_signals
    if data.empty or signals.empty:
        return jsonify(error="No market data yet. Start a simulation to request a quote."), 404
    count = min(len(data), len(signals))
    prices = data["Close"].iloc[-count:].astype(float).tolist()
    timestamps = [ts.isoformat() if hasattr(ts, "isoformat") else str(ts) for ts in data.index[-count:]]
    aligned_signals = signals.iloc[-count:]
    meta = _get_meta()
    return jsonify({
        "symbol": simulator_state.current_symbol,
        "timestamps": timestamps,
        "prices": prices,
        "short_ma": [None if pd.isna(v) else float(v) for v in aligned_signals["short_ma"].tolist()],
        "long_ma": [None if pd.isna(v) else float(v) for v in aligned_signals["long_ma"].tolist()],
        "signals": [int(v) if pd.notna(v) else 0 for v in aligned_signals["signal"].tolist()],
        "current_price": prices[-1], "updated_at": meta["updated_at"], "data_points": count,
    })


@api_bp.route("/trades")
def get_trades():
    return jsonify(simulator_state.trades_list)


@api_bp.route("/portfolio-values")
def get_portfolio_values():
    values = simulator_state.portfolio_values
    return jsonify({"timestamps": _get_meta()["portfolio_timestamps"], "values": values, "initial_cash": simulator_state.global_initial_cash, "current_value": float(values[-1]) if values else simulator_state.global_initial_cash})


@api_bp.route("/performance-metrics")
def get_performance_metrics():
    values = simulator_state.portfolio_values
    trades = simulator_state.trades_list
    initial = float(simulator_state.global_initial_cash)
    current = float(values[-1]) if values else initial
    peak = initial
    drawdown = 0.0
    for value in values:
        peak = max(peak, value)
        if peak > 0:
            drawdown = max(drawdown, (peak - value) / peak * 100)
    buys = [t for t in trades if t.get("type") == "buy"]
    sells = [t for t in trades if t.get("type") == "sell"]
    paired = min(len(buys), len(sells))
    wins = sum(float(sells[i]["price"]) > float(buys[i]["price"]) for i in range(paired))
    return jsonify({"initial_value": initial, "current_value": current, "total_return": current - initial,
                    "total_return_percentage": (current - initial) / initial * 100 if initial else 0,
                    "max_drawdown": drawdown, "total_trades": len(trades), "buy_trades": len(buys),
                    "sell_trades": len(sells), "profitable_trades": wins, "win_rate": wins / paired * 100 if paired else 0})


@api_bp.route("/clear-trades", methods=["POST"])
def clear_trades():
    if simulator_state.is_simulator_running:
        return jsonify(error="Stop the simulation before clearing session history."), 409
    simulator_state.clear_trades()
    simulator_state.clear_portfolio_values()
    _set_meta(error=None, updated_at=None, position=None, portfolio_timestamps=[], message="Session history cleared.")
    return jsonify(message="Session history cleared.")


@api_bp.route("/current-price")
def get_current_price():
    data = simulator_state.current_data
    if data.empty:
        return jsonify(error="No market data available."), 404
    return jsonify(current_price=float(data["Close"].iloc[-1]), timestamp=_get_meta()["updated_at"])
