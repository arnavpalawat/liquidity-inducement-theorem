# Liquidity Inducement Theorem (LIT)

A quantitative trading system that implements the **Liquidity Inducement Theorem** — a smart-money strategy based on the idea that institutional players engineer liquidity sweeps at key levels before reversing price.

Includes a full backtesting engine, structural market detectors, statistical analysis, and **live paper trading via OANDA**.

---

## How the Strategy Works

The LIT strategy follows a strict multi-step cycle before entering any trade:

1. **Time & Day Filter** — Only trades during London (07:00–10:00 UTC) or New York (12:00–15:00 UTC) kill zones, on Tuesday/Wednesday/Thursday.
2. **HTF Bias** — Higher-timeframe (H1/H4) market structure must show a clear bullish or bearish direction.
3. **Inducement Sweep** — Within the last 10 LTF bars, price must have swept a liquidity pool or inducement level (stop-hunt).
4. **Displacement + CHoCH** — A strong displacement candle followed by a Change of Character on the LTF confirms the reversal.
5. **Entry Zone** — A valid Order Block (OB) or Fair Value Gap (FVG) provides the entry:
   - **Model A** (aggressive): OB + FVG overlap
   - **Model B** (confirmation): Standalone OB nearest the sweep
   - **Model C** (conservative): Standalone FVG nearest the sweep
6. **Inducement Veto** — Entry is rejected if it sits on a known inducement level.
7. **Confidence Score** — Must score >=60/100 across five criteria (HTF bias, sweep, LTF confirmation, kill zone timing, confluence).

### Position Management (50/30/20 Partials)

| Target | R-Multiple | Action |
|--------|-----------|--------|
| TP1 | 2R | Close 50%, move stop to breakeven |
| TP2 | 3R | Close 30%, trail stop to TP1 |
| TP3 | 5R | Close remaining 20% |

---

## Project Structure

```
src/
├── main.py                  # End-to-end backtest pipeline runner
├── live.py                  # Live paper trading entry point
├── data/
│   └── loader.py            # Data loading (yfinance) & synthetic generation
├── detectors/
│   ├── swing.py             # Swing highs/lows & equal-level detection
│   ├── liquidity.py         # Liquidity pool mapping & sweep detection
│   ├── zones.py             # FVG & Order Block detection
│   └── structure.py         # BOS/CHoCH, displacement, inducement detection
├── strategy/
│   ├── lit_strategy.py      # Core LIT strategy engine & position manager
│   └── benchmarks.py        # Benchmark strategies (random, MA crossover, etc.)
├── backtest/
│   ├── engine.py            # Bar-by-bar backtest engine & walk-forward analysis
│   └── kelly.py             # Kelly Criterion position sizing
├── broker/
│   ├── config.py            # OANDA configuration & environment loading
│   ├── client.py            # OANDA v20 REST API client (orders, trades, candles)
│   ├── data_feed.py         # Live candle polling & accumulation
│   ├── executor.py          # Signal-to-order execution with risk-based sizing
│   ├── position_sync.py     # Live 50/30/20 partial TP management via API
│   └── live_runner.py       # Main event loop (poll, detect, signal, execute)
└── analysis/
    └── hypothesis_tests.py  # Statistical hypothesis testing (scipy)
```

---

## Setup

```bash
pip install -r requirements.txt
```

**Requirements:** Python 3.10+, numpy, pandas, yfinance, scipy, requests

---

## Backtesting

### Run the full backtest pipeline

```bash
python -m src.main                       # defaults: EURUSD, 5min, 6 months
python -m src.main GBPUSD 15min 12       # custom pair, timeframe, months
```

### Use programmatically

```python
from src.main import run_full_backtest, print_summary

results = run_full_backtest(pair="EURUSD", timeframe="5min", months=6)
print_summary(results)
```

### Run individual detectors

```python
from src.detectors.swing import SwingDetector
from src.detectors.liquidity import LiquidityMapper, SweepDetector
from src.detectors.zones import FVGDetector, OrderBlockDetector
from src.detectors.structure import StructureDetector, DisplacementDetector

swings = SwingDetector.detect_swings(df, lookback=5)
fvgs = FVGDetector.detect_fvgs(df, min_gap_atr_mult=0.25)
```

---

## Live Paper Trading (OANDA)

The system connects to OANDA's v20 practice API to run the full LIT pipeline against real-time forex data, placing and managing orders on a paper account.

### What it does

1. **Fetches 1000 historical M5 + H1 candles** to warm up all structural detectors
2. **Polls every 5 seconds** for new complete candles
3. **Re-runs the full detector pipeline** on each new bar (swings, liquidity pools, sweeps, FVGs, order blocks, BOS/CHoCH, displacements, inducements)
4. **Scans for LIT setups** using the same `LITStrategy.scan_for_setup()` as backtesting
5. **Executes orders on OANDA** — limit orders for Model A/B, market orders for Model C
6. **Manages positions** with the 50/30/20 partial TP scheme via the OANDA trade API
7. **Circuit breaker** pauses new signals if daily loss exceeds the configured threshold

