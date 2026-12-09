"""
Structural primitive detectors for the LIT (Liquidity Inducement Theorem)
backtesting system.

Provides swing point detection and equal-level (liquidity pool) identification
using only numpy and pandas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Dict

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class EqualLevel:
    """A cluster of swing points that share approximately the same price."""

    price: float
    timestamps: List[pd.Timestamp]
    count: int
    level_type: str  # 'equal_highs' or 'equal_lows'

    def __repr__(self) -> str:
        return (
            f"EqualLevel(type={self.level_type}, price={self.price:.5f}, "
            f"count={self.count}, timestamps={self.timestamps})"
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute Average True Range over *period* bars.

    Parameters
    ----------
    df : pd.DataFrame
        OHLCV DataFrame with columns ``high``, ``low``, ``close``.
    period : int, optional
        Look-back window for the ATR, by default 14.

    Returns
    -------
    pd.Series
        ATR values aligned to the input index.
    """
    high = df["high"].values
    low = df["low"].values
    close = df["close"].values

    prev_close = np.roll(close, 1)
    prev_close[0] = close[0]

    tr = np.maximum(
        high - low,
        np.maximum(
            np.abs(high - prev_close),
            np.abs(low - prev_close),
        ),
    )

    atr = pd.Series(tr, index=df.index).rolling(window=period, min_periods=1).mean()
    return atr


def _is_inside_bar(high: np.ndarray, low: np.ndarray, idx: int) -> bool:
    """Return True when bar at *idx* is an inside bar (contained within bar idx-1)."""
    if idx <= 0:
        return False
    return high[idx] <= high[idx - 1] and low[idx] >= low[idx - 1]


# ---------------------------------------------------------------------------
# SwingDetector
# ---------------------------------------------------------------------------

