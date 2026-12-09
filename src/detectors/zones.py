"""
FVG (Fair Value Gap) and Order Block detection for the LIT trading strategy.

Implements ICT-style FVG and LIT-specific Order Block detection with
inside-bar filtering, ATR-based sizing, liquidity sweeps, and lifecycle tracking.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute Average True Range over *period* bars."""
    high = df["high"]
    low = df["low"]
    prev_close = df["close"].shift(1)

    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    return tr.rolling(window=period, min_periods=1).mean()


def _is_inside_bar(df: pd.DataFrame, idx: int) -> bool:
    """Return True when the bar at *idx* is completely inside the previous bar."""
    if idx <= 0:
        return False
    return (
        df["high"].iat[idx] <= df["high"].iat[idx - 1]
        and df["low"].iat[idx] >= df["low"].iat[idx - 1]
    )


def _non_inside_bar_indices(df: pd.DataFrame) -> List[int]:
    """Return positional indices of all bars that are NOT inside bars."""
    return [i for i in range(len(df)) if not _is_inside_bar(df, i)]


# ---------------------------------------------------------------------------
# FairValueGap
# ---------------------------------------------------------------------------

@dataclass
class FairValueGap:
    """Represents a single Fair Value Gap."""

    gap_type: str                       # 'bullish' or 'bearish'
    top: float                          # upper boundary of the gap
    bottom: float                       # lower boundary of the gap
    midpoint: float                     # CE – consequent encroachment (50%)
    created_at: int                     # positional index in the DataFrame
    created_timestamp: pd.Timestamp     # timestamp of candle2 (the gap candle)
    filled: bool = False                # has price fully filled the gap?
    filled_at: Optional[int] = None     # positional index where gap was filled
    candle1_idx: int = 0                # positional index of candle 1
    candle3_idx: int = 0                # positional index of candle 3
    confirmed_at: int = 0                # bar index where FVG is actually knowable


# ---------------------------------------------------------------------------
# FVGDetector
# ---------------------------------------------------------------------------

class FVGDetector:
    """Detect and manage Fair Value Gaps."""

    @staticmethod
    def detect_fvgs(
        df: pd.DataFrame,
        min_gap_atr_mult: float = 0.25,
    ) -> List[FairValueGap]:
        """Scan *df* for FVGs, skipping inside bars.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame with columns: timestamp, open, high, low, close, volume.
        min_gap_atr_mult : float
            Minimum gap size expressed as a multiple of ATR(14).

        Returns
        -------
        list[FairValueGap]
        """
        atr = _atr(df, period=14)
        valid = _non_inside_bar_indices(df)
        fvgs: List[FairValueGap] = []

        for k in range(len(valid) - 2):
            i1 = valid[k]
            i2 = valid[k + 1]
            i3 = valid[k + 2]

            c1_high = df["high"].iat[i1]
            c1_low = df["low"].iat[i1]
            c3_high = df["high"].iat[i3]
            c3_low = df["low"].iat[i3]

            # Use ATR at candle-2 position for the size filter
            atr_val = atr.iat[i2]
            min_gap = atr_val * min_gap_atr_mult

            # Bullish FVG: gap between candle-1 high and candle-3 low
            if c3_low > c1_high:
                gap_size = c3_low - c1_high
                if gap_size >= min_gap:
                    top = c3_low
                    bottom = c1_high
                    midpoint = (top + bottom) / 2.0
                    fvgs.append(
                        FairValueGap(
                            gap_type="bullish",
                            top=top,
                            bottom=bottom,
                            midpoint=midpoint,
                            created_at=i2,
                            created_timestamp=df["timestamp"].iat[i2],
                            candle1_idx=i1,
                            candle3_idx=i3,
                            confirmed_at=i3 + 1,
                        )
                    )

            # Bearish FVG: gap between candle-1 low and candle-3 high
            elif c3_high < c1_low:
                gap_size = c1_low - c3_high
                if gap_size >= min_gap:
                    top = c1_low
                    bottom = c3_high
                    midpoint = (top + bottom) / 2.0
                    fvgs.append(
                        FairValueGap(
                            gap_type="bearish",
                            top=top,
                            bottom=bottom,
                            midpoint=midpoint,
                            created_at=i2,
                            created_timestamp=df["timestamp"].iat[i2],
                            candle1_idx=i1,
                            candle3_idx=i3,
                            confirmed_at=i3 + 1,
                        )
                    )

        return fvgs

    @staticmethod
    def update_fvg_status(
        fvgs: List[FairValueGap],
        df: pd.DataFrame,
        current_idx: int,
    ) -> None:
        """Update the filled status of each FVG up to *current_idx*.

        A bullish FVG is filled when price trades down through the entire gap
        (low <= bottom).  A bearish FVG is filled when price trades up through
        the entire gap (high >= top).

        Parameters
        ----------
        fvgs : list[FairValueGap]
            FVGs to check.
        df : pd.DataFrame
            Full OHLCV DataFrame.
        current_idx : int
            Positional index up to which we evaluate fills.
        """
        for fvg in fvgs:
            if fvg.filled:
                continue

            # Only look at bars *after* the gap was created
            start = fvg.candle3_idx + 1
            end = min(current_idx + 1, len(df))

            if start >= end:
                continue

            for j in range(start, end):
                if fvg.gap_type == "bullish":
                    # Price must trade through the entire gap downward
                    if df["low"].iat[j] <= fvg.bottom:
                        fvg.filled = True
                        fvg.filled_at = j
                        break
                else:  # bearish
                    # Price must trade through the entire gap upward
                    if df["high"].iat[j] >= fvg.top:
                        fvg.filled = True
                        fvg.filled_at = j
                        break


