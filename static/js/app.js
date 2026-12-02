(() => {
  const $ = (id) => document.getElementById(id);
  const fmtMoney = (n) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(Number(n) || 0);
  let running = false;
  let busy = false;
  let refreshTimer;
  let stock = null;

  async function api(path, options = {}) {
    const response = await fetch(`/api/${path}`, { headers: { 'Content-Type': 'application/json' }, ...options });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`);
    return body;
  }

  function message(text, isError = false) {
    $('message').textContent = text;
    $('message').classList.toggle('error', isError);
  }

  function setRunning(value) {
    running = value;
    $('startBtn').disabled = value || busy;
    $('stopBtn').disabled = !value || busy;
    $('stateDot').classList.toggle('running', value);
    $('statusText').textContent = value ? 'Simulation running' : 'Simulator stopped';
  }

  function renderChart(data) {
    const canvas = $('priceChart');
    const box = canvas.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.floor(box.width * ratio));
    canvas.height = Math.max(1, Math.floor(box.height * ratio));
    const ctx = canvas.getContext('2d');
    ctx.scale(ratio, ratio);
    const w = box.width, h = box.height;
    const prices = data?.prices || [];
    const times = data?.timestamps || [];
    $('chartEmpty').hidden = prices.length > 0;
    if (!prices.length) return;

    const values = prices.filter(Number.isFinite);
    if (!values.length) return;
    const min = Math.min(...values), max = Math.max(...values);
    const pad = { l: 54, r: 12, t: 17, b: 27 };
    const plotW = w - pad.l - pad.r, plotH = h - pad.t - pad.b;
    const spread = Math.max(max - min, Math.abs(max) * 0.002, 0.01);
    const low = min - spread * 0.12, high = max + spread * 0.12;
    const x = (i) => pad.l + (prices.length < 2 ? plotW / 2 : (i / (prices.length - 1)) * plotW);
    const y = (v) => pad.t + ((high - v) / (high - low)) * plotH;

    ctx.clearRect(0, 0, w, h);
    ctx.font = '10px DM Sans, sans-serif';
    ctx.textBaseline = 'middle';
    for (let i = 0; i <= 4; i++) {
      const v = high - (high - low) * i / 4, yy = y(v);
      ctx.strokeStyle = '#293541'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(pad.l, yy); ctx.lineTo(w - pad.r, yy); ctx.stroke();
      ctx.fillStyle = '#8492a0'; ctx.textAlign = 'right'; ctx.fillText(`$${v.toFixed(2)}`, pad.l - 9, yy);
    }
    const gradient = ctx.createLinearGradient(0, pad.t, 0, h - pad.b);
    gradient.addColorStop(0, 'rgba(130,174,247,.19)'); gradient.addColorStop(1, 'rgba(130,174,247,0)');
    ctx.beginPath(); prices.forEach((v, i) => i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v)));
    ctx.lineTo(x(prices.length - 1), h - pad.b); ctx.lineTo(x(0), h - pad.b); ctx.closePath(); ctx.fillStyle = gradient; ctx.fill();
    ctx.beginPath(); prices.forEach((v, i) => i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v)));
    ctx.strokeStyle = '#8db5fa'; ctx.lineWidth = 2; ctx.lineJoin = 'round'; ctx.stroke();
    const ma = data.long_ma || [];
    if (ma.some(Number.isFinite)) {
      ctx.beginPath(); let started = false;
      ma.forEach((v, i) => { if (!Number.isFinite(v)) return; if (!started) { ctx.moveTo(x(i), y(v)); started = true; } else ctx.lineTo(x(i), y(v)); });
      ctx.strokeStyle = '#c1a4fa'; ctx.lineWidth = 1.4; ctx.setLineDash([5, 4]); ctx.stroke(); ctx.setLineDash([]);
    }
    const labels = [0, Math.floor((times.length - 1) / 2), times.length - 1].filter((v, i, arr) => arr.indexOf(v) === i);
    ctx.fillStyle = '#8492a0'; ctx.textAlign = 'center';
    labels.forEach(i => { const date = new Date(times[i]); const label = Number.isNaN(date.getTime()) ? '' : date.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }); ctx.fillText(label, x(i), h - 10); });
  }

  function renderMetrics(metrics, status) {
    $('currentValue').textContent = fmtMoney(metrics.current_value);
    $('totalReturn').textContent = fmtMoney(metrics.total_return);
    $('returnPercent').textContent = `${Number(metrics.total_return_percentage || 0).toFixed(2)}%`;
    $('totalReturn').className = Number(metrics.total_return) > 0 ? 'positive' : Number(metrics.total_return) < 0 ? 'negative' : '';
    $('returnPercent').className = $('totalReturn').className;
    $('tradeCount').textContent = String(metrics.sell_trades ?? 0);
    $('winRate').textContent = metrics.sell_trades ? `${Number(metrics.win_rate || 0).toFixed(1)}% profitable closes` : 'No closed positions yet';
    $('drawdown').textContent = `${Number(metrics.max_drawdown || 0).toFixed(2)}%`;
    $('portfolioHint').textContent = status.position ? `${Number(status.position.shares).toFixed(4)} shares held` : 'Cash and open positions';
    $('currentPrice').textContent = stock?.current_price ? fmtMoney(stock.current_price) : '—';
    const quoteTime = stock?.updated_at || status.updated_at;
    $('lastUpdated').textContent = quoteTime ? `Quote time ${new Date(quoteTime).toLocaleTimeString()}` : 'Waiting for market data';
    const symbol = status.symbol || $('stockSymbol').value;
    $('chartSymbol').textContent = `${symbol} · MARKET PRICE`;
  }

  function renderTrades(trades) {
    const body = $('tradeRows');
    if (!trades?.length) { body.innerHTML = '<tr class="empty-row"><td colspan="5">No strategy signal has triggered yet. Trades appear when a new bar meets the entry or exit rules.</td></tr>'; return; }
    body.innerHTML = trades.slice().reverse().slice(0, 12).map(trade => {
      const date = new Date(trade.time);
      const time = Number.isNaN(date.getTime()) ? '—' : date.toLocaleString();
      const side = String(trade.type || '').toLowerCase();
      return `<tr><td>${time}</td><td>${trade.symbol || '—'}</td><td class="${side}">${side.toUpperCase()}</td><td>${Number(trade.quantity || 0).toLocaleString()}</td><td>${fmtMoney(trade.price)}</td></tr>`;
    }).join('');
  }

  async function refresh() {
    try {
      const status = await api('simulator-status');
      setRunning(Boolean(status.is_running));
      if (status.error) { $('stateDot').classList.add('error'); message(status.error, true); }
      else { $('stateDot').classList.remove('error'); if (status.is_running) message(status.message || 'Fetching market data and monitoring the selected stock.'); }
      const [data, metrics, trades] = await Promise.all([api('stock-data').catch(() => null), api('performance-metrics'), api('trades')]);
      stock = data;
      renderChart(data || {}); renderMetrics(metrics, status); renderTrades(trades);
    } catch (error) {
      $('stateDot').classList.add('error');
      message(error.message, true);
    }
  }

  $('simForm').addEventListener('submit', async (event) => {
    event.preventDefault(); if (busy || running) return;
    busy = true; $('startBtn').disabled = true; message('Starting session and requesting market data…');
    try {
      const payload = { symbol: $('stockSymbol').value, interval: $('interval').value, initial_cash: Number($('initialCash').value) };
      await api('start-simulator', { method: 'POST', body: JSON.stringify(payload) });
      setRunning(true); message('Session started. Waiting for the first market quote…'); await refresh();
    } catch (error) { setRunning(false); message(error.message, true); $('stateDot').classList.add('error'); }
    finally { busy = false; setRunning(running); }
  });
  $('stopBtn').addEventListener('click', async () => {
    if (busy || !running) return; busy = true; $('stopBtn').disabled = true;
    try { await api('stop-simulator', { method: 'POST', body: '{}' }); setRunning(false); message('Simulation stopped. Session results are shown below.'); await refresh(); }
    catch (error) { message(error.message, true); } finally { busy = false; setRunning(running); }
  });
  $('clearBtn').addEventListener('click', async () => {
    if (running) { message('Stop the simulation before clearing this session.', true); return; }
    try { await api('clear-trades', { method: 'POST', body: '{}' }); await refresh(); message('Session history cleared.'); }
    catch (error) { message(error.message, true); }
  });
  window.addEventListener('resize', () => stock && renderChart(stock));
  refresh(); refreshTimer = window.setInterval(refresh, 5000);
  window.addEventListener('beforeunload', () => clearInterval(refreshTimer));
})();
