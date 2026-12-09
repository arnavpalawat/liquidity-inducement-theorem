"""
Market structure detection modules for Liquidity Inducement Theorem (LIT) strategy.

Detects Break of Structure (BOS), Change of Character (CHoCH), displacement
candles, and inducement levels from OHLCV price data and swing points.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class MarketStructure(Enum):
    """Overall market structure bias."""
    BULLISH = "bullish"
    BEARISH = "bearish"
    UNDEFINED = "undefined"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class StructureBreak:
    """A single break-of-structure or change-of-character event."""
    break_type: str              # 'bos' or 'choch'
    direction: str               # 'bullish' or 'bearish'
    break_price: float           # close price of the candle that broke structure
    break_bar_idx: int           # integer index of the breaking bar in the df
    break_timestamp: pd.Timestamp
    swing_broken_price: float    # price of the swing high/low that was broken
    swing_broken_idx: int        # integer index of the broken swing
    confirmed: bool              # True when candle body closed beyond level
    confirmed_at: int = 0        # bar index where the break is actually knowable


@dataclass
class Displacement:
    """A large-bodied impulsive move that leaves an FVG."""
    direction: str               # 'bullish' or 'bearish'
    strength: str                # 'weak', 'moderate', 'strong'
    start_idx: int               # first bar of the displacement move
    end_idx: int                 # last bar of the displacement move
    atr_multiple: float          # body size / ATR
    left_fvg: bool               # True if the move left a fair-value gap
    confirmed_at: int = 0        # bar index where displacement is knowable


@dataclass
class Inducement:
    """An inducement level -- liquidity that the market is likely to sweep."""
    price: float
    bar_idx: int
    inducement_type: str         # 'first_pullback', 'equal_level', 'trendline'
    associated_bos: StructureBreak
    swept: bool = False
    swept_at: Optional[int] = None   # bar index where the sweep occurred
    confirmed_at: int = 0            # bar index where the inducement is knowable


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute Average True Range over *period* bars."""
    high = df["high"]
    low = df["low"]
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.rolling(window=period, min_periods=1).mean()


def _body_size(row: pd.Series) -> float:
    return abs(row["close"] - row["open"])


def _upper_wick(row: pd.Series) -> float:
    return row["high"] - max(row["open"], row["close"])


def _lower_wick(row: pd.Series) -> float:
    return min(row["open"], row["close"]) - row["low"]


# ---------------------------------------------------------------------------
# StructureDetector
# ---------------------------------------------------------------------------

