"""
Main runner for the Liquidity Inducement Theorem (LIT) backtesting system.

Ties together all modules: data loading/generation, structural detectors,
strategy engines, backtest execution, and statistical analysis.

Usage::

    python -m src.main
    # or
    from src.main import run_full_backtest, print_summary
    results = run_full_backtest(pair='EURUSD', timeframe='5min', months=6)
    print_summary(results)
"""

from __future__ import annotations

import logging
import sys
import time as _time
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Data layer
# ---------------------------------------------------------------------------
from src.data.loader import (
    DataLoader,
    SessionLabeler,
    generate_sample_data,
)

# ---------------------------------------------------------------------------
# Detectors
# ---------------------------------------------------------------------------
from src.detectors.swing import (
    EqualLevel,
    EqualLevelDetector,
    SwingDetector,
)
from src.detectors.liquidity import (
    LiquidityMapper,
    LiquidityPool,
    Sweep,
    SweepDetector,
)
from src.detectors.zones import (
    FairValueGap,
    FVGDetector,
    OrderBlock,
    OrderBlockDetector,
)
from src.detectors.structure import (
    Displacement,
    DisplacementDetector,
    Inducement,
    InducementDetector,
    MarketStructure,
    StructureBreak,
    StructureDetector,
)

# ---------------------------------------------------------------------------
# Strategy layer (stubs -- will be populated in later phases)
# ---------------------------------------------------------------------------
try:
    from src.strategy.lit_strategy import LITStrategy
    from src.strategy.benchmarks import (
        RandomEntryStrategy,
        MACrossoverStrategy,
        NaiveSweepStrategy,
        TraditionalSRStrategy,
        BuyAndHoldStrategy,
    )
    _STRATEGY_AVAILABLE = True
except ImportError:
    _STRATEGY_AVAILABLE = False

# ---------------------------------------------------------------------------
# Backtest engine (stub -- will be populated in later phases)
# ---------------------------------------------------------------------------
try:
    from src.backtest.engine import BacktestEngine, BacktestResult, WalkForwardEngine
    _BACKTEST_AVAILABLE = True
except ImportError:
    _BACKTEST_AVAILABLE = False

# ---------------------------------------------------------------------------
# Analysis layer (stub -- will be populated in later phases)
# ---------------------------------------------------------------------------
try:
    from src.analysis.hypothesis_tests import (
        HypothesisTester,
        ResultsReporter,
        MonteCarloAnalyzer,
        AttributionAnalyzer,
    )
    _ANALYSIS_AVAILABLE = True
except ImportError:
    _ANALYSIS_AVAILABLE = False

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
logger = logging.getLogger(__name__)

# Timeframe string -> minutes mapping for sample data generation
_TIMEFRAME_MINUTES: Dict[str, int] = {
    "1min": 1,
    "5min": 5,
    "15min": 15,
    "1h": 60,
    "4h": 240,
}

# Timeframe string -> DataLoader timeframe key mapping
_TIMEFRAME_TO_LOADER: Dict[str, str] = {
    "1min": "M1",
    "5min": "M5",
    "15min": "M15",
    "1h": "H1",
    "4h": "H4",
}


# =========================================================================
# Helper: prepare OHLCV DataFrame for detectors
# =========================================================================

def _prepare_detector_df(df: pd.DataFrame) -> pd.DataFrame:
    """Convert a DataLoader-style DataFrame (capitalized columns, DatetimeIndex)
    into the lowercase-column format expected by the detector modules.

    The detectors expect columns: timestamp, open, high, low, close, volume.
    """
    det_df = df.copy()

    # Map capitalized columns to lowercase
    rename_map = {
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Volume": "volume",
    }
    det_df = det_df.rename(columns=rename_map)

    # Ensure a 'timestamp' column exists (from the index)
    if "timestamp" not in det_df.columns:
        det_df["timestamp"] = det_df.index

    det_df = det_df.reset_index(drop=True)
    return det_df


# =========================================================================
# Helper: convert swing DataFrame rows to dict format for StructureDetector
# =========================================================================

