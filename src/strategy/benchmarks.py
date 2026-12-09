"""
Benchmark strategies for comparing against the LIT (Liquidity Inducement
Theorem) trading strategy.

These strategies are intentionally simpler than LIT and exist solely to
provide a performance baseline.  All strategies (except BuyAndHold) emit
the same ``TradeSignal`` dataclass so that the backtesting engine can
evaluate them on equal footing.

Dependencies: numpy, pandas, dataclasses (stdlib).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Shared data-class
# ---------------------------------------------------------------------------

@dataclass
class TradeSignal:
    """A single trade setup emitted by any strategy."""

    direction: str  # 'long' or 'short'
    entry_price: float
    stop_loss: float
    tp1: float
    tp2: float
    tp3: float
    entry_bar_idx: int
    entry_timestamp: Any
    setup_type: str
    entry_model: str
    confidence_score: int
    htf_bias: str
    risk_reward: float


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average True Range over *period* bars."""
    high = df["high"].values
    low = df["low"].values
    close = df["close"].values

    prev_close = np.roll(close, 1)
    prev_close[0] = close[0]

    tr = np.maximum(
        high - low,
        np.maximum(np.abs(high - prev_close), np.abs(low - prev_close)),
    )
    return pd.Series(tr, index=df.index).rolling(window=period, min_periods=1).mean()


def _in_kill_zone(ts: pd.Timestamp) -> bool:
    """Return True if *ts* falls inside a London or New-York kill zone."""
    hour = ts.hour
    return (7 <= hour < 10) or (12 <= hour < 15)


def _is_valid_day(ts: pd.Timestamp) -> bool:
    """Return True if *ts* is Tuesday, Wednesday, or Thursday (weekday 1-3)."""
    return ts.weekday() in (1, 2, 3)


def _build_signal(
    direction: str,
    entry_price: float,
    atr_value: float,
    bar_idx: int,
    timestamp: Any,
    setup_type: str,
    entry_model: str,
) -> TradeSignal:
    """Build a TradeSignal with standard 2xATR stop and 2R/3R/5R targets."""
    risk = 2.0 * atr_value

    if direction == "long":
        sl = entry_price - risk
        tp1 = entry_price + 2.0 * risk
        tp2 = entry_price + 3.0 * risk
        tp3 = entry_price + 5.0 * risk
    else:
        sl = entry_price + risk
        tp1 = entry_price - 2.0 * risk
        tp2 = entry_price - 3.0 * risk
        tp3 = entry_price - 5.0 * risk

    return TradeSignal(
        direction=direction,
        entry_price=entry_price,
        stop_loss=sl,
        tp1=tp1,
        tp2=tp2,
        tp3=tp3,
        entry_bar_idx=bar_idx,
        entry_timestamp=timestamp,
        setup_type=setup_type,
        entry_model=entry_model,
        confidence_score=50,
        htf_bias="none",
        risk_reward=5.0,  # best-case R:R (TP3)
    )


# ---------------------------------------------------------------------------
# 1. RandomEntryStrategy
# ---------------------------------------------------------------------------

class RandomEntryStrategy:
    """Enter long or short randomly during kill-zone hours on Tue/Wed/Thu.

    Uses the same risk management as LIT: 1 % account risk, SL = 2x ATR(14),
    take-profit levels at 2R, 3R and 5R.

    Parameters
    ----------
    entry_probability : float
        Probability of generating a signal on any single eligible bar.
        Default is 0.02 (2 %).
    """

    def __init__(self, entry_probability: float = 0.02) -> None:
        self.entry_probability = entry_probability

    @property
    def name(self) -> str:
        return "RandomEntry"

    def scan_for_setup(
        self,
        df: pd.DataFrame,
        current_bar_idx: int,
        seed: Optional[int] = None,
    ) -> Optional[TradeSignal]:
        """Maybe emit a random long/short signal at *current_bar_idx*.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame with a ``timestamp`` column.
        current_bar_idx : int
            Index of the bar to evaluate.
        seed : int, optional
            If provided, seed the RNG for reproducibility.

        Returns
        -------
        TradeSignal or None
        """
        if current_bar_idx < 14:
            return None

        ts = pd.Timestamp(df.at[current_bar_idx, "timestamp"])
        if not (_is_valid_day(ts) and _in_kill_zone(ts)):
            return None

        rng = np.random.default_rng(seed)
        if rng.random() > self.entry_probability:
            return None

        direction = "long" if rng.random() < 0.5 else "short"

        atr = _compute_atr(df)
        atr_value = float(atr.iloc[current_bar_idx])
        if atr_value <= 0 or np.isnan(atr_value):
            return None

        entry_price = float(df.at[current_bar_idx, "close"])

        return _build_signal(
            direction=direction,
            entry_price=entry_price,
            atr_value=atr_value,
            bar_idx=current_bar_idx,
            timestamp=ts,
            setup_type="random_entry",
            entry_model="RandomEntry",
        )