class SwingDetector:
    """Detect swing highs and swing lows in OHLCV data.

    A **swing high** at index *i* is defined as a bar whose ``high`` is
    strictly greater than the ``high`` of the *lookback* bars on **both**
    sides of *i*.

    A **swing low** at index *i* is defined as a bar whose ``low`` is
    strictly less than the ``low`` of the *lookback* bars on **both** sides
    of *i*.

    Inside bars (bar whose high and low are fully contained within the
    previous bar's range) are skipped and never considered swing points.

    The 3-Candle Formation (3CF) variant is simply ``lookback=1``.
    """

    # Default sensitivity grid used by ``test_sensitivity``.
    DEFAULT_LOOKBACKS: List[int] = [3, 5, 10, 20]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def detect_swings(
        df: pd.DataFrame,
        lookback: int = 5,
    ) -> pd.DataFrame:
        """Detect swing highs and swing lows.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV data with at least ``timestamp``, ``high``, and ``low``
            columns.  The DataFrame is expected to be sorted by time in
            ascending order.
        lookback : int, optional
            Number of confirming bars required on **each** side of the
            candidate swing bar, by default 5.  Use ``lookback=1`` for
            the 3-Candle Formation variant.

        Returns
        -------
        pd.DataFrame
            Columns: ``timestamp``, ``price``, ``swing_type``
            (``'high'`` | ``'low'``), ``strength`` (number of confirming
            bars on the weaker side).
        """
        if lookback < 1:
            raise ValueError("lookback must be >= 1")

        df = df.reset_index(drop=True)
        highs: np.ndarray = df["high"].values.astype(float)
        lows: np.ndarray = df["low"].values.astype(float)
        n = len(df)

        # Pre-compute inside-bar mask so we can skip them.
        inside_mask = np.zeros(n, dtype=bool)
        for i in range(1, n):
            inside_mask[i] = _is_inside_bar(highs, lows, i)

        records: List[Dict] = []

        for i in range(lookback, n - lookback):
            # Skip inside bars.
            if inside_mask[i]:
                continue

            # ----- Swing High check -----
            is_swing_high = True
            strength_high = 0
            for offset in range(1, lookback + 1):
                left = i - offset
                right = i + offset

                # Walk past inside bars on the left.
                while left >= 0 and inside_mask[left]:
                    left -= 1
                # Walk past inside bars on the right.
                while right < n and inside_mask[right]:
                    right += 1

                if left < 0 or right >= n:
                    is_swing_high = False
                    break

                if highs[i] <= highs[left] or highs[i] <= highs[right]:
                    is_swing_high = False
                    break

                strength_high += 1

            if is_swing_high:
                records.append(
                    {
                        "timestamp": df.at[i, "timestamp"],
                        "price": float(highs[i]),
                        "swing_type": "high",
                        "strength": strength_high,
                        "confirmed_at": i + lookback,
                    }
                )

            # ----- Swing Low check -----
            is_swing_low = True
            strength_low = 0
            for offset in range(1, lookback + 1):
                left = i - offset
                right = i + offset

                while left >= 0 and inside_mask[left]:
                    left -= 1
                while right < n and inside_mask[right]:
                    right += 1

                if left < 0 or right >= n:
                    is_swing_low = False
                    break

                if lows[i] >= lows[left] or lows[i] >= lows[right]:
                    is_swing_low = False
                    break

                strength_low += 1

            if is_swing_low:
                records.append(
                    {
                        "timestamp": df.at[i, "timestamp"],
                        "price": float(lows[i]),
                        "swing_type": "low",
                        "strength": strength_low,
                        "confirmed_at": i + lookback,
                    }
                )

        result = pd.DataFrame(records, columns=["timestamp", "price", "swing_type", "strength", "confirmed_at"])
        return result

    @classmethod
    def detect_swings_3cf(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Convenience wrapper for the 3-Candle Formation variant (lookback=1).

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame.

        Returns
        -------
        pd.DataFrame
            Same schema as :meth:`detect_swings`.
        """
        return cls.detect_swings(df, lookback=1)

    @classmethod
    def test_sensitivity(
        cls,
        df: pd.DataFrame,
        lookbacks: Optional[List[int]] = None,
    ) -> Dict[int, pd.DataFrame]:
        """Run swing detection across multiple lookback values.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame.
        lookbacks : list of int, optional
            Lookback values to evaluate.  Defaults to ``[3, 5, 10, 20]``.

        Returns
        -------
        dict[int, pd.DataFrame]
            Mapping from lookback value to the resulting swings DataFrame.
        """
        if lookbacks is None:
            lookbacks = cls.DEFAULT_LOOKBACKS

        results: Dict[int, pd.DataFrame] = {}
        for lb in lookbacks:
            results[lb] = cls.detect_swings(df, lookback=lb)
        return results


# ---------------------------------------------------------------------------
# EqualLevelDetector
# ---------------------------------------------------------------------------

class EqualLevelDetector:
    """Detect clusters of swing points at approximately the same price.

    Two swing highs (or lows) are considered *equal* when the absolute
    difference in price is within ``ATR(14) * tolerance_atr_mult``.
    """

    DEFAULT_TOLERANCE_MULTS: List[float] = [0.05, 0.1, 0.15, 0.2]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def detect_equal_highs(
        df: pd.DataFrame,
        swings: pd.DataFrame,
        tolerance_atr_mult: float = 0.1,
    ) -> List[EqualLevel]:
        """Find clusters of 2+ swing highs within ATR-based tolerance.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame (used for ATR calculation).
        swings : pd.DataFrame
            Output of :meth:`SwingDetector.detect_swings`.
        tolerance_atr_mult : float, optional
            Fraction of ATR(14) used as the clustering tolerance, by
            default 0.1.

        Returns
        -------
        list of EqualLevel
        """
        return EqualLevelDetector._detect_equal_levels(
            df, swings, tolerance_atr_mult, level_type="equal_highs", swing_filter="high"
        )

    @staticmethod
    def detect_equal_lows(
        df: pd.DataFrame,
        swings: pd.DataFrame,
        tolerance_atr_mult: float = 0.1,
    ) -> List[EqualLevel]:
        """Find clusters of 2+ swing lows within ATR-based tolerance.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame (used for ATR calculation).
        swings : pd.DataFrame
            Output of :meth:`SwingDetector.detect_swings`.
        tolerance_atr_mult : float, optional
            Fraction of ATR(14) used as the clustering tolerance, by
            default 0.1.

        Returns
        -------
        list of EqualLevel
        """
        return EqualLevelDetector._detect_equal_levels(
            df, swings, tolerance_atr_mult, level_type="equal_lows", swing_filter="low"
        )

    @classmethod
    def test_tolerance_sensitivity(
        cls,
        df: pd.DataFrame,
        swings: pd.DataFrame,
        tolerances: Optional[List[float]] = None,
    ) -> Dict[float, Dict[str, List[EqualLevel]]]:
        """Run equal-level detection across multiple tolerance multipliers.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame.
        swings : pd.DataFrame
            Swings DataFrame.
        tolerances : list of float, optional
            Tolerance multipliers to test.  Defaults to
            ``[0.05, 0.1, 0.15, 0.2]``.

        Returns
        -------
        dict[float, dict[str, list[EqualLevel]]]
            Mapping from tolerance multiplier to a dict with keys
            ``'equal_highs'`` and ``'equal_lows'``.
        """
        if tolerances is None:
            tolerances = cls.DEFAULT_TOLERANCE_MULTS

        results: Dict[float, Dict[str, List[EqualLevel]]] = {}
        for tol in tolerances:
            results[tol] = {
                "equal_highs": cls.detect_equal_highs(df, swings, tolerance_atr_mult=tol),
                "equal_lows": cls.detect_equal_lows(df, swings, tolerance_atr_mult=tol),
            }
        return results

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    @staticmethod
    def _detect_equal_levels(
        df: pd.DataFrame,
        swings: pd.DataFrame,
        tolerance_atr_mult: float,
        level_type: str,
        swing_filter: str,
    ) -> List[EqualLevel]:
        """Core clustering logic shared by equal-high and equal-low detection.

        Uses a greedy single-pass clustering approach: swing points are
        sorted by price, and consecutive points within the tolerance
        band are grouped together.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame.
        swings : pd.DataFrame
            Swings DataFrame.
        tolerance_atr_mult : float
            ATR multiplier for tolerance.
        level_type : str
            ``'equal_highs'`` or ``'equal_lows'``.
        swing_filter : str
            ``'high'`` or ``'low'`` -- selects which swing_type rows to use.

        Returns
        -------
        list of EqualLevel
        """
        # Compute ATR and derive a single representative tolerance.
        atr = _compute_atr(df, period=14)
        # Use the median ATR across the full dataset as a stable tolerance
        # reference.  This avoids issues when the ATR varies significantly
        # over time.
        median_atr = float(atr.median())
        if np.isnan(median_atr) or median_atr <= 0:
            return []

        tolerance = median_atr * tolerance_atr_mult

        # Filter to the relevant swing type.
        filtered = swings[swings["swing_type"] == swing_filter].copy()
        if filtered.empty or len(filtered) < 2:
            return []

        # Sort by price for greedy clustering.
        filtered = filtered.sort_values("price").reset_index(drop=True)
        prices = filtered["price"].values.astype(float)
        timestamps = filtered["timestamp"].values

        clusters: List[EqualLevel] = []
        cluster_start = 0

        for i in range(1, len(prices)):
            # Check whether this point still belongs to the current cluster
            # by comparing with the first element in the cluster (anchor).
            if prices[i] - prices[cluster_start] > tolerance:
                # Flush the previous cluster if it has 2+ members.
                if i - cluster_start >= 2:
                    cluster_prices = prices[cluster_start:i]
                    cluster_ts = [pd.Timestamp(t) for t in timestamps[cluster_start:i]]
                    clusters.append(
                        EqualLevel(
                            price=float(np.mean(cluster_prices)),
                            timestamps=cluster_ts,
                            count=len(cluster_ts),
                            level_type=level_type,
                        )
                    )
                cluster_start = i

        # Don't forget the last cluster.
        if len(prices) - cluster_start >= 2:
            cluster_prices = prices[cluster_start:]
            cluster_ts = [pd.Timestamp(t) for t in timestamps[cluster_start:]]
            clusters.append(
                EqualLevel(
                    price=float(np.mean(cluster_prices)),
                    timestamps=cluster_ts,
                    count=len(cluster_ts),
                    level_type=level_type,
                )
            )

        return clusters