def _swings_to_dicts(swings_df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Convert the SwingDetector output DataFrame into the list-of-dicts
    format expected by StructureDetector and InducementDetector.

    SwingDetector outputs columns: timestamp, price, swing_type, strength.
    StructureDetector expects dicts with keys: type, price, bar_idx.
    """
    records: List[Dict[str, Any]] = []
    has_confirmed = "confirmed_at" in swings_df.columns
    for _, row in swings_df.iterrows():
        bar_idx = int(row.name) if isinstance(row.name, (int, np.integer)) else 0
        records.append({
            "type": row["swing_type"],       # 'high' or 'low'
            "price": float(row["price"]),
            "bar_idx": bar_idx,
            "timestamp": row["timestamp"],
            "confirmed_at": int(row["confirmed_at"]) if has_confirmed else bar_idx,
        })
    return records


# =========================================================================
# Core: load or generate data
# =========================================================================

def _load_or_generate_data(
    pair: str,
    timeframe: str,
    months: int,
) -> pd.DataFrame:
    """Try to load real data via DataLoader; fall back to synthetic data.

    Parameters
    ----------
    pair : str
        Instrument pair, e.g. ``'EURUSD'``.
    timeframe : str
        Bar interval, e.g. ``'5min'``.
    months : int
        Months of history to load/generate.

    Returns
    -------
    pd.DataFrame
        OHLCV DataFrame with capitalized columns and UTC DatetimeIndex.
    """
    loader_tf = _TIMEFRAME_TO_LOADER.get(timeframe)
    tf_minutes = _TIMEFRAME_MINUTES.get(timeframe, 5)

    # Attempt real data download
    if loader_tf is not None:
        try:
            loader = DataLoader(symbol=pair, timeframe=loader_tf)
            period = f"{months}mo" if months <= 24 else "max"
            df = loader.load(period=period)
            if df is not None and not df.empty and len(df) > 100:
                logger.info(
                    "Loaded %d bars of real %s %s data.", len(df), pair, timeframe
                )
                return df
        except Exception as exc:
            logger.warning(
                "Could not load real data for %s/%s: %s. Falling back to synthetic.",
                pair,
                timeframe,
                exc,
            )

    # Fall back to synthetic data
    logger.info("Generating synthetic %s data (%d months, %s).", pair, months, timeframe)
    df = generate_sample_data(
        symbol=pair,
        months=months,
        timeframe_minutes=tf_minutes,
        seed=42,
    )
    return df


# =========================================================================
# Core: run all detectors
# =========================================================================

def _run_detectors(
    df: pd.DataFrame,
    det_df: pd.DataFrame,
) -> Dict[str, Any]:
    """Run every structural detector on the prepared data.

    Parameters
    ----------
    df : pd.DataFrame
        Session-labeled OHLCV data (capitalized columns).
    det_df : pd.DataFrame
        Lowercase-column copy for detectors.

    Returns
    -------
    dict
        Keys: swings, equal_highs, equal_lows, liquidity_pools, sweeps,
        fvgs, order_blocks, structure_breaks, market_structure,
        displacements, inducements.
    """
    results: Dict[str, Any] = {}

    # --- 1. Swing detection ---
    logger.info("Running swing detection...")
    swings = SwingDetector.detect_swings(det_df, lookback=5)
    results["swings"] = swings
    logger.info("  Found %d swing points.", len(swings))

    # --- 2. Equal highs / lows ---
    logger.info("Running equal-level detection...")
    equal_highs = EqualLevelDetector.detect_equal_highs(det_df, swings, tolerance_atr_mult=0.1)
    equal_lows = EqualLevelDetector.detect_equal_lows(det_df, swings, tolerance_atr_mult=0.1)
    results["equal_highs"] = equal_highs
    results["equal_lows"] = equal_lows
    logger.info("  Found %d equal-high clusters, %d equal-low clusters.",
                len(equal_highs), len(equal_lows))

    # --- 3. Liquidity pool mapping ---
    logger.info("Running liquidity pool mapping...")
    mapper = LiquidityMapper(round_number_tick=0.0100)
    # Build a swings-format DataFrame for the mapper (expects 'type' column
    # with values 'swing_high'/'swing_low')
    swings_for_mapper = swings.copy()
    if not swings_for_mapper.empty:
        swings_for_mapper["type"] = swings_for_mapper["swing_type"].map(
            {"high": "swing_high", "low": "swing_low"}
        )
    pools = mapper.map_pools(det_df, swings=swings_for_mapper)
    results["liquidity_pools"] = pools
    logger.info("  Mapped %d liquidity pools.", len(pools))

    # --- 4. Liquidity sweep detection ---
    logger.info("Running sweep detection...")
    sweep_detector = SweepDetector(
        min_exceed_pips=1.0,
        max_bars_to_close=5,
        pip_size=0.0001,
    )
    sweeps = sweep_detector.detect_sweeps(det_df, pools)
    results["sweeps"] = sweeps
    logger.info("  Detected %d liquidity sweeps.", len(sweeps))

    # --- 5. FVG detection ---
    logger.info("Running FVG detection...")
    fvgs = FVGDetector.detect_fvgs(det_df, min_gap_atr_mult=0.25)
    FVGDetector.update_fvg_status(fvgs, det_df, current_idx=len(det_df) - 1)
    results["fvgs"] = fvgs
    filled_count = sum(1 for f in fvgs if f.filled)
    logger.info("  Found %d FVGs (%d filled).", len(fvgs), filled_count)

    # --- 6. Order block detection ---
    logger.info("Running order block detection...")
    obs = OrderBlockDetector.detect_order_blocks(
        det_df, fvgs, displacement_atr_mult=1.5
    )
    OrderBlockDetector.update_ob_mitigation(obs, det_df, current_idx=len(det_df) - 1)
    results["order_blocks"] = obs
    logger.info("  Found %d order blocks.", len(obs))

    # --- 7. BOS / CHoCH detection ---
    logger.info("Running structure (BOS/CHoCH) detection...")
    swing_dicts = _swings_to_dicts(swings)
    structure_detector = StructureDetector(body_confirm=True)
    structure_breaks, market_structure = structure_detector.detect_structure(
        det_df, swing_dicts
    )
    results["structure_breaks"] = structure_breaks
    results["market_structure"] = market_structure
    bos_count = sum(1 for b in structure_breaks if b.break_type == "bos")
    choch_count = sum(1 for b in structure_breaks if b.break_type == "choch")
    logger.info("  Found %d BOS, %d CHoCH events. Current structure: %s.",
                bos_count, choch_count, market_structure.value)

    # --- 8. Displacement detection ---
    logger.info("Running displacement detection...")
    disp_detector = DisplacementDetector(
        atr_period=14,
        body_atr_min=1.5,
        max_wick_ratio=0.5,
    )
    displacements = disp_detector.detect_displacements(det_df)
    results["displacements"] = displacements
    logger.info("  Found %d displacement events.", len(displacements))

    # --- 9. Inducement detection ---
    logger.info("Running inducement detection...")
    ind_detector = InducementDetector(equal_level_tolerance=0.0005)
    inducements = ind_detector.detect_inducement(
        det_df, swing_dicts, structure_breaks
    )
    results["inducements"] = inducements
    swept_ind = sum(1 for i in inducements if i.swept)
    logger.info("  Found %d inducement levels (%d swept).", len(inducements), swept_ind)

    return results


# =========================================================================
# Core: run strategies through backtest engine
# =========================================================================

def _run_strategies(
    df: pd.DataFrame,
    det_df: pd.DataFrame,
    detector_results: Dict[str, Any],
) -> Dict[str, Any]:
    """Run the LIT strategy and all benchmarks through the backtest engine.

    If the strategy/backtest modules are not yet implemented, returns
    placeholder results.

    Returns
    -------
    dict
        Keys: strategy name -> backtest result dict.
    """
    strategy_results: Dict[str, Any] = {}

    if not _STRATEGY_AVAILABLE or not _BACKTEST_AVAILABLE:
        logger.warning(
            "Strategy and/or backtest modules not yet implemented. "
            "Returning placeholder results."
        )
        placeholder_names = [
            "LIT_ISR",
            "LIT_ModelA",
            "LIT_ModelB",
            "Random_Entry",
            "MA_Crossover",
            "Naive_Sweep",
            "Traditional_SR",
        ]
        for name in placeholder_names:
            strategy_results[name] = _placeholder_strategy_result(name)
        return strategy_results

    # --- Full strategy execution (when modules are available) ---
    engine = BacktestEngine()

    # LIT ISR (full strategy)
    lit_strategy = LITStrategy(detector_results=detector_results)
    strategy_results["LIT_ISR"] = engine.run(df, lit_strategy, detector_results=detector_results)

    # Benchmarks
    strategy_results["Random_Entry"] = engine.run(df, RandomEntryStrategy())
    strategy_results["MA_Crossover"] = engine.run(df, MACrossoverStrategy())
    strategy_results["Naive_Sweep"] = engine.run(
        df, NaiveSweepStrategy(), detector_results=detector_results
    )
    strategy_results["Traditional_SR"] = engine.run(
        df, TraditionalSRStrategy(), detector_results=detector_results
    )

    return strategy_results


def _placeholder_strategy_result(name: str) -> Dict[str, Any]:
    """Return a placeholder result dict for strategies not yet implemented."""
    return {
        "strategy_name": name,
        "total_trades": 0,
        "win_rate": None,
        "profit_factor": None,
        "sharpe_ratio": None,
        "sortino_ratio": None,
        "max_drawdown_pct": None,
        "expectancy_r": None,
        "avg_win_r": None,
        "avg_loss_r": None,
        "equity_curve": None,
        "trades": [],
        "status": "NOT_IMPLEMENTED",
    }


# =========================================================================
# Core: run hypothesis tests
# =========================================================================

def _run_hypothesis_tests(
    det_df: pd.DataFrame,
    detector_results: Dict[str, Any],
) -> Dict[str, Any]:
    """Run the Phase 2 hypothesis tests.

    If the analysis module is not yet implemented, returns placeholders.
    """
    if not _ANALYSIS_AVAILABLE:
        logger.warning(
            "Analysis module not yet implemented. Returning placeholder hypothesis results."
        )
        hypotheses = [
            "H2.1_Liquidity_Pools_Predictable",
            "H2.2_Post_Sweep_Reversal",
            "H2.3_FVG_Fill_Reaction",
            "H2.4_Order_Block_Reaction",
            "H2.5_Kill_Zone_Timing",
            "H2.6_CHoCH_After_Sweep",
            "H2.7_Full_Inducement_Cycle",
        ]
        return {
            h: {
                "h0": "TBD",
                "test_statistic": None,
                "p_value": None,
                "effect_size": None,
                "verdict": "NOT_TESTED",
            }
            for h in hypotheses
        }

    try:
        tester = HypothesisTester()
        return tester.run_all(det_df, detector_results)
    except Exception as exc:
        logger.warning("Hypothesis tests failed: %s", exc)
        return {}


# =========================================================================
# Core: generate results report
# =========================================================================

def _generate_report(
    detector_results: Dict[str, Any],
    strategy_results: Dict[str, Any],
    hypothesis_results: Dict[str, Any],
    pair: str,
    timeframe: str,
    n_bars: int,
) -> Dict[str, Any]:
    """Compile all results into a single report dict.

    If the analysis module is available, also generates formatted output.
    """
    report: Dict[str, Any] = {
        "metadata": {
            "pair": pair,
            "timeframe": timeframe,
            "n_bars": n_bars,
            "run_timestamp": datetime.utcnow().isoformat(),
        },
        "detector_summary": {
            "swing_points": len(detector_results.get("swings", [])),
            "equal_high_clusters": len(detector_results.get("equal_highs", [])),
            "equal_low_clusters": len(detector_results.get("equal_lows", [])),
            "liquidity_pools": len(detector_results.get("liquidity_pools", [])),
            "sweeps": len(detector_results.get("sweeps", [])),
            "fvgs": len(detector_results.get("fvgs", [])),
            "order_blocks": len(detector_results.get("order_blocks", [])),
            "bos_events": sum(
                1 for b in detector_results.get("structure_breaks", [])
                if b.break_type == "bos"
            ),
            "choch_events": sum(
                1 for b in detector_results.get("structure_breaks", [])
                if b.break_type == "choch"
            ),
            "displacements": len(detector_results.get("displacements", [])),
            "inducements": len(detector_results.get("inducements", [])),
            "market_structure": detector_results.get(
                "market_structure", MarketStructure.UNDEFINED
            ).value,
        },
        "strategy_results": strategy_results,
        "hypothesis_results": hypothesis_results,
    }

    return report


# =========================================================================
# Public API
# =========================================================================

def run_full_backtest(
    pair: str = "EURUSD",
    timeframe: str = "5min",
    months: int = 6,
) -> Dict[str, Any]:
    """Run the complete LIT backtesting pipeline end-to-end.

    Parameters
    ----------
    pair : str
        Instrument pair (default ``'EURUSD'``).
    timeframe : str
        Bar interval (default ``'5min'``). Supported: ``'1min'``,
        ``'5min'``, ``'15min'``, ``'1h'``, ``'4h'``.
    months : int
        Months of historical data (default 6).

    Returns
    -------
    dict
        Comprehensive results containing:
        - ``metadata``: run parameters
        - ``detector_summary``: counts of detected structures
        - ``strategy_results``: per-strategy performance metrics
        - ``hypothesis_results``: Phase 2 hypothesis test outcomes
        - ``raw``: raw detector outputs for further analysis
    """
    t0 = _time.time()
    logger.info("=" * 70)
    logger.info("LIT Full Backtest  |  %s  %s  %d months", pair, timeframe, months)
    logger.info("=" * 70)

    # --- Step 1: Load or generate data ---
    logger.info("[1/6] Loading data...")
    df = _load_or_generate_data(pair, timeframe, months)
    logger.info("  Data shape: %s  |  Range: %s to %s",
                df.shape, df.index[0], df.index[-1])

    # --- Step 2: Session labeling & kill zones ---
    logger.info("[2/6] Labeling sessions and kill zones...")
    labeler = SessionLabeler()
    df = labeler.label(df)
    logger.info("  Sessions labeled. Columns: %s", list(df.columns))

    # --- Step 3: Prepare detector DataFrame and run all detectors ---
    logger.info("[3/6] Running structural detectors...")
    det_df = _prepare_detector_df(df)
    detector_results = _run_detectors(df, det_df)

    # --- Step 4: Run strategies through backtest engine ---
    logger.info("[4/6] Running strategy backtests...")
    strategy_results = _run_strategies(df, det_df, detector_results)

    # --- Step 5: Run hypothesis tests ---
    logger.info("[5/6] Running hypothesis tests...")
    hypothesis_results = _run_hypothesis_tests(det_df, detector_results)

    # --- Step 6: Generate consolidated report ---
    logger.info("[6/6] Generating results report...")
    report = _generate_report(
        detector_results=detector_results,
        strategy_results=strategy_results,
        hypothesis_results=hypothesis_results,
        pair=pair,
        timeframe=timeframe,
        n_bars=len(df),
    )

    # Attach raw detector outputs for downstream analysis
    report["raw"] = detector_results

    elapsed = _time.time() - t0
    logger.info("Backtest complete in %.1f seconds.", elapsed)

    return report


# =========================================================================
# Summary printer
# =========================================================================

def print_summary(results: Dict[str, Any]) -> None:
    """Print a formatted summary of the backtest results to stdout.

    Parameters
    ----------
    results : dict
        Output of :func:`run_full_backtest`.
    """
    meta = results.get("metadata", {})
    det = results.get("detector_summary", {})
    strat = results.get("strategy_results", {})
    hyp = results.get("hypothesis_results", {})

    sep = "=" * 70
    thin_sep = "-" * 70

    print()
    print(sep)
    print("  LIT BACKTEST RESULTS SUMMARY")
    print(sep)
    print(f"  Pair:        {meta.get('pair', 'N/A')}")
    print(f"  Timeframe:   {meta.get('timeframe', 'N/A')}")
    print(f"  Bars:        {meta.get('n_bars', 'N/A')}")
    print(f"  Run time:    {meta.get('run_timestamp', 'N/A')}")
    print()

    # --- Detector summary ---
    print(thin_sep)
    print("  DETECTOR SUMMARY")
    print(thin_sep)
    for key, value in det.items():
        label = key.replace("_", " ").title()
        print(f"    {label:<30s} {value}")
    print()

    # --- Strategy results ---
    print(thin_sep)
    print("  STRATEGY PERFORMANCE")
    print(thin_sep)
    header = (
        f"  {'Strategy':<20s} {'Trades':>7s} {'Win%':>7s} "
        f"{'PF':>7s} {'Sharpe':>7s} {'MaxDD':>8s} {'Expect':>8s} {'Status':<15s}"
    )
    print(header)
    print("  " + "-" * (len(header) - 2))

    for name, res in strat.items():
        trades = res.get("total_trades", 0)
        wr = _fmt_pct(res.get("win_rate"))
        pf = _fmt_float(res.get("profit_factor"))
        sr = _fmt_float(res.get("sharpe_ratio"))
        mdd = _fmt_pct(res.get("max_drawdown_pct"))
        exp = _fmt_float(res.get("expectancy_r"))
        status = res.get("status", "OK")
        print(
            f"  {name:<20s} {trades:>7d} {wr:>7s} "
            f"{pf:>7s} {sr:>7s} {mdd:>8s} {exp:>8s} {status:<15s}"
        )
    print()

    # --- Hypothesis test results ---
    print(thin_sep)
    print("  HYPOTHESIS TEST RESULTS")
    print(thin_sep)
    hyp_header = (
        f"  {'Hypothesis':<40s} {'p-value':>8s} {'Effect':>8s} {'Verdict':<15s}"
    )
    print(hyp_header)
    print("  " + "-" * (len(hyp_header) - 2))

    for hyp_name, hyp_res in hyp.items():
        pval = _fmt_float(hyp_res.get("p_value"))
        effect = _fmt_float(hyp_res.get("effect_size"))
        verdict = hyp_res.get("verdict", "N/A")
        # Truncate long hypothesis names
        display_name = hyp_name[:38] if len(hyp_name) > 38 else hyp_name
        print(f"  {display_name:<40s} {pval:>8s} {effect:>8s} {verdict:<15s}")
    print()

    print(sep)
    print("  END OF SUMMARY")
    print(sep)
    print()


# =========================================================================
# Formatting helpers
# =========================================================================

def _fmt_float(value: Optional[float], decimals: int = 3) -> str:
    """Format a float for display, returning 'N/A' if None."""
    if value is None:
        return "N/A"
    return f"{value:.{decimals}f}"


def _fmt_pct(value: Optional[float], decimals: int = 1) -> str:
    """Format a float as a percentage string, returning 'N/A' if None."""
    if value is None:
        return "N/A"
    return f"{value * 100:.{decimals}f}%"


# =========================================================================
# Entry point
# =========================================================================

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Parse optional CLI arguments
    pair = "EURUSD"
    timeframe = "5min"
    months = 6

    args = sys.argv[1:]
    if len(args) >= 1:
        pair = args[0]
    if len(args) >= 2:
        timeframe = args[1]
    if len(args) >= 3:
        try:
            months = int(args[2])
        except ValueError:
            logger.error("Invalid months argument: %s. Using default 6.", args[2])

    results = run_full_backtest(pair=pair, timeframe=timeframe, months=months)
    print_summary(results)
