# Market Sim

A lightweight paper trading simulator for exploring stock price data and a moving average strategy. It runs locally with Flask, uses Yahoo Finance data, and places no real orders.

![Market Sim dashboard](docs/images/market-sim-dashboard.png)

## What it does

- Displays price history and a 20-bar moving average.
- Runs a paper portfolio with virtual cash and shares.
- Tracks portfolio return, completed trades, win rate, and drawdown.
- Supports AAPL, MSFT, NVDA, GOOGL, AMZN, TSLA, and SPY at several bar intervals.
- Processes newly available market bars while a session is running.

Market data may be delayed or unavailable. Outside U.S. market hours, the chart can show the latest available data but may not receive new bars. The current interface does not replay historical bars as a paced practice session.

## Run on Windows

1. Install Python 3.8 or newer.
2. From the repository folder, run `install.bat` once to create the virtual environment and install dependencies.
3. Run `run.bat`.
4. Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

To stop the local server, press **Ctrl+C** in the terminal running `run.bat`.

## Run manually

```bash
python -m venv venv
# Windows PowerShell
venv\Scripts\Activate.ps1
# macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open `http://127.0.0.1:5000`.

## Using the simulator

1. Choose a symbol, bar interval, and virtual starting balance.
2. Select **Start simulation**.
3. Watch the price chart, portfolio metrics, and recent paper trades.
4. Stop the session before clearing its trade history.

Trades are created only when the strategy rules trigger on a new market bar. An empty trade list can be normal; the app does not force a trade. Quotes and bar timing depend on Yahoo Finance availability.

## API

The Flask app exposes the dashboard at `/` and the simulator API under `/api`:

- `GET /api/simulator-status`
- `POST /api/start-simulator`
- `POST /api/stop-simulator`
- `GET /api/stock-data`
- `GET /api/trades`
- `GET /api/performance-metrics`
- `POST /api/clear-trades`

## Project layout

```text
app.py                  Flask application entry point
run.bat                 Windows launcher
install.bat             Windows environment setup
src/api/routes.py       Simulator API and session worker
src/core/data_fetcher.py Yahoo Finance data access
src/core/strategy.py    Moving average and momentum signals
src/models/              Shared simulator state and trade models
static/                  Dashboard template, styles, and browser logic
docs/                    Project documentation and screenshots
```

## Disclaimer

Market Sim is for educational use only. It does not provide investment advice, guarantee results, or place real trades. Market data is supplied by Yahoo Finance and may be delayed.