# ---------------------------------------------------------------------------
# 2. MACrossoverStrategy
# ---------------------------------------------------------------------------

class MACrossoverStrategy:
    """20/50 moving-average crossover strategy.

    * Long when the 20-period MA crosses above the 50-period MA.
    * Short when the 20-period MA crosses below the 50-period MA.

    Only trades during kill-zone hours on Tue/Wed/Thu for a fair comparison
    with LIT.

    Parameters
    ----------
    fast_period : int
        Fast MA look-back (default 20).
    slow_period : int
        Slow MA look-back (default 50).
    """

    def __init__(self, fast_period: int = 20, slow_period: int = 50) -> None:
        self.fast_period = fast_period
        self.slow_period = slow_period

    @property
    def name(self) -> str:
        return "MACrossover"

    def scan_for_setup(
        self,
        df: pd.DataFrame,
        current_bar_idx: int,
    ) -> Optional[TradeSignal]:
        """Check for an MA crossover at *current_bar_idx*.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame with ``timestamp`` and ``close`` columns.
        current_bar_idx : int
            Index of the bar to evaluate.

        Returns
        -------
        TradeSignal or None
        """
        min_bars = max(self.slow_period + 1, 15)
        if current_bar_idx < min_bars:
            return None

        ts = pd.Timestamp(df.at[current_bar_idx, "timestamp"])
        if not (_is_valid_day(ts) and _in_kill_zone(ts)):
            return None

        close = df["close"].values.astype(float)

        fast_now = np.mean(close[current_bar_idx - self.fast_period + 1 : current_bar_idx + 1])
        fast_prev = np.mean(close[current_bar_idx - self.fast_period : current_bar_idx])
        slow_now = np.mean(close[current_bar_idx - self.slow_period + 1 : current_bar_idx + 1])
        slow_prev = np.mean(close[current_bar_idx - self.slow_period : current_bar_idx])

        # Detect crossover
        if fast_prev <= slow_prev and fast_now > slow_now:
            direction = "long"
        elif fast_prev >= slow_prev and fast_now < slow_now:
            direction = "short"
        else:
            return None

        atr = _compute_atr(df)
        atr_value = float(atr.iloc[current_bar_idx])
        if atr_value <= 0 or np.isnan(atr_value):
            return None

        entry_price = float(close[current_bar_idx])

        return _build_signal(
            direction=direction,
            entry_price=entry_price,
            atr_value=atr_value,
            bar_idx=current_bar_idx,
            timestamp=ts,
            setup_type="ma_crossover",
            entry_model="MACrossover",
        )


# ---------------------------------------------------------------------------
# 3. NaiveSweepStrategy
# ---------------------------------------------------------------------------