class StructureDetector:
    """Detect BOS and CHoCH from swing points and OHLCV data.

    Parameters
    ----------
    body_confirm : bool
        When True (default) a break is only *confirmed* if the candle **body**
        closes beyond the swing level.  Wicks piercing the level are ignored.
    """

    def __init__(self, body_confirm: bool = True) -> None:
        self.body_confirm = body_confirm

    # --------------------------------------------------------------------- #
    # Public API
    # --------------------------------------------------------------------- #

    def detect_structure(
        self,
        df: pd.DataFrame,
        swings: List[dict],
    ) -> Tuple[List[StructureBreak], MarketStructure]:
        """Detect all BOS and CHoCH events in *df* given confirmed *swings*.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV data with columns: timestamp, open, high, low, close, volume.
        swings : list[dict]
            Each dict must contain at minimum:
                - ``type``: ``'high'`` or ``'low'``
                - ``price``: the swing price (high value or low value)
                - ``bar_idx``: integer positional index into *df*

        Returns
        -------
        breaks : list[StructureBreak]
        structure : MarketStructure
        """
        breaks: List[StructureBreak] = []
        if not swings or df.empty:
            return breaks, MarketStructure.UNDEFINED

        # Sort swings by bar index to process chronologically.
        swings_sorted = sorted(swings, key=lambda s: s["bar_idx"])

        # Build separate lists of swing highs / lows encountered so far.
        swing_highs: List[dict] = []
        swing_lows: List[dict] = []

        # Current prevailing trend (inferred from breaks so far).
        prevailing: MarketStructure = MarketStructure.UNDEFINED

        # Pointer: for each swing, we scan candles *after* the swing to find
        # the first body close beyond it.  But we must not double-count a
        # swing that has already been broken.
        broken_swing_idxs: set = set()

        # Pre-extract numpy arrays to avoid per-row iloc overhead.
        closes = df["close"].values
        opens = df["open"].values
        timestamps = df["timestamp"].values if "timestamp" in df.columns else np.arange(len(df))

        # Track the most recent unbroken swing high/low for O(1) lookup.
        # We only need the most recent unbroken one (the reversed-scan
        # always breaks on the first unbroken match).
        latest_unbroken_high: Optional[dict] = None
        latest_unbroken_low: Optional[dict] = None

        swing_ptr = 0  # next swing to register

        for bar_i in range(len(df)):
            # Register any swings whose bar_idx <= bar_i.
            while swing_ptr < len(swings_sorted) and swings_sorted[swing_ptr]["bar_idx"] <= bar_i:
                sw = swings_sorted[swing_ptr]
                if sw["type"] == "high":
                    swing_highs.append(sw)
                    latest_unbroken_high = sw
                else:
                    swing_lows.append(sw)
                    latest_unbroken_low = sw
                swing_ptr += 1

            close = closes[bar_i]

            # --- Check for bullish break (close above a swing high) ---
            if latest_unbroken_high is not None:
                sh = latest_unbroken_high
                sh_idx = sh["bar_idx"]
                if sh_idx not in broken_swing_idxs and sh_idx < bar_i and close > sh["price"]:
                    btype = "choch" if prevailing == MarketStructure.BEARISH else "bos"
                    brk = StructureBreak(
                        break_type=btype,
                        direction="bullish",
                        break_price=close,
                        break_bar_idx=bar_i,
                        break_timestamp=timestamps[bar_i],
                        swing_broken_price=sh["price"],
                        swing_broken_idx=sh_idx,
                        confirmed=True,
                        confirmed_at=bar_i + 1,
                    )
                    breaks.append(brk)
                    broken_swing_idxs.add(sh_idx)
                    prevailing = MarketStructure.BULLISH
                    # Recompute latest unbroken high.
                    latest_unbroken_high = None
                    for k in range(len(swing_highs) - 1, -1, -1):
                        if swing_highs[k]["bar_idx"] not in broken_swing_idxs:
                            latest_unbroken_high = swing_highs[k]
                            break

            # --- Check for bearish break (close below a swing low) ---
            if latest_unbroken_low is not None:
                sl = latest_unbroken_low
                sl_idx = sl["bar_idx"]
                if sl_idx not in broken_swing_idxs and sl_idx < bar_i and close < sl["price"]:
                    btype = "choch" if prevailing == MarketStructure.BULLISH else "bos"
                    brk = StructureBreak(
                        break_type=btype,
                        direction="bearish",
                        break_price=close,
                        break_bar_idx=bar_i,
                        break_timestamp=timestamps[bar_i],
                        swing_broken_price=sl["price"],
                        swing_broken_idx=sl_idx,
                        confirmed=True,
                        confirmed_at=bar_i + 1,
                    )
                    breaks.append(brk)
                    broken_swing_idxs.add(sl_idx)
                    prevailing = MarketStructure.BEARISH
                    # Recompute latest unbroken low.
                    latest_unbroken_low = None
                    for k in range(len(swing_lows) - 1, -1, -1):
                        if swing_lows[k]["bar_idx"] not in broken_swing_idxs:
                            latest_unbroken_low = swing_lows[k]
                            break

        structure = self.get_current_structure(breaks)
        return breaks, structure

    # --------------------------------------------------------------------- #

    @staticmethod
    def get_current_structure(breaks: List[StructureBreak]) -> MarketStructure:
        """Return the current market structure based on the most recent breaks.

        Looks at the last confirmed break.  If the last break is a CHoCH the
        structure has just changed; return the new direction.  Otherwise return
        the prevailing BOS direction.
        """
        if not breaks:
            return MarketStructure.UNDEFINED

        last = breaks[-1]
        if last.direction == "bullish":
            return MarketStructure.BULLISH
        elif last.direction == "bearish":
            return MarketStructure.BEARISH
        return MarketStructure.UNDEFINED

    # --------------------------------------------------------------------- #

    def detect_ltf_choch_after_sweep(
        self,
        df: pd.DataFrame,
        swings: List[dict],
        sweep_bar_idx: int,
        lookback_bars: int = 20,
    ) -> Optional[StructureBreak]:
        """Find the first CHoCH on a lower-timeframe within *lookback_bars*
        after a liquidity sweep event.

        Parameters
        ----------
        df : pd.DataFrame
            LTF OHLCV data.
        swings : list[dict]
            LTF swing points.
        sweep_bar_idx : int
            The bar index where the sweep event occurred.
        lookback_bars : int
            How many bars after the sweep to search.

        Returns
        -------
        StructureBreak or None
        """
        end_idx = min(sweep_bar_idx + lookback_bars, len(df) - 1)
        if sweep_bar_idx >= len(df):
            return None

        # Slice the dataframe and swings to the relevant window.
        window_df = df.iloc[sweep_bar_idx: end_idx + 1].copy()
        window_df = window_df.reset_index(drop=True)

        # Re-map swing indices into the window frame.
        window_swings: List[dict] = []
        for sw in swings:
            orig_idx = sw["bar_idx"]
            if sweep_bar_idx <= orig_idx <= end_idx:
                mapped = dict(sw)
                mapped["bar_idx"] = orig_idx - sweep_bar_idx
                window_swings.append(mapped)

        breaks, _ = self.detect_structure(window_df, window_swings)

        for brk in breaks:
            if brk.break_type == "choch":
                # Re-map indices back to original df coordinates.
                brk.break_bar_idx += sweep_bar_idx
                brk.swing_broken_idx += sweep_bar_idx
                return brk

        return None