# ---------------------------------------------------------------------------
# OrderBlock
# ---------------------------------------------------------------------------

@dataclass
class OrderBlock:
    """Represents a single Order Block."""

    ob_type: str                        # 'bullish' or 'bearish'
    top: float                          # high of the OB candle
    bottom: float                       # low of the OB candle
    created_at: int                     # positional index of the OB candle
    created_timestamp: pd.Timestamp
    mitigated: bool = False             # has price returned to this zone?
    mitigated_at: Optional[int] = None
    took_liquidity: bool = False        # did the OB candle sweep previous liq?
    has_fvg_after: bool = False         # is there at least one FVG from the displacement?
    in_discount_zone: bool = False      # bullish OB sitting in discount
    in_premium_zone: bool = False       # bearish OB sitting in premium
    confirmed_at: int = 0                # bar index where OB is actually knowable


# ---------------------------------------------------------------------------
# OrderBlockDetector
# ---------------------------------------------------------------------------

class OrderBlockDetector:
    """Detect and manage LIT-specific Order Blocks."""

    @staticmethod
    def detect_order_blocks(
        df: pd.DataFrame,
        fvgs: List[FairValueGap],
        displacement_atr_mult: float = 2.0,
    ) -> List[OrderBlock]:
        """Scan *df* for Order Blocks that satisfy LIT rules.

        LIT requirements
        ----------------
        1. The OB candle must NOT be an inside bar.
        2. A *displacement* candle must follow (body > displacement_atr_mult * ATR).
        3. The OB candle must *take liquidity* from the candle before it:
           - Bullish OB: last bearish candle before an up-displacement whose LOW
             is below the previous candle's low.
           - Bearish OB: last bullish candle before a down-displacement whose HIGH
             is above the previous candle's high.
        4. At least one FVG must exist in the displacement zone after the OB.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame.
        fvgs : list[FairValueGap]
            Previously detected FVGs.
        displacement_atr_mult : float
            ATR multiplier that qualifies a candle as a *displacement* move.

        Returns
        -------
        list[OrderBlock]
        """
        atr = _atr(df, period=14)
        n = len(df)
        obs: List[OrderBlock] = []

        # Pre-build a set of created_at indices from the FVG list for fast lookup.
        # An FVG "after" the OB means the FVG's candle1 >= OB index.
        # We store (candle1_idx, candle3_idx) pairs for range checks.
        fvg_ranges = [(f.candle1_idx, f.candle3_idx) for f in fvgs]

        for i in range(2, n):
            # --- displacement candle at index i ---
            body = abs(df["close"].iat[i] - df["open"].iat[i])
            atr_val = atr.iat[i]
            if body < displacement_atr_mult * atr_val:
                continue

            is_up_displacement = df["close"].iat[i] > df["open"].iat[i]
            is_down_displacement = df["close"].iat[i] < df["open"].iat[i]

            if not (is_up_displacement or is_down_displacement):
                continue

            # Walk backwards from the candle just before the displacement to
            # find the OB candidate.
            ob_idx: Optional[int] = None

            for j in range(i - 1, 0, -1):
                # Skip inside bars – they cannot be OBs
                if _is_inside_bar(df, j):
                    continue

                c_open = df["open"].iat[j]
                c_close = df["close"].iat[j]
                is_bearish_candle = c_close < c_open
                is_bullish_candle = c_close > c_open

                if is_up_displacement and is_bearish_candle:
                    # Bullish OB candidate: its low must sweep below prev candle's low
                    if j >= 1 and df["low"].iat[j] < df["low"].iat[j - 1]:
                        ob_idx = j
                    break
                elif is_down_displacement and is_bullish_candle:
                    # Bearish OB candidate: its high must sweep above prev candle's high
                    if j >= 1 and df["high"].iat[j] > df["high"].iat[j - 1]:
                        ob_idx = j
                    break
                else:
                    # The first non-inside bar doesn't match the required polarity;
                    # stop looking.
                    break

            if ob_idx is None:
                continue

            # --- Check for at least one FVG after the OB (from the displacement) ---
            has_fvg = any(
                c1 >= ob_idx and c3 <= i + 3  # allow small lookahead for 3-candle FVG
                for c1, c3 in fvg_ranges
            )
            if not has_fvg:
                continue

            # --- Determine OB type and liquidity sweep ---
            if is_up_displacement:
                ob_type = "bullish"
                took_liq = df["low"].iat[ob_idx] < df["low"].iat[ob_idx - 1]
            else:
                ob_type = "bearish"
                took_liq = df["high"].iat[ob_idx] > df["high"].iat[ob_idx - 1]

            # Premium / discount classification
            in_discount = False
            in_premium = False
            pd_result = OrderBlockDetector.is_in_premium_discount(df, ob_idx, lookback=100)
            if ob_type == "bullish":
                in_discount = pd_result == "discount"
            else:
                in_premium = pd_result == "premium"

            ob = OrderBlock(
                ob_type=ob_type,
                top=df["high"].iat[ob_idx],
                bottom=df["low"].iat[ob_idx],
                created_at=ob_idx,
                created_timestamp=df["timestamp"].iat[ob_idx],
                took_liquidity=took_liq,
                has_fvg_after=has_fvg,
                in_discount_zone=in_discount,
                in_premium_zone=in_premium,
                confirmed_at=i + 1,  # displacement bar i must close first
            )
            obs.append(ob)

        # Deduplicate: keep only one OB per candle index (first found)
        seen: set = set()
        unique_obs: List[OrderBlock] = []
        for ob in obs:
            if ob.created_at not in seen:
                seen.add(ob.created_at)
                unique_obs.append(ob)

        return unique_obs

    @staticmethod
    def is_in_premium_discount(
        df: pd.DataFrame,
        ob_idx: int,
        lookback: int = 100,
    ) -> str:
        """Determine whether a price level sits in premium or discount.

        Uses the highest high and lowest low over the *lookback* bars ending at
        (and including) *ob_idx* to establish the range.  The 50% equilibrium
        splits premium (above) from discount (below).

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame.
        ob_idx : int
            Positional index of the Order Block candle.
        lookback : int
            Number of bars to look back for the range.

        Returns
        -------
        str
            ``'premium'``, ``'discount'``, or ``'equilibrium'``.
        """
        start = max(0, ob_idx - lookback + 1)
        end = ob_idx + 1

        range_high = df["high"].iloc[start:end].max()
        range_low = df["low"].iloc[start:end].min()

        if range_high == range_low:
            return "equilibrium"

        equilibrium = (range_high + range_low) / 2.0
        ob_mid = (df["high"].iat[ob_idx] + df["low"].iat[ob_idx]) / 2.0

        if ob_mid > equilibrium:
            return "premium"
        elif ob_mid < equilibrium:
            return "discount"
        return "equilibrium"

    @staticmethod
    def update_ob_mitigation(
        obs: List[OrderBlock],
        df: pd.DataFrame,
        current_idx: int,
    ) -> None:
        """Check whether price has returned to each OB zone (mitigation).

        A bullish OB is mitigated when price trades down into the zone
        (low <= top of OB).  A bearish OB is mitigated when price trades up
        into the zone (high >= bottom of OB).

        Parameters
        ----------
        obs : list[OrderBlock]
            Order Blocks to evaluate.
        df : pd.DataFrame
            Full OHLCV DataFrame.
        current_idx : int
            Positional index up to which we evaluate.
        """
        for ob in obs:
            if ob.mitigated:
                continue

            start = ob.created_at + 1
            end = min(current_idx + 1, len(df))

            if start >= end:
                continue

            for j in range(start, end):
                if ob.ob_type == "bullish":
                    if df["low"].iat[j] <= ob.top:
                        ob.mitigated = True
                        ob.mitigated_at = j
                        break
                else:  # bearish
                    if df["high"].iat[j] >= ob.bottom:
                        ob.mitigated = True
                        ob.mitigated_at = j
                        break