class NaiveSweepStrategy:
    """Enter on ANY liquidity sweep without HTF bias, CHoCH, or OB/FVG.

    Pure mean-reversion on sweeps:
    * Price sweeps above a swing high and closes back below -> short.
    * Price sweeps below a swing low and closes back above  -> long.

    This isolates whether the edge comes from the sweep concept alone or
    from LIT's additional confluence filters.

    Parameters
    ----------
    proximity_atr_mult : float
        A sweep is detected when the bar's wick exceeds the swing level by
        at most this multiple of ATR (default 1.0).
    """

    def __init__(self, proximity_atr_mult: float = 1.0) -> None:
        self.proximity_atr_mult = proximity_atr_mult

    @property
    def name(self) -> str:
        return "NaiveSweep"

    def scan_for_setup(
        self,
        df: pd.DataFrame,
        swings: pd.DataFrame,
        current_bar_idx: int,
    ) -> Optional[TradeSignal]:
        """Check for a naive sweep setup at *current_bar_idx*.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame with ``timestamp``, ``open``, ``high``, ``low``,
            ``close`` columns.
        swings : pd.DataFrame
            Output of ``SwingDetector.detect_swings`` with columns
            ``timestamp``, ``price``, ``swing_type``.
        current_bar_idx : int
            Index of the bar to evaluate.

        Returns
        -------
        TradeSignal or None
        """
        if current_bar_idx < 14 or swings.empty:
            return None

        ts = pd.Timestamp(df.at[current_bar_idx, "timestamp"])
        if not (_is_valid_day(ts) and _in_kill_zone(ts)):
            return None

        bar_high = float(df.at[current_bar_idx, "high"])
        bar_low = float(df.at[current_bar_idx, "low"])
        bar_close = float(df.at[current_bar_idx, "close"])
        bar_open = float(df.at[current_bar_idx, "open"])

        atr = _compute_atr(df)
        atr_value = float(atr.iloc[current_bar_idx])
        if atr_value <= 0 or np.isnan(atr_value):
            return None

        tolerance = atr_value * self.proximity_atr_mult

        # Only consider swing points that formed BEFORE the current bar.
        prior_swings = swings[swings["timestamp"] < ts]
        if prior_swings.empty:
            return None

        swing_highs = prior_swings[prior_swings["swing_type"] == "high"]["price"].values
        swing_lows = prior_swings[prior_swings["swing_type"] == "low"]["price"].values

        # --- Check for sweep of a swing high (bearish signal) ---
        if len(swing_highs) > 0:
            for level in reversed(swing_highs):  # most recent first
                swept_above = bar_high > level
                within_tolerance = (bar_high - level) <= tolerance
                closed_below = bar_close < level
                if swept_above and within_tolerance and closed_below:
                    return _build_signal(
                        direction="short",
                        entry_price=bar_close,
                        atr_value=atr_value,
                        bar_idx=current_bar_idx,
                        timestamp=ts,
                        setup_type="naive_sweep_high",
                        entry_model="NaiveSweep",
                    )

        # --- Check for sweep of a swing low (bullish signal) ---
        if len(swing_lows) > 0:
            for level in reversed(swing_lows):
                swept_below = bar_low < level
                within_tolerance = (level - bar_low) <= tolerance
                closed_above = bar_close > level
                if swept_below and within_tolerance and closed_above:
                    return _build_signal(
                        direction="long",
                        entry_price=bar_close,
                        atr_value=atr_value,
                        bar_idx=current_bar_idx,
                        timestamp=ts,
                        setup_type="naive_sweep_low",
                        entry_model="NaiveSweep",
                    )

        return None


# ---------------------------------------------------------------------------
# 4. TraditionalSRStrategy
# ---------------------------------------------------------------------------

