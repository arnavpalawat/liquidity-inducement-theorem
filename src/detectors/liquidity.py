"""
Liquidity detection modules for the LIT (Liquidity Inducement Theorem)
trading strategy backtesting system.

Provides:
- LiquidityPool: dataclass representing a single liquidity level
- Sweep: dataclass representing a detected liquidity sweep event
- LiquidityMapper: identifies and ranks BSL/SSL pools from market structure
- SweepDetector: detects when price sweeps through liquidity levels
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Sequence, Tuple

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Type aliases
# ---------------------------------------------------------------------------
PoolType = Literal["bsl", "ssl"]
PoolSource = Literal[
    "swing_high",
    "swing_low",
    "equal_high",
    "equal_low",
    "pdh",
    "pdl",
    "session_high",
    "session_low",
    "round_number",
]
SweepType = Literal["wick_sweep", "multi_bar_sweep", "aggressive_sweep"]


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------
@dataclass
class LiquidityPool:
    """A single liquidity level (buy-side or sell-side)."""

    price: float
    pool_type: PoolType
    source: PoolSource
    created_at: pd.Timestamp
    touches: int = 1
    swept: bool = False
    swept_at: Optional[pd.Timestamp] = None
    distance_from_price: float = 0.0

    # Internal ranking score (higher = more significant)
    _rank_score: float = field(default=0.0, repr=False)


@dataclass
class Sweep:
    """A detected liquidity sweep event."""

    pool: LiquidityPool
    sweep_bar_index: int
    sweep_price: float
    close_back_price: float
    sweep_type: SweepType
    bars_to_close: int
    confirmed_at: int = 0        # bar index where sweep is actually knowable


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _round_number_levels(
    low: float, high: float, tick_size: float = 1.0
) -> List[float]:
    """Return round-number price levels between *low* and *high*.

    Round numbers are multiples of *tick_size* (default 1.0 which works for
    most FX majors quoted to 2-3 decimals when tick_size is e.g. 0.0100 or
    for indices when tick_size is e.g. 100).  The caller should choose an
    appropriate tick_size for the instrument.
    """
    if tick_size <= 0:
        return []
    start = np.ceil(low / tick_size) * tick_size
    stop = np.floor(high / tick_size) * tick_size
    if start > stop:
        return []
    levels = np.arange(start, stop + tick_size / 2, tick_size)
    return levels.tolist()


# ---------------------------------------------------------------------------
# LiquidityMapper
# ---------------------------------------------------------------------------
class LiquidityMapper:
    """Identifies and ranks liquidity pools from market-structure inputs.

    Parameters
    ----------
    round_number_tick : float
        Spacing used for round-number level detection.  Set according to
        the instrument (e.g. 0.0100 for EUR/USD pips, 100 for index points).
    recency_weight : float
        Weight given to recency when ranking pools.
    touches_weight : float
        Weight given to number of touches when ranking pools.
    proximity_weight : float
        Weight given to proximity to the current price when ranking pools.
    """

    def __init__(
        self,
        round_number_tick: float = 1.0,
        recency_weight: float = 0.4,
        touches_weight: float = 0.3,
        proximity_weight: float = 0.3,
    ) -> None:
        self.round_number_tick = round_number_tick
        self.recency_weight = recency_weight
        self.touches_weight = touches_weight
        self.proximity_weight = proximity_weight

    # -----------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------
    def map_pools(
        self,
        df: pd.DataFrame,
        swings: Optional[pd.DataFrame] = None,
        equal_levels: Optional[pd.DataFrame] = None,
        session_data: Optional[pd.DataFrame] = None,
    ) -> List[LiquidityPool]:
        """Build a list of :class:`LiquidityPool` objects from multiple data
        sources.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV data with columns: timestamp, open, high, low, close, volume.
        swings : pd.DataFrame, optional
            Must contain columns: ``timestamp``, ``price``, ``type``
            where ``type`` is ``'swing_high'`` or ``'swing_low'``.
        equal_levels : pd.DataFrame, optional
            Must contain columns: ``timestamp``, ``price``, ``type``
            where ``type`` is ``'equal_high'`` or ``'equal_low'``.
        session_data : pd.DataFrame, optional
            Must contain columns: ``timestamp``, ``high``, ``low``
            (one row per session), and optionally ``pdh``, ``pdl``
            for previous-day high/low.

        Returns
        -------
        list[LiquidityPool]
            Sorted by internal rank score (highest first).
        """
        pools: List[LiquidityPool] = []
        current_price = float(df["close"].iloc[-1])
        latest_ts = pd.Timestamp(df["timestamp"].iloc[-1])

        # --- Swing highs / lows -------------------------------------------
        if swings is not None and not swings.empty:
            pools.extend(self._pools_from_swings(swings))

        # --- Equal highs / lows -------------------------------------------
        if equal_levels is not None and not equal_levels.empty:
            pools.extend(self._pools_from_equal_levels(equal_levels))

        # --- Session highs / lows and PDH / PDL ---------------------------
        if session_data is not None and not session_data.empty:
            pools.extend(self._pools_from_sessions(session_data))

        # --- Round numbers ------------------------------------------------
        price_low = float(df["low"].min())
        price_high = float(df["high"].max())
        pools.extend(
            self._pools_from_round_numbers(price_low, price_high, current_price, latest_ts)
        )

        # --- Update distance and rank -------------------------------------
        self._update_distances(pools, current_price)
        self._rank_pools(pools, latest_ts)

        # Sort descending by rank score
        pools.sort(key=lambda p: p._rank_score, reverse=True)
        return pools

    def nearest_bsl(
        self, pools: List[LiquidityPool], current_price: float
    ) -> Optional[LiquidityPool]:
        """Return the nearest unswept BSL pool above *current_price*."""
        candidates = [
            p
            for p in pools
            if p.pool_type == "bsl" and not p.swept and p.price > current_price
        ]
        if not candidates:
            return None
        return min(candidates, key=lambda p: p.price - current_price)

    def nearest_ssl(
        self, pools: List[LiquidityPool], current_price: float
    ) -> Optional[LiquidityPool]:
        """Return the nearest unswept SSL pool below *current_price*."""
        candidates = [
            p
            for p in pools
            if p.pool_type == "ssl" and not p.swept and p.price < current_price
        ]
        if not candidates:
            return None
        return min(candidates, key=lambda p: current_price - p.price)

    # -----------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------
    def _pools_from_swings(self, swings: pd.DataFrame) -> List[LiquidityPool]:
        pools: List[LiquidityPool] = []
        for _, row in swings.iterrows():
            swing_type: str = row["type"]
            pool_type: PoolType = "bsl" if swing_type == "swing_high" else "ssl"
            source: PoolSource = "swing_high" if swing_type == "swing_high" else "swing_low"
            pools.append(
                LiquidityPool(
                    price=float(row["price"]),
                    pool_type=pool_type,
                    source=source,
                    created_at=pd.Timestamp(row["timestamp"]),
                )
            )
        # Count touches: pools at the same price level
        self._count_touches(pools)
        return pools

    def _pools_from_equal_levels(
        self, equal_levels: pd.DataFrame
    ) -> List[LiquidityPool]:
        pools: List[LiquidityPool] = []
        for _, row in equal_levels.iterrows():
            eq_type: str = row["type"]
            pool_type: PoolType = "bsl" if eq_type == "equal_high" else "ssl"
            source: PoolSource = "equal_high" if eq_type == "equal_high" else "equal_low"
            pools.append(
                LiquidityPool(
                    price=float(row["price"]),
                    pool_type=pool_type,
                    source=source,
                    created_at=pd.Timestamp(row["timestamp"]),
                    touches=int(row.get("touches", 2)),
                )
            )
        return pools

    def _pools_from_sessions(
        self, session_data: pd.DataFrame
    ) -> List[LiquidityPool]:
        pools: List[LiquidityPool] = []
        for _, row in session_data.iterrows():
            ts = pd.Timestamp(row["timestamp"])

            # Session high -> BSL
            pools.append(
                LiquidityPool(
                    price=float(row["high"]),
                    pool_type="bsl",
                    source="session_high",
                    created_at=ts,
                )
            )
            # Session low -> SSL
            pools.append(
                LiquidityPool(
                    price=float(row["low"]),
                    pool_type="ssl",
                    source="session_low",
                    created_at=ts,
                )
            )

            # Previous-day high / low if present
            if "pdh" in row.index and pd.notna(row["pdh"]):
                pools.append(
                    LiquidityPool(
                        price=float(row["pdh"]),
                        pool_type="bsl",
                        source="pdh",
                        created_at=ts,
                    )
                )
            if "pdl" in row.index and pd.notna(row["pdl"]):
                pools.append(
                    LiquidityPool(
                        price=float(row["pdl"]),
                        pool_type="ssl",
                        source="pdl",
                        created_at=ts,
                    )
                )
        return pools

    def _pools_from_round_numbers(
        self,
        price_low: float,
        price_high: float,
        current_price: float,
        created_at: pd.Timestamp,
    ) -> List[LiquidityPool]:
        levels = _round_number_levels(price_low, price_high, self.round_number_tick)
        pools: List[LiquidityPool] = []
        for lvl in levels:
            pool_type: PoolType = "bsl" if lvl > current_price else "ssl"
            pools.append(
                LiquidityPool(
                    price=lvl,
                    pool_type=pool_type,
                    source="round_number",
                    created_at=created_at,
                )
            )
        return pools

    @staticmethod
    def _count_touches(
        pools: List[LiquidityPool], tolerance: float = 1e-8
    ) -> None:
        """Increment ``touches`` for pools at the same price level."""
        prices = np.array([p.price for p in pools])
        for i, pool in enumerate(pools):
            same = np.abs(prices - pool.price) <= tolerance
            pool.touches = int(same.sum())

    @staticmethod
    def _update_distances(
        pools: List[LiquidityPool], current_price: float
    ) -> None:
        for pool in pools:
            pool.distance_from_price = abs(pool.price - current_price)

    def _rank_pools(
        self, pools: List[LiquidityPool], latest_ts: pd.Timestamp
    ) -> None:
        """Compute a composite rank score for each pool.

        Scoring components (each normalised to 0-1):
        - Recency: more recent creation -> higher score
        - Touches: more touches -> higher score
        - Proximity: closer to current price -> higher score
        """
        if not pools:
            return

        # --- Recency (seconds since created_at, lower is more recent) -----
        recency_secs = np.array(
            [(latest_ts - p.created_at).total_seconds() for p in pools],
            dtype=np.float64,
        )
        max_rec = recency_secs.max() if recency_secs.max() > 0 else 1.0
        recency_norm = 1.0 - (recency_secs / max_rec)

        # --- Touches -------------------------------------------------------
        touches = np.array([p.touches for p in pools], dtype=np.float64)
        max_touch = touches.max() if touches.max() > 0 else 1.0
        touches_norm = touches / max_touch

        # --- Proximity -----------------------------------------------------
        distances = np.array([p.distance_from_price for p in pools], dtype=np.float64)
        max_dist = distances.max() if distances.max() > 0 else 1.0
        proximity_norm = 1.0 - (distances / max_dist)

        # --- Composite -----------------------------------------------------
        scores = (
            self.recency_weight * recency_norm
            + self.touches_weight * touches_norm
            + self.proximity_weight * proximity_norm
        )
        for pool, score in zip(pools, scores):
            pool._rank_score = float(score)


# ---------------------------------------------------------------------------
# SweepDetector
# ---------------------------------------------------------------------------

# Default parameter grids for backtesting
DEFAULT_EXCEED_PIPS_GRID: Tuple[float, ...] = (0.5, 1.0, 2.0, 5.0)
DEFAULT_BARS_TO_CLOSE_GRID: Tuple[int, ...] = (1, 3, 5, 10)


class SweepDetector:
    """Detects when price sweeps through liquidity pools.

    Parameters
    ----------
    min_exceed_pips : float
        Minimum pips the price must exceed the pool level to qualify as a
        sweep.
    max_bars_to_close : int
        Maximum number of bars after the sweep bar within which the close
        must return back inside the pool level.
    pip_size : float
        Value of one pip for the instrument (e.g. 0.0001 for most FX,
        0.01 for JPY pairs, 1.0 for indices).
    displacement_atr_multiple : float
        A close-back bar is considered *aggressive* if the range of the
        displacement bar that follows the sweep is at least this multiple
        of the recent ATR.
    atr_period : int
        Period used for ATR calculation in displacement detection.
    """

    def __init__(
        self,
        min_exceed_pips: float = 1.0,
        max_bars_to_close: int = 5,
        pip_size: float = 0.0001,
        displacement_atr_multiple: float = 1.5,
        atr_period: int = 14,
        sweep_cooldown_bars: int = 0,
    ) -> None:
        self.min_exceed_pips = min_exceed_pips
        self.max_bars_to_close = max_bars_to_close
        self.pip_size = pip_size
        self.displacement_atr_multiple = displacement_atr_multiple
        self.atr_period = atr_period
        self.sweep_cooldown_bars = sweep_cooldown_bars

    # -----------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------
    def detect_sweeps(
        self,
        df: pd.DataFrame,
        pools: List[LiquidityPool],
        min_exceed_pips: Optional[float] = None,
        max_bars_to_close: Optional[int] = None,
    ) -> List[Sweep]:
        """Scan *df* for sweep events on the given *pools*.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV data (timestamp, open, high, low, close, volume).
        pools : list[LiquidityPool]
            Liquidity pools to test against.
        min_exceed_pips : float, optional
            Override instance default for this call.
        max_bars_to_close : int, optional
            Override instance default for this call.

        Returns
        -------
        list[Sweep]
        """
        exceed_pips = min_exceed_pips if min_exceed_pips is not None else self.min_exceed_pips
        bars_limit = max_bars_to_close if max_bars_to_close is not None else self.max_bars_to_close
        min_exceed = exceed_pips * self.pip_size

        highs = df["high"].values.astype(np.float64)
        lows = df["low"].values.astype(np.float64)
        closes = df["close"].values.astype(np.float64)
        opens = df["open"].values.astype(np.float64)
        timestamps = df["timestamp"].values

        atr = self._compute_atr(highs, lows, closes)

        sweeps: List[Sweep] = []

        for pool in pools:
            if pool.swept:
                continue

            level = pool.price

            if pool.pool_type == "bsl":
                sweeps.extend(
                    self._detect_bsl_sweep(
                        pool,
                        level,
                        min_exceed,
                        bars_limit,
                        highs,
                        lows,
                        closes,
                        opens,
                        timestamps,
                        atr,
                    )
                )
            else:
                sweeps.extend(
                    self._detect_ssl_sweep(
                        pool,
                        level,
                        min_exceed,
                        bars_limit,
                        highs,
                        lows,
                        closes,
                        opens,
                        timestamps,
                        atr,
                    )
                )

        # Sort by sweep bar index
        sweeps.sort(key=lambda s: s.sweep_bar_index)
        return sweeps

    def run_parameter_grid(
        self,
        df: pd.DataFrame,
        pools: List[LiquidityPool],
        exceed_grid: Sequence[float] = DEFAULT_EXCEED_PIPS_GRID,
        bars_grid: Sequence[int] = DEFAULT_BARS_TO_CLOSE_GRID,
    ) -> Dict[Tuple[float, int], List[Sweep]]:
        """Run sweep detection across a grid of parameters.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV data.
        pools : list[LiquidityPool]
            Pools to scan.
        exceed_grid : sequence of float
            Values for min_exceed_pips to test.
        bars_grid : sequence of int
            Values for max_bars_to_close to test.

        Returns
        -------
        dict[(exceed_pips, bars_to_close), list[Sweep]]
        """
        results: Dict[Tuple[float, int], List[Sweep]] = {}
        for exceed in exceed_grid:
            for bars in bars_grid:
                # Reset swept state for each parameter combo
                for pool in pools:
                    pool.swept = False
                    pool.swept_at = None
                results[(exceed, bars)] = self.detect_sweeps(
                    df, pools, min_exceed_pips=exceed, max_bars_to_close=bars
                )
        return results

    # -----------------------------------------------------------------
    # Internal detection logic
    # -----------------------------------------------------------------
    def _detect_bsl_sweep(
        self,
        pool: LiquidityPool,
        level: float,
        min_exceed: float,
        bars_limit: int,
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        opens: np.ndarray,
        timestamps: np.ndarray,
        atr: np.ndarray,
    ) -> List[Sweep]:
        """Detect sweeps of a BSL pool (price exceeds above then closes back
        below)."""
        sweeps: List[Sweep] = []
        n = len(highs)

        # Find bars where the high exceeds the level by at least min_exceed
        exceed_mask = highs >= (level + min_exceed)
        indices = np.where(exceed_mask)[0]

        for idx in indices:
            sweep_price = float(highs[idx])

            # Check if this bar's close is already back below the level
            # (wick sweep / single bar)
            if closes[idx] < level:
                sweep_type = self._classify_sweep_type(
                    idx, 0, opens, closes, highs, lows, atr, pool.pool_type
                )
                sweep = Sweep(
                    pool=pool,
                    sweep_bar_index=int(idx),
                    sweep_price=sweep_price,
                    close_back_price=float(closes[idx]),
                    sweep_type=sweep_type,
                    bars_to_close=0,
                    confirmed_at=int(idx) + 1,
                )
                sweeps.append(sweep)
                pool.swept = True
                pool.swept_at = pd.Timestamp(timestamps[idx])
                break

            # Look ahead for close back below the level
            end = min(idx + bars_limit + 1, n)
            for j in range(idx + 1, end):
                if closes[j] < level:
                    bars_to_close_count = j - idx
                    sweep_type = self._classify_sweep_type(
                        idx, bars_to_close_count, opens, closes, highs, lows, atr, pool.pool_type
                    )
                    sweep = Sweep(
                        pool=pool,
                        sweep_bar_index=int(idx),
                        sweep_price=sweep_price,
                        close_back_price=float(closes[j]),
                        sweep_type=sweep_type,
                        bars_to_close=bars_to_close_count,
                        confirmed_at=int(j) + 1,
                    )
                    sweeps.append(sweep)
                    pool.swept = True
                    pool.swept_at = pd.Timestamp(timestamps[idx])
                    break

            if pool.swept:
                break

        return sweeps

    def _detect_ssl_sweep(
        self,
        pool: LiquidityPool,
        level: float,
        min_exceed: float,
        bars_limit: int,
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        opens: np.ndarray,
        timestamps: np.ndarray,
        atr: np.ndarray,
    ) -> List[Sweep]:
        """Detect sweeps of an SSL pool (price exceeds below then closes back
        above)."""
        sweeps: List[Sweep] = []
        n = len(lows)

        exceed_mask = lows <= (level - min_exceed)
        indices = np.where(exceed_mask)[0]

        for idx in indices:
            sweep_price = float(lows[idx])

            if closes[idx] > level:
                sweep_type = self._classify_sweep_type(
                    idx, 0, opens, closes, highs, lows, atr, pool.pool_type
                )
                sweep = Sweep(
                    pool=pool,
                    sweep_bar_index=int(idx),
                    sweep_price=sweep_price,
                    close_back_price=float(closes[idx]),
                    sweep_type=sweep_type,
                    bars_to_close=0,
                    confirmed_at=int(idx) + 1,
                )
                sweeps.append(sweep)
                pool.swept = True
                pool.swept_at = pd.Timestamp(timestamps[idx])
                break

            end = min(idx + bars_limit + 1, n)
            for j in range(idx + 1, end):
                if closes[j] > level:
                    bars_to_close_count = j - idx
                    sweep_type = self._classify_sweep_type(
                        idx, bars_to_close_count, opens, closes, highs, lows, atr, pool.pool_type
                    )
                    sweep = Sweep(
                        pool=pool,
                        sweep_bar_index=int(idx),
                        sweep_price=sweep_price,
                        close_back_price=float(closes[j]),
                        sweep_type=sweep_type,
                        bars_to_close=bars_to_close_count,
                        confirmed_at=int(j) + 1,
                    )
                    sweeps.append(sweep)
                    pool.swept = True
                    pool.swept_at = pd.Timestamp(timestamps[idx])
                    break

            if pool.swept:
                break

        return sweeps

    def _classify_sweep_type(
        self,
        sweep_idx: int,
        bars_to_close: int,
        opens: np.ndarray,
        closes: np.ndarray,
        highs: np.ndarray,
        lows: np.ndarray,
        atr: np.ndarray,
        pool_type: PoolType,
    ) -> SweepType:
        """Classify a sweep as wick, multi-bar, or aggressive.

        - ``wick_sweep``: single-bar rejection (bars_to_close == 0).
        - ``aggressive_sweep``: the bar immediately after the sweep shows
          displacement (large range relative to ATR) in the opposing
          direction.
        - ``multi_bar_sweep``: everything else.
        """
        if bars_to_close == 0:
            # Even a wick sweep can be aggressive if the same bar shows
            # displacement body relative to ATR.
            return "wick_sweep"

        # Check displacement on the bar right after the sweep bar
        disp_idx = sweep_idx + 1
        if disp_idx < len(closes):
            bar_range = highs[disp_idx] - lows[disp_idx]
            local_atr = atr[disp_idx] if atr[disp_idx] > 0 else 1e-10

            # Displacement must also move *away* from the swept level
            if pool_type == "bsl":
                # After BSL sweep, aggressive displacement is bearish
                is_opposing = closes[disp_idx] < opens[disp_idx]
            else:
                # After SSL sweep, aggressive displacement is bullish
                is_opposing = closes[disp_idx] > opens[disp_idx]

            if is_opposing and bar_range >= self.displacement_atr_multiple * local_atr:
                return "aggressive_sweep"

        return "multi_bar_sweep"

    # -----------------------------------------------------------------
    # ATR helper
    # -----------------------------------------------------------------
    @staticmethod
    def _compute_atr(
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        period: int = 14,
    ) -> np.ndarray:
        """Compute ATR using Wilder's smoothing (EMA-style)."""
        n = len(highs)
        tr = np.empty(n, dtype=np.float64)
        tr[0] = highs[0] - lows[0]
        for i in range(1, n):
            hl = highs[i] - lows[i]
            hc = abs(highs[i] - closes[i - 1])
            lc = abs(lows[i] - closes[i - 1])
            tr[i] = max(hl, hc, lc)

        atr = np.empty(n, dtype=np.float64)
        atr[:period] = 0.0
        if n >= period:
            atr[period - 1] = tr[:period].mean()
            alpha = 1.0 / period
            for i in range(period, n):
                atr[i] = atr[i - 1] * (1 - alpha) + tr[i] * alpha
        return atr