### Prerequisites

1. Create a free OANDA practice account at [oanda.com](https://www.oanda.com/)
2. Generate an API token from your account settings (Account > Manage API Access)

### Configuration

Copy the template and fill in your credentials:

```bash
cp .env.template .env
```

```env
# Required
OANDA_API_TOKEN=your_practice_api_token_here
OANDA_ACCOUNT_ID=your_account_id_here

# Optional — defaults shown
OANDA_INSTRUMENT=EUR_USD
OANDA_API_URL=https://api-fxpractice.oanda.com
OANDA_LTF=M5
OANDA_HTF=H1
OANDA_RISK_PCT=1.0
OANDA_POLL_INTERVAL=5.0
OANDA_MAX_DAILY_LOSS_PCT=3.0
```

If you have your API token but don't know your account ID, fetch it:

```bash
curl -s -H "Authorization: Bearer YOUR_TOKEN" \
  https://api-fxpractice.oanda.com/v3/accounts
```

### Running

```bash
# Load env and run
source .env && python -m src.live

# With CLI overrides
source .env && python -m src.live --instrument GBPUSD --risk-pct 0.5

# Debug logging
source .env && python -m src.live --log-level DEBUG
```

**CLI options:**

| Flag | Description | Default |
|------|-------------|---------|
| `--instrument` | Trading pair (e.g. EURUSD, GBP_USD) | EUR_USD |
| `--ltf` | Lower timeframe (M1, M5, M15, H1) | M5 |
| `--htf` | Higher timeframe (M15, H1, H4) | H1 |
| `--risk-pct` | Risk per trade as % of equity | 1.0 |
| `--log-level` | DEBUG, INFO, WARNING, ERROR | INFO |

### What to expect

On startup you'll see:

```
LIT Live Paper Trading — Starting
Instrument: EUR_USD
LTF: M5, HTF: H1
Risk: 1.0%, Max daily loss: 3.0%
Account 101-xxx — Balance: 100000.0000, NAV: 100000.0000
Fetching historical data for detector warm-up...
Initial data: 999 LTF bars, 999 HTF bars.
Running initial detector pipeline...
  Found 114 swing points.
  Mapped 115 liquidity pools.
  Detected 113 liquidity sweeps.
  Found 137 FVGs (125 filled).
  Found 2 order blocks.
  Found 62 BOS, 2 CHoCH events. Current structure: bullish.
  Found 32 displacement events.
  Found 288 inducement levels (282 swept).
Entering main poll loop (Ctrl+C to stop)...
```

Signals only fire during kill zones (London 07–10 UTC, NY 12–15 UTC) on Tue/Wed/Thu. Outside those windows the system polls silently.

When a signal fires:

```
SIGNAL: LONG EUR_USD @ 1.08500 (SL=1.08400, TP1=1.08700, TP2=1.08800, TP3=1.09000)
  confidence=75, model=B, setup=judas_swing
Order filled — trade ID: 12345
```

Partial TPs are managed automatically. Ctrl+C triggers graceful shutdown (cancels pending orders, logs final state).

### Design decisions

- **Polling, not streaming** — 5-minute bars don't need tick-level updates; polling every 5s is sufficient and simpler
- **Synchronous** — single instrument, single account; no async complexity needed
- **Full detector re-run per bar** — ~1000 bars with vectorized numpy/pandas takes <1s, well within the 5-minute cadence
- **Dual position tracking** — local state for fast partial TP response, periodic OANDA sync for consistency

---

## Backtest Pipeline

The `run_full_backtest()` function executes six stages:

1. **Data Loading** — Fetches historical OHLCV data via yfinance (falls back to synthetic data)
2. **Session Labeling** — Tags bars with kill zone and session metadata
3. **Structural Detection** — Runs all detectors (swings, liquidity pools, sweeps, FVGs, OBs, BOS/CHoCH, displacements, inducements)
4. **Strategy Backtesting** — Runs the LIT strategy and benchmarks through a zero-lookahead bar-by-bar engine
5. **Hypothesis Testing** — Statistical tests on the detected patterns (e.g., post-sweep reversal significance)
6. **Report Generation** — Consolidated results with detector counts, strategy metrics, and hypothesis verdicts

## Benchmark Strategies

The LIT strategy is compared against:

- **Random Entry** — Random long/short entries with same risk management
- **MA Crossover** — Moving average crossover baseline
- **Naive Sweep** — Enters on any liquidity sweep without the full LIT cycle
- **Traditional S/R** — Classic support/resistance breakout strategy
- **Buy and Hold** — Passive benchmark

## Strategy Configuration

```python
LITStrategy(config={
    "risk_pct": 1.0,            # risk per trade (% of equity)
    "min_rr": 2.0,              # minimum risk-reward ratio
    "min_confidence": 60,       # minimum confidence score (0-100)
    "kill_zone_only": True,     # restrict to kill zones
    "day_filter": ["Tuesday", "Wednesday", "Thursday"],
    "max_trades_per_kz": 1,     # max trades per kill zone session
    "max_trades_per_day": 2,    # max trades per calendar day
})
```