# ---------------------------------------------------------------------------
# DisplacementDetector
# ---------------------------------------------------------------------------

class DisplacementDetector:
    """Detect displacement candles -- impulsive, large-body moves that leave
    fair-value gaps (FVGs).

    Parameters
    ----------
    atr_period : int
        ATR look-back for sizing the body threshold (default 14).
    body_atr_min : float
        Minimum body / ATR ratio to qualify as displacement (default 1.5).
    max_wick_ratio : float
        Maximum wick-to-body ratio.  Keeps wicks "minimal" (default 0.5).
    """

    def __init__(
        self,
        atr_period: int = 14,
        body_atr_min: float = 1.5,
        max_wick_ratio: float = 0.5,
    ) -> None:
        self.atr_period = atr_period
        self.body_atr_min = body_atr_min
        self.max_wick_ratio = max_wick_ratio

    def detect_displacements(
        self,
        df: pd.DataFrame,
        atr_period: Optional[int] = None,
    ) -> List[Displacement]:
        """Return all displacement events in *df*.

        A displacement is one or more consecutive large-bodied candles
        (body > body_atr_min * ATR) in the same direction with minimal wicks
        that leave a Fair Value Gap (FVG) in their wake.
        """
        period = atr_period if atr_period is not None else self.atr_period
        displacements: List[Displacement] = []

        if len(df) < 3:
            return displacements

        atr_series = _atr(df, period)

        # Pre-compute per-bar metrics.
        closes = df["close"].values
        opens = df["open"].values
        highs = df["high"].values
        lows = df["low"].values
        bodies = np.abs(closes - opens)

        n = len(df)

        i = 0
        while i < n:
            atr_val = atr_series.iloc[i]
            if atr_val == 0 or np.isnan(atr_val):
                i += 1
                continue

            body = bodies[i]
            ratio = body / atr_val

            if ratio < self.body_atr_min:
                i += 1
                continue

            # Determine direction of this candle.
            if closes[i] > opens[i]:
                direction = "bullish"
            elif closes[i] < opens[i]:
                direction = "bearish"
            else:
                i += 1
                continue

            # Check wick ratio.
            body_val = body if body > 0 else 1e-10
            if direction == "bullish":
                uw = highs[i] - closes[i]
                lw = opens[i] - lows[i]
            else:
                uw = highs[i] - opens[i]
                lw = closes[i] - lows[i]

            if max(uw, lw) / body_val > self.max_wick_ratio:
                i += 1
                continue

            # Extend the displacement: find consecutive same-direction large
            # candles.
            start_idx = i
            end_idx = i
            cumulative_atr = ratio

            j = i + 1
            while j < n:
                atr_j = atr_series.iloc[j]
                if atr_j == 0 or np.isnan(atr_j):
                    break
                body_j = bodies[j]
                ratio_j = body_j / atr_j
                if ratio_j < self.body_atr_min:
                    break
                # Same direction?
                if direction == "bullish" and closes[j] <= opens[j]:
                    break
                if direction == "bearish" and closes[j] >= opens[j]:
                    break
                # Wick check.
                bv = body_j if body_j > 0 else 1e-10
                if direction == "bullish":
                    uw_j = highs[j] - closes[j]
                    lw_j = opens[j] - lows[j]
                else:
                    uw_j = highs[j] - opens[j]
                    lw_j = closes[j] - lows[j]
                if max(uw_j, lw_j) / bv > self.max_wick_ratio:
                    break
                end_idx = j
                cumulative_atr = max(cumulative_atr, ratio_j)
                j += 1

            # Average ATR multiple over the displacement leg.
            avg_atr_mult = cumulative_atr

            # Check for FVG -- gap between candle before the displacement
            # (C1) and candle after (C3).
            has_fvg = False
            c1_idx = start_idx - 1
            c3_idx = end_idx + 1
            if c1_idx >= 0 and c3_idx < n:
                if direction == "bullish":
                    # FVG: low of C3 > high of C1
                    has_fvg = lows[c3_idx] > highs[c1_idx]
                else:
                    # FVG: high of C3 < low of C1
                    has_fvg = highs[c3_idx] < lows[c1_idx]

            # Classify strength.
            if avg_atr_mult >= 3.0:
                strength = "strong"
            elif avg_atr_mult >= 2.0:
                strength = "moderate"
            else:
                strength = "weak"

            displacements.append(
                Displacement(
                    direction=direction,
                    strength=strength,
                    start_idx=start_idx,
                    end_idx=end_idx,
                    atr_multiple=round(avg_atr_mult, 4),
                    left_fvg=has_fvg,
                    confirmed_at=end_idx + 1,
                )
            )

            i = end_idx + 1

        return displacements