class TraditionalSRStrategy:
    """Enter at untested support/resistance zones (swing highs/lows).

    * Buy when price first touches a swing-low support level.
    * Sell when price first touches a swing-high resistance level.

    No sweep requirement -- the trade fires on the initial touch, unlike LIT
    which waits for a sweep *through* the level.

    Parameters
    ----------
    touch_atr_mult : float
        A "touch" is detected when the bar's range comes within this ATR
        multiple of the swing level (default 0.5).
    lookback_bars : int
        Only consider swing levels that formed within this many bars of the
        current bar (default 200).
    """

    def __init__(
        self,
        touch_atr_mult: float = 0.5,
        lookback_bars: int = 200,
    ) -> None:
        self.touch_atr_mult = touch_atr_mult
        self.lookback_bars = lookback_bars
        self._tested_levels: set = set()

    @property
    def name(self) -> str:
        return "TraditionalSR"

    def reset(self) -> None:
        """Clear the set of already-tested levels (call between test runs)."""
        self._tested_levels.clear()

    def scan_for_setup(
        self,
        df: pd.DataFrame,
        swings: pd.DataFrame,
        current_bar_idx: int,
    ) -> Optional[TradeSignal]:
        """Check for a first-touch S/R setup at *current_bar_idx*.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame.
        swings : pd.DataFrame
            Output of ``SwingDetector.detect_swings``.
        current_bar_idx : int
            Index of the bar to evaluate.

        Returns
        -------
        TradeSignal or None
        """
        if current_bar_idx < 14 or swings.empty:
            return None

        ts = pd.Timestamp(df.at[current_bar_idx, "timestamp"])
        if not (_is_valid_day(ts) and _in_kill_zone(ts)):
            return None

        bar_high = float(df.at[current_bar_idx, "high"])
        bar_low = float(df.at[current_bar_idx, "low"])
        bar_close = float(df.at[current_bar_idx, "close"])

        atr = _compute_atr(df)
        atr_value = float(atr.iloc[current_bar_idx])
        if atr_value <= 0 or np.isnan(atr_value):
            return None

        tolerance = atr_value * self.touch_atr_mult

        # Only consider swings that formed before the current bar and within
        # the lookback window.
        earliest_idx = max(0, current_bar_idx - self.lookback_bars)
        earliest_ts = pd.Timestamp(df.at[earliest_idx, "timestamp"])
        prior_swings = swings[
            (swings["timestamp"] < ts) & (swings["timestamp"] >= earliest_ts)
        ]
        if prior_swings.empty:
            return None

        # --- Resistance touch (short) ---
        resistance_levels = prior_swings[prior_swings["swing_type"] == "high"]
        for _, row in resistance_levels.iterrows():
            level = float(row["price"])
            level_key = ("high", round(level, 10))
            if level_key in self._tested_levels:
                continue
            if abs(bar_high - level) <= tolerance and bar_close < level:
                self._tested_levels.add(level_key)
                return _build_signal(
                    direction="short",
                    entry_price=bar_close,
                    atr_value=atr_value,
                    bar_idx=current_bar_idx,
                    timestamp=ts,
                    setup_type="sr_resistance_touch",
                    entry_model="TraditionalSR",
                )

        # --- Support touch (long) ---
        support_levels = prior_swings[prior_swings["swing_type"] == "low"]
        for _, row in support_levels.iterrows():
            level = float(row["price"])
            level_key = ("low", round(level, 10))
            if level_key in self._tested_levels:
                continue
            if abs(bar_low - level) <= tolerance and bar_close > level:
                self._tested_levels.add(level_key)
                return _build_signal(
                    direction="long",
                    entry_price=bar_close,
                    atr_value=atr_value,
                    bar_idx=current_bar_idx,
                    timestamp=ts,
                    setup_type="sr_support_touch",
                    entry_model="TraditionalSR",
                )

        return None


# ---------------------------------------------------------------------------
# 5. BuyAndHoldStrategy
# ---------------------------------------------------------------------------

class BuyAndHoldStrategy:
    """Open a long position at the start of the test period and hold.

    No risk management -- full exposure to the underlying instrument.
    This is the simplest possible benchmark: if LIT cannot beat buy-and-hold,
    there is no edge.
    """

    @property
    def name(self) -> str:
        return "BuyAndHold"

    def generate_equity_curve(self, df: pd.DataFrame) -> pd.Series:
        """Return a cumulative-return series for a buy-and-hold position.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame with a ``close`` column.  Must be sorted by time
            in ascending order.

        Returns
        -------
        pd.Series
            Cumulative return series starting at 1.0, indexed the same as
            *df*.
        """
        close = df["close"].values.astype(float)
        cumulative_returns = close / close[0]
        return pd.Series(cumulative_returns, index=df.index, name="buy_and_hold_equity")
