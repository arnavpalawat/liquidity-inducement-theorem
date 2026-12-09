# Liquidity Inducement Theorem (LIT) Backtesting Engine

A quantitative backtesting framework that tests the **Liquidity Inducement Theorem** — a smart-money trading strategy based on the idea that institutional players engineer liquidity sweeps at key levels before reversing price.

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
7. **Confidence Score** — Must score ≥60/100 across five criteria (HTF bias, sweep, LTF confirmation, kill zone timing, confluence).

### Position Management (50/30/20 Partials)

| Target | R-Multiple | Action |
|--------|-----------|--------|
| TP1 | 2R | Close 50%, move stop to breakeven |
| TP2 | 3R | Close 30%, trail stop to TP1 |
| TP3 | 5R | Close remaining 20% |

## Project Structure

```
src/
├── main.py                  # End-to-end pipeline runner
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
│   └── engine.py            # Bar-by-bar backtest engine & walk-forward analysis
└── analysis/
    └── hypothesis_tests.py  # Statistical hypothesis testing (scipy)
```

## Setup

```bash
pip install -r requirements.txt
```

**Requirements:** Python 3.10+, numpy, pandas, yfinance, scipy

## Usage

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

## Pipeline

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

## Configuration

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