# ---------------------------------------------------------------------------
# InducementDetector
# ---------------------------------------------------------------------------

class InducementDetector:
    """Detect inducement levels -- liquidity pools that the market is likely
    to sweep before continuing the trend.

    An *inducement* is defined as the **first pullback** swing formed after
    a BOS in the direction of the new trend.  Equal-level clusters and
    trendline touches are also flagged.
    """

    def __init__(self, equal_level_tolerance: float = 0.0005) -> None:
        """
        Parameters
        ----------
        equal_level_tolerance : float
            Relative tolerance for grouping swing levels as "equal" (e.g.
            0.05 % of price).
        """
        self.equal_level_tolerance = equal_level_tolerance

    # --------------------------------------------------------------------- #

    def detect_inducement(
        self,
        df: pd.DataFrame,
        swings: List[dict],
        structure_breaks: List[StructureBreak],
    ) -> List[Inducement]:
        """Return inducement levels derived from *structure_breaks* and
        subsequent swing formation.

        For each BOS:
            - Find the **first** pullback swing that forms AFTER the break bar
              in the counter-trend direction.
              * Bullish BOS  ->  first swing LOW  after the BOS bar = inducement
              * Bearish BOS  ->  first swing HIGH after the BOS bar = inducement
            - Also scan for *equal levels* among nearby inducements.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV data.
        swings : list[dict]
            Confirmed swings (from swing detector).
        structure_breaks : list[StructureBreak]
            Output of ``StructureDetector.detect_structure``.

        Returns
        -------
        list[Inducement]
        """
        inducements: List[Inducement] = []
        if not structure_breaks or not swings:
            return inducements

        swings_sorted = sorted(swings, key=lambda s: s["bar_idx"])
        # Pre-extract bar indices for binary search.
        swing_bar_idxs = [s["bar_idx"] for s in swings_sorted]

        # Pre-extract numpy arrays for vectorized sweep checks.
        lows = df["low"].values
        highs = df["high"].values
        n = len(df)

        for brk in structure_breaks:
            if brk.break_type != "bos":
                continue

            # Determine what kind of pullback swing we look for.
            if brk.direction == "bullish":
                target_type = "low"   # first pullback low
            else:
                target_type = "high"  # first pullback high

            # Binary search for the first swing after the break bar.
            start = bisect.bisect_right(swing_bar_idxs, brk.break_bar_idx)
            for k in range(start, len(swings_sorted)):
                sw = swings_sorted[k]
                if sw["type"] != target_type:
                    continue

                ind = Inducement(
                    price=sw["price"],
                    bar_idx=sw["bar_idx"],
                    inducement_type="first_pullback",
                    associated_bos=brk,
                    swept=False,
                    swept_at=None,
                    confirmed_at=sw.get("confirmed_at", sw["bar_idx"]),
                )

                # NOTE: swept status is NOT pre-computed to avoid lookahead bias.
                # The strategy checks swept status dynamically up to current_bar_idx.
                inducements.append(ind)
                break  # only the first pullback per BOS

        # --- Detect equal-level inducements ---
        self._detect_equal_levels(inducements)

        return inducements

    # --------------------------------------------------------------------- #

    @staticmethod
    def _check_swept_vec(
        lows: np.ndarray,
        highs: np.ndarray,
        n: int,
        ind: Inducement,
    ) -> None:
        """Mark *ind* as swept using vectorized numpy operations."""
        start = ind.bar_idx + 1
        if start >= n:
            return

        if ind.associated_bos.direction == "bullish":
            # Inducement is a swing low; swept when price goes below it.
            mask = lows[start:] < ind.price
        else:
            # Inducement is a swing high; swept when price goes above it.
            mask = highs[start:] > ind.price

        if mask.any():
            ind.swept = True
            ind.swept_at = int(start + np.argmax(mask))

    # --------------------------------------------------------------------- #

    def _check_swept(self, df: pd.DataFrame, ind: Inducement) -> None:
        """Mark *ind* as swept if subsequent price action traded through the
        inducement price. Kept for API compatibility."""
        self._check_swept_vec(
            df["low"].values, df["high"].values, len(df), ind
        )

    # --------------------------------------------------------------------- #

    def _detect_equal_levels(
        self,
        inducements: List[Inducement],
    ) -> None:
        """Append *equal_level* inducements when two or more nearby swing
        points cluster at the same price (within tolerance)."""
        orig_len = len(inducements)
        if orig_len < 2:
            return

        # Compare only original inducements (not newly appended ones).
        prices = np.array([ind.price for ind in inducements[:orig_len]])
        ref_prices = np.where(prices != 0, np.abs(prices), 1e-10)

        seen_pairs: set = set()

        for i in range(orig_len):
            # Vectorized relative distance from inducement i to all later ones.
            diffs = np.abs(prices[i + 1:] - prices[i]) / ref_prices[i]
            matches = np.where(diffs <= self.equal_level_tolerance)[0]
            for offset in matches:
                j = i + 1 + offset
                pair = (inducements[i].bar_idx, inducements[j].bar_idx)
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                mid_price = (prices[i] + prices[j]) / 2.0
                inducements.append(Inducement(
                    price=mid_price,
                    bar_idx=inducements[j].bar_idx,
                    inducement_type="equal_level",
                    associated_bos=inducements[j].associated_bos,
                    swept=inducements[j].swept,
                    swept_at=inducements[j].swept_at,
                ))

    # --------------------------------------------------------------------- #

    @staticmethod
    def apply_veto(
        entry_price: float,
        inducements: List[Inducement],
        tolerance: float = 0.001,
    ) -> bool:
        """Return ``True`` if *entry_price* sits at an inducement level,
        meaning the trade should be **vetoed** (too close to liquidity that
        is likely to be swept).

        Parameters
        ----------
        entry_price : float
            Proposed entry price.
        inducements : list[Inducement]
            Active inducement levels.
        tolerance : float
            Relative tolerance around the inducement price (default 0.1 %).

        Returns
        -------
        bool
            ``True``  -> VETO the trade (entry is at inducement).
            ``False`` -> entry is NOT at an inducement level; trade is OK.
        """
        for ind in inducements:
            if ind.swept:
                continue  # already swept; no longer dangerous
            ref = abs(ind.price) if ind.price != 0 else 1e-10
            if abs(entry_price - ind.price) / ref <= tolerance:
                return True
        return False
