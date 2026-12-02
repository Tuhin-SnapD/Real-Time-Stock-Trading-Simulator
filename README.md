# Market Sim

**A local paper trading simulator for learning how price bars, trading signals, and portfolio performance fit together.**

Market Sim combines Yahoo Finance price history with a virtual portfolio and a compact browser dashboard. Use it to observe a moving-average strategy and see how paper buys, sells, and portfolio metrics change as new market bars arrive. No broker account is connected and no real orders are placed.

![Market Sim dashboard](docs/images/market-sim-dashboard.png)

## Contents

- [Highlights](#highlights)
- [How the simulation works](#how-the-simulation-works)
- [Requirements](#requirements)
- [Quick start on Windows](#quick-start-on-windows)
- [Manual setup](#manual-setup)
- [Using the dashboard](#using-the-dashboard)
- [Data and market-hours behavior](#data-and-market-hours-behavior)
- [API reference](#api-reference)
- [Project structure](#project-structure)
- [Troubleshooting](#troubleshooting)
- [Disclaimer](#disclaimer)

## Highlights

- **Price chart:** View recent price history and the 20-bar moving average.
- **Paper portfolio:** Practice with virtual cash and shares. The default starting balance is $10,000.
- **Session metrics:** Follow portfolio value, total return, completed trades, win rate, and maximum drawdown.
- **Recent activity:** Review timestamped paper buys and sells for the active session.
- **Simple setup:** Select a stock, bar interval, and starting balance from the dashboard.
- **Responsive layout:** Use the same focused interface on desktop and smaller screens.

The dashboard currently offers AAPL, MSFT, NVDA, GOOGL, AMZN, TSLA, and SPY, with 1-minute, 5-minute, 15-minute, 1-hour, and 1-day intervals.

## How the simulation works

The session worker requests price data from Yahoo Finance, calculates strategy indicators, and updates the virtual portfolio when a new bar arrives. The strategy combines short and long moving-average crossovers with RSI and momentum checks. It also applies a profit target and stop-loss to manage an open paper position.

A trade is not guaranteed on every bar or session. The simulator waits for the strategy rules to trigger; it does not place trades just to populate the activity table. The strategy settings are currently fixed in the application code rather than configurable in the dashboard.

## Requirements

- Python 3.9 or newer
- pip
- An internet connection for package installation and Yahoo Finance data

## Quick start on Windows

1. Clone the repository and open its folder:

   ```powershell
   git clone https://github.com/Tuhin-SnapD/Real-Time-Stock-Trading-Simulator.git
   cd Real-Time-Stock-Trading-Simulator
   ```

2. Run `install.bat` once. It creates the `venv` environment and installs the packages in `requirements.txt`.
3. Run `run.bat` from the repository folder.
4. Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

The launcher binds to your computer's loopback interface and disables Flask debug mode. Stop the server with **Ctrl+C** in its terminal window.

## Manual setup

Create and activate a virtual environment, then install the dependencies:

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS or Linux, activate it with:

```bash
source venv/bin/activate
python -m pip install -r requirements.txt
```

For a local-only manual run, set the host and debug mode before starting Flask.

**PowerShell:**

```powershell
$env:HOST = "127.0.0.1"
$env:PORT = "5000"
$env:FLASK_DEBUG = "false"
python app.py
```

**macOS or Linux:**

```bash
HOST=127.0.0.1 PORT=5000 FLASK_DEBUG=false python app.py
```

Then visit `http://127.0.0.1:5000`.

## Using the dashboard

1. Choose a stock symbol, bar interval, and starting balance.
2. Select **Start simulation**. The app requests market data and initializes the virtual portfolio.
3. Follow the chart and metrics as the session processes new bars.
4. Review the **Recent trades** table to see the strategy's paper transactions.
5. Select **Stop** to end the session. Stop the session before clearing its trade history.

The portfolio starts with cash and no shares. A buy or sell appears only when a new bar meets the strategy conditions. The displayed quote time comes from the data provider and can lag the current time.

## Data and market-hours behavior

Yahoo Finance provides the stock data used by the simulator. Availability, delay, symbol coverage, and bar timing are controlled by the provider. During U.S. market hours, new intraday bars may arrive while a session is running. Outside market hours, the app may show the latest available history but receive no new intraday bars, so the quote, signals, and portfolio can remain unchanged.

The current dashboard is a live-data practice tool, **not a historical replay or backtesting interface**. It does not step through past bars at an adjustable speed.

## API reference

The Flask dashboard is served at `/`. The simulator API is available under `/api`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/simulator-status` | Read session state and the latest provider status. |
| `POST` | `/api/start-simulator` | Start a paper trading session. |
| `POST` | `/api/stop-simulator` | Request that the active session stop. |
| `GET` | `/api/stock-data` | Read price history and calculated indicators. |
| `GET` | `/api/current-price` | Read the latest available price. |
| `GET` | `/api/trades` | Read paper trades from the current session. |
| `GET` | `/api/portfolio-values` | Read portfolio value history. |
| `GET` | `/api/performance-metrics` | Read return, win-rate, and drawdown metrics. |
| `POST` | `/api/clear-trades` | Clear session history when the simulator is stopped. |

Example request to start a session:

```bash
curl -X POST http://127.0.0.1:5000/api/start-simulator \
  -H "Content-Type: application/json" \
  -d '{"symbol":"AAPL","interval":"1m","period":"1d","initial_cash":10000}'
```

## Project structure

```text
app.py                       Flask application entry point
run.bat                      Windows local launcher
install.bat                  Windows environment setup
requirements.txt              Python dependencies
src/
  api/routes.py               Dashboard API and background session worker
  core/data_fetcher.py        Yahoo Finance data access and bar handling
  core/strategy.py            Moving-average, RSI, and momentum signals
  models/state.py             Shared in-memory session state
  models/trade.py             Trade and portfolio data models
  utils/config.py             Application configuration and logging
static/
  templates/index.html        Dashboard markup
  css/main.css                Responsive dashboard styles
  js/app.js                   Dashboard behavior and canvas chart
docs/images/market-sim-dashboard.png
                              Dashboard screenshot used in this README
```

## Troubleshooting

- **The page does not load:** Confirm `run.bat` is still running and open `http://127.0.0.1:5000`. If port 5000 is occupied, stop the other process before launching the app again.
- **No quote or chart data:** Check your internet connection and symbol spelling. Yahoo Finance can delay or omit data, especially outside regular market hours.
- **The trade table is empty:** This can be expected until a new bar meets the strategy's entry or exit rules. The simulator does not force trades.
- **The app reports missing packages:** Run `install.bat` again from the repository folder, or activate `venv` and run `python -m pip install -r requirements.txt`.

## Disclaimer

Market Sim is an educational paper trading application. It does not provide investment advice, connect to a broker, or place real orders. Strategy output is illustrative and does not guarantee results. Market data is supplied by Yahoo Finance and may be delayed or unavailable.
