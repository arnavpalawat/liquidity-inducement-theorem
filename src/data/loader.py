"""
Data loading, cleaning, session labeling, and synthetic data generation
for the Liquidity Inducement Theorem (LIT) backtesting system.

Provides:
    - DataLoader: download and clean forex/futures OHLCV via yfinance
    - SessionLabeler: annotate bars with sessions, kill zones, PDH/PDL, etc.
    - generate_sample_data(): create realistic synthetic 5-min OHLCV data
"""

from __future__ import annotations

import logging
from datetime import datetime, time, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Map of human-friendly symbol names to yfinance tickers
SYMBOL_MAP: Dict[str, str] = {
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X",
    "XAUUSD": "GC=F",       # Gold futures as proxy for XAU/USD
    "ES": "ES=F",            # E-mini S&P 500 futures
    "NQ": "NQ=F",            # E-mini Nasdaq-100 futures
}

# Map user-friendly timeframe labels to yfinance interval strings.
# yfinance intervals: 1m, 2m, 5m, 15m, 30m, 60m, 90m, 1h, 1d, 5d, 1wk, 1mo, 3mo
TIMEFRAME_MAP: Dict[str, str] = {
    "M1": "1m",
    "M5": "5m",
    "M15": "15m",
    "H1": "1h",
    "H4": "4h",    # yfinance does not natively support 4h; we resample from 1h
    "D1": "1d",
}

# yfinance constrains how far back intraday data can go depending on interval.
# These are the maximum *period* strings we can safely request.
_MAX_PERIOD: Dict[str, str] = {
    "1m": "7d",
    "5m": "60d",
    "15m": "60d",
    "1h": "730d",
    "4h": "730d",   # fetched as 1h then resampled
    "1d": "max",
}


# ---------------------------------------------------------------------------
# DataLoader
# ---------------------------------------------------------------------------

class DataLoader:
    """Download, clean, and store forex/futures OHLCV data via yfinance.

    Parameters
    ----------
    symbol : str
        One of the keys in ``SYMBOL_MAP`` (e.g. ``"EURUSD"``), or any raw
        yfinance ticker string.
    timeframe : str
        One of ``"M1"``, ``"M5"``, ``"M15"``, ``"H1"``, ``"H4"``, ``"D1"``.

    Attributes
    ----------
    data : pd.DataFrame | None
        The cleaned OHLCV DataFrame after :meth:`load` has been called.
    """

    def __init__(self, symbol: str, timeframe: str) -> None:
        if timeframe not in TIMEFRAME_MAP:
            raise ValueError(
                f"Unsupported timeframe '{timeframe}'. "
                f"Choose from {list(TIMEFRAME_MAP.keys())}."
            )
        self.symbol: str = symbol
        self.timeframe: str = timeframe
        self._yf_ticker: str = SYMBOL_MAP.get(symbol, symbol)
        self._yf_interval: str = TIMEFRAME_MAP[timeframe]
        self.data: Optional[pd.DataFrame] = None

    # ----- public API -------------------------------------------------------

    def load(
        self,
        start: Optional[str] = None,
        end: Optional[str] = None,
        period: Optional[str] = None,
    ) -> pd.DataFrame:
        """Download data, clean it, and return the resulting DataFrame.

        Parameters
        ----------
        start, end : str or None
            Date strings understood by yfinance (e.g. ``"2024-01-01"``).
            If provided, they take precedence over *period*.
        period : str or None
            A yfinance period string such as ``"60d"`` or ``"6mo"``.  When
            neither *start*/*end* nor *period* are given, the loader picks
            the maximum period allowed for the chosen interval.

        Returns
        -------
        pd.DataFrame
            Cleaned OHLCV data with a UTC DatetimeIndex named ``"Datetime"``.
        """
        raw = self._download(start=start, end=end, period=period)
        cleaned = self._clean(raw)
        self.data = cleaned
        return self.data

    # ----- download ---------------------------------------------------------

    def _download(
        self,
        start: Optional[str] = None,
        end: Optional[str] = None,
        period: Optional[str] = None,
    ) -> pd.DataFrame:
        """Fetch raw data from yfinance."""
        fetch_interval = self._yf_interval
        needs_resample = False

        # yfinance does not support a 4h interval; fetch 1h and resample later
        if self._yf_interval == "4h":
            fetch_interval = "1h"
            needs_resample = True

        kwargs: Dict = {"interval": fetch_interval}
        if start and end:
            kwargs["start"] = start
            kwargs["end"] = end
        else:
            kwargs["period"] = period or _MAX_PERIOD.get(fetch_interval, "60d")

        logger.info(
            "Downloading %s (%s) interval=%s  %s",
            self.symbol,
            self._yf_ticker,
            fetch_interval,
            kwargs,
        )

        ticker = yf.Ticker(self._yf_ticker)
        df: pd.DataFrame = ticker.history(**kwargs)

        if df.empty:
            raise RuntimeError(
                f"yfinance returned no data for {self._yf_ticker} with {kwargs}"
            )

        if needs_resample:
            df = self._resample_to_4h(df)

        return df

    @staticmethod
    def _resample_to_4h(df: pd.DataFrame) -> pd.DataFrame:
        """Resample 1-hour bars into 4-hour bars."""
        ohlcv = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        resampled = ohlcv.resample("4h").agg(
            {
                "Open": "first",
                "High": "max",
                "Low": "min",
                "Close": "last",
                "Volume": "sum",
            }
        ).dropna(subset=["Open"])
        return resampled

    # ----- cleaning ---------------------------------------------------------

    def _clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """Validate and clean a raw OHLCV DataFrame.

        Steps:
        1. Keep only OHLCV columns.
        2. Normalize index to UTC DatetimeIndex.
        3. Drop duplicate timestamps.
        4. Sort chronologically.
        5. Fix OHLC integrity violations.
        6. Ensure Volume >= 0.
        7. Forward-fill small gaps; log large ones.
        8. Set proper dtypes.
        """
        # 1. Select / rename columns
        df = self._select_columns(df)

        # 2. Normalize timestamps to UTC
        df = self._normalize_timestamps(df)

        # 3-4. Dedup + sort
        df = df[~df.index.duplicated(keep="first")]
        df = df.sort_index()

        # 5. OHLC integrity
        df = self._fix_ohlc_integrity(df)

        # 6. Volume >= 0
        df["Volume"] = df["Volume"].clip(lower=0)

        # 7. Gap handling
        df = self._handle_gaps(df)

        # 8. Proper dtypes
        for col in ["Open", "High", "Low", "Close"]:
            df[col] = df[col].astype(np.float64)
        df["Volume"] = df["Volume"].astype(np.float64)

        df.index.name = "Datetime"
        return df

    @staticmethod
    def _select_columns(df: pd.DataFrame) -> pd.DataFrame:
        """Keep only OHLCV columns, creating Volume if absent."""
        needed = ["Open", "High", "Low", "Close", "Volume"]
        for col in needed:
            if col not in df.columns:
                if col == "Volume":
                    df[col] = 0.0
                else:
                    raise KeyError(f"Required column '{col}' missing from data.")
        return df[needed].copy()

    @staticmethod
    def _normalize_timestamps(df: pd.DataFrame) -> pd.DataFrame:
        """Ensure the index is a tz-aware UTC DatetimeIndex."""
        if not isinstance(df.index, pd.DatetimeIndex):
            df.index = pd.to_datetime(df.index)
        if df.index.tz is None:
            df = df.tz_localize("UTC")
        else:
            df = df.tz_convert("UTC")
        return df

    @staticmethod
    def _fix_ohlc_integrity(df: pd.DataFrame) -> pd.DataFrame:
        """Repair bars where High/Low violate basic OHLC constraints.

        Rules enforced:
            - High >= max(Open, Close)
            - Low  <= min(Open, Close)
        """
        body_high = df[["Open", "Close"]].max(axis=1)
        body_low = df[["Open", "Close"]].min(axis=1)

        mask_high = df["High"] < body_high
        if mask_high.any():
            count = int(mask_high.sum())
            logger.warning("Fixed %d bars where High < max(Open, Close).", count)
            df.loc[mask_high, "High"] = body_high[mask_high]

        mask_low = df["Low"] > body_low
        if mask_low.any():
            count = int(mask_low.sum())
            logger.warning("Fixed %d bars where Low > min(Open, Close).", count)
            df.loc[mask_low, "Low"] = body_low[mask_low]

        return df

    def _handle_gaps(self, df: pd.DataFrame) -> pd.DataFrame:
        """Detect gaps and forward-fill small ones (up to 5 missing bars).

        Larger gaps (e.g. weekends) are logged but left as-is because forex
        markets are genuinely closed.
        """
        if df.empty or len(df) < 2:
            return df

        expected_freq = self._infer_freq(df)
        if expected_freq is None:
            return df

        full_idx = pd.date_range(
            start=df.index[0], end=df.index[-1], freq=expected_freq
        )
        missing = full_idx.difference(df.index)

        if missing.empty:
            return df

        # Classify gaps as small (fillable) or large (weekend / holiday)
        max_fill_bars = 5
        gap_threshold = expected_freq * (max_fill_bars + 1)

        # Build contiguous gap groups
        gap_starts: List[pd.Timestamp] = []
        gap_ends: List[pd.Timestamp] = []
        if len(missing) > 0:
            gap_start = missing[0]
            prev = missing[0]
            for ts in missing[1:]:
                if ts - prev > expected_freq:
                    gap_starts.append(gap_start)
                    gap_ends.append(prev)
                    gap_start = ts
                prev = ts
            gap_starts.append(gap_start)
            gap_ends.append(prev)

        small_fill_count = 0
        large_gap_count = 0
        for gs, ge in zip(gap_starts, gap_ends):
            gap_len = ge - gs + expected_freq
            if gap_len <= gap_threshold:
                small_fill_count += 1
            else:
                large_gap_count += 1

        if small_fill_count:
            logger.info(
                "Forward-filling %d small gap(s) (up to %d bars each).",
                small_fill_count,
                max_fill_bars,
            )
        if large_gap_count:
            logger.info(
                "Detected %d large gap(s) (weekends / holidays); not filling.",
                large_gap_count,
            )

        # Only fill bars that belong to small gaps
        fill_timestamps: List[pd.Timestamp] = []
        for gs, ge in zip(gap_starts, gap_ends):
            gap_len = ge - gs + expected_freq
            if gap_len <= gap_threshold:
                rng = pd.date_range(start=gs, end=ge, freq=expected_freq)
                fill_timestamps.extend(rng)

        if fill_timestamps:
            fill_idx = pd.DatetimeIndex(fill_timestamps)
            df = df.reindex(df.index.union(fill_idx))
            df = df.ffill()

        return df

    @staticmethod
    def _infer_freq(df: pd.DataFrame) -> Optional[pd.Timedelta]:
        """Infer the most common bar spacing in the DataFrame."""
        diffs = df.index.to_series().diff().dropna()
        if diffs.empty:
            return None
        return diffs.mode().iloc[0]


# ---------------------------------------------------------------------------
# SessionLabeler
# ---------------------------------------------------------------------------

class SessionLabeler:
    """Annotate an OHLCV DataFrame with session / kill-zone labels and
    reference levels (PDH, PDL, Asian High/Low, day of week).

    Usage::

        labeler = SessionLabeler()
        df = labeler.label(df)
    """

    # Session boundaries (UTC)
    _ASIAN_START = time(0, 0)
    _ASIAN_END = time(8, 0)
    _LONDON_START = time(8, 0)
    _LONDON_END = time(16, 0)
    _NY_START = time(13, 0)
    _NY_END = time(22, 0)

    # Kill zone boundaries (UTC)
    _LONDON_KZ_START = time(7, 0)
    _LONDON_KZ_END = time(10, 0)
    _NY_KZ_START = time(12, 0)
    _NY_KZ_END = time(15, 0)
    _LONDON_CLOSE_KZ_START = time(15, 0)
    _LONDON_CLOSE_KZ_END = time(17, 0)

    def label(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add session, kill-zone, and reference-level columns in-place.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame with a UTC DatetimeIndex.

        Returns
        -------
        pd.DataFrame
            The same DataFrame with additional columns:
            ``session``, ``kill_zone``, ``day_of_week``,
            ``PDH``, ``PDL``, ``asian_high``, ``asian_low``.
        """
        df = df.copy()
        idx = df.index

        bar_times = idx.time

        # --- Sessions -------------------------------------------------------
        df["session"] = self._classify_sessions(bar_times)

        # --- Kill zones -----------------------------------------------------
        df["kill_zone"] = self._classify_kill_zones(bar_times)

        # --- Day of week (Monday=0 .. Sunday=6) -----------------------------
        df["day_of_week"] = idx.dayofweek

        # --- Previous Day High / Low ----------------------------------------
        df = self._add_pdh_pdl(df)

        # --- Asian session high / low for each calendar day -----------------
        df = self._add_asian_hl(df)

        return df

    # ----- helpers ----------------------------------------------------------

    @classmethod
    def _in_range(cls, t: time, start: time, end: time) -> bool:
        """Check whether *t* falls within [start, end)."""
        return start <= t < end

    @classmethod
    def _classify_sessions(cls, bar_times: pd.Index) -> pd.Categorical:
        """Return an array of session labels for each bar."""
        labels: List[str] = []
        for t in bar_times:
            parts: List[str] = []
            if cls._in_range(t, cls._ASIAN_START, cls._ASIAN_END):
                parts.append("Asian")
            if cls._in_range(t, cls._LONDON_START, cls._LONDON_END):
                parts.append("London")
            if cls._in_range(t, cls._NY_START, cls._NY_END):
                parts.append("New York")
            labels.append("|".join(parts) if parts else "Off-hours")
        return pd.Categorical(labels)

    @classmethod
    def _classify_kill_zones(cls, bar_times: pd.Index) -> pd.Categorical:
        """Return an array of kill-zone labels for each bar."""
        labels: List[str] = []
        for t in bar_times:
            parts: List[str] = []
            if cls._in_range(t, cls._LONDON_KZ_START, cls._LONDON_KZ_END):
                parts.append("London KZ")
            if cls._in_range(t, cls._NY_KZ_START, cls._NY_KZ_END):
                parts.append("NY KZ")
            if cls._in_range(t, cls._LONDON_CLOSE_KZ_START, cls._LONDON_CLOSE_KZ_END):
                parts.append("London Close KZ")
            labels.append("|".join(parts) if parts else "None")
        return pd.Categorical(labels)

    @staticmethod
    def _add_pdh_pdl(df: pd.DataFrame) -> pd.DataFrame:
        """Add Previous Day High (PDH) and Previous Day Low (PDL) columns.

        Groups by calendar date, computes each day's high/low, then shifts
        forward by one day so that every bar on day *d* sees day *d-1*'s
        extremes.
        """
        daily_hl = df.groupby(df.index.date).agg(
            day_high=("High", "max"),
            day_low=("Low", "min"),
        )
        daily_hl.index = pd.to_datetime(daily_hl.index)
        daily_hl["PDH"] = daily_hl["day_high"].shift(1)
        daily_hl["PDL"] = daily_hl["day_low"].shift(1)

        date_series = pd.to_datetime(df.index.date)
        df["PDH"] = daily_hl["PDH"].reindex(date_series).values
        df["PDL"] = daily_hl["PDL"].reindex(date_series).values

        return df

    @classmethod
    def _add_asian_hl(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Add Asian-session High / Low for each calendar day.

        For every bar on a given date, ``asian_high`` and ``asian_low``
        reflect the High/Low of bars in the Asian session (00:00-08:00 UTC)
        of that same date.
        """
        asian_mask = df.index.map(
            lambda ts: cls._in_range(ts.time(), cls._ASIAN_START, cls._ASIAN_END)
        )
        asian_bars = df.loc[asian_mask]

        if asian_bars.empty:
            df["asian_high"] = np.nan
            df["asian_low"] = np.nan
            return df

        asian_daily = asian_bars.groupby(asian_bars.index.date).agg(
            asian_high=("High", "max"),
            asian_low=("Low", "min"),
        )
        asian_daily.index = pd.to_datetime(asian_daily.index)

        date_series = pd.to_datetime(df.index.date)
        df["asian_high"] = asian_daily["asian_high"].reindex(date_series).values
        df["asian_low"] = asian_daily["asian_low"].reindex(date_series).values

        return df


# ---------------------------------------------------------------------------
# Synthetic data generation
# ---------------------------------------------------------------------------

def generate_sample_data(
    symbol: str = "EURUSD",
    months: int = 6,
    timeframe_minutes: int = 5,
    start_price: float = 1.0800,
    seed: Optional[int] = 42,
) -> pd.DataFrame:
    """Create realistic synthetic 5-minute OHLCV data for testing.

    The generator simulates forex-like price action with:
      - Proper candlestick relationships (H >= max(O,C), L <= min(O,C))
      - Session-based volatility (higher London / NY, lower Asian)
      - Realistic spread / volume patterns
      - Weekend gaps (no bars Sat 00:00 -- Sun 23:55 UTC)

    Parameters
    ----------
    symbol : str
        A label stored in the returned DataFrame's ``attrs`` for reference.
    months : int
        Approximate number of months of data to generate (default 6).
    timeframe_minutes : int
        Bar interval in minutes (default 5).
    start_price : float
        Opening price for the first bar.
    seed : int or None
        Random seed for reproducibility.

    Returns
    -------
    pd.DataFrame
        OHLCV DataFrame with a UTC DatetimeIndex named ``"Datetime"``.
    """
    rng = np.random.default_rng(seed)

    # Build a full minute-aligned timestamp index, then remove weekends
    end_dt = datetime.utcnow().replace(second=0, microsecond=0)
    start_dt = end_dt - timedelta(days=months * 30)
    freq = f"{timeframe_minutes}min"

    full_idx = pd.date_range(start=start_dt, end=end_dt, freq=freq, tz="UTC")
    # Remove Saturday (5) and Sunday (6)
    full_idx = full_idx[~full_idx.dayofweek.isin([5, 6])]

    n_bars = len(full_idx)
    if n_bars == 0:
        raise RuntimeError("Generated zero bars -- check parameters.")

    # ----- volatility profile per bar based on session ----------------------
    # Base volatility in price-units per bar
    base_vol = start_price * 0.00012  # ~1.2 pips per 5-min bar for EURUSD

    hour = full_idx.hour
    vol_mult = np.ones(n_bars, dtype=np.float64)

    # Asian (00-08): low vol
    asian_mask = hour < 8
    vol_mult[asian_mask] = 0.6

    # London (08-16): high vol
    london_mask = (hour >= 8) & (hour < 16)
    vol_mult[london_mask] = 1.4

    # NY overlap (13-16): highest vol
    overlap_mask = (hour >= 13) & (hour < 16)
    vol_mult[overlap_mask] = 1.7

    # NY post-overlap (16-22)
    ny_post = (hour >= 16) & (hour < 22)
    vol_mult[ny_post] = 1.1

    bar_vol = base_vol * vol_mult

    # ----- Generate close-to-close returns ----------------------------------
    # Use a mean-reverting random walk (Ornstein-Uhlenbeck-like)
    mean_level = start_price
    mean_reversion = 0.0002  # strength of pull back to mean

    closes = np.empty(n_bars, dtype=np.float64)
    closes[0] = start_price

    for i in range(1, n_bars):
        drift = -mean_reversion * (closes[i - 1] - mean_level)
        noise = rng.normal(0, bar_vol[i])
        closes[i] = closes[i - 1] + drift + noise

    # ----- Derive O, H, L from C -------------------------------------------
    opens = np.empty(n_bars, dtype=np.float64)
    opens[0] = start_price
    opens[1:] = closes[:-1]  # open = previous close (no gaps intraday)

    # Introduce small weekend gaps
    day_change = full_idx[1:].date != full_idx[:-1].date
    for i in range(1, n_bars):
        if day_change[i - 1]:
            gap = rng.normal(0, bar_vol[i] * 0.5)
            opens[i] = closes[i - 1] + gap

    body_high = np.maximum(opens, closes)
    body_low = np.minimum(opens, closes)

    # Wicks: extend beyond body by a random fraction of bar_vol
    upper_wick = np.abs(rng.normal(0, bar_vol * 0.5))
    lower_wick = np.abs(rng.normal(0, bar_vol * 0.5))

    highs = body_high + upper_wick
    lows = body_low - lower_wick

    # ----- Volume -----------------------------------------------------------
    # Volume loosely correlated with volatility
    base_volume = 1000.0
    volume = rng.poisson(lam=base_volume * vol_mult).astype(np.float64)

    # ----- Assemble DataFrame -----------------------------------------------
    df = pd.DataFrame(
        {
            "Open": np.round(opens, 5),
            "High": np.round(highs, 5),
            "Low": np.round(lows, 5),
            "Close": np.round(closes, 5),
            "Volume": volume,
        },
        index=full_idx,
    )
    df.index.name = "Datetime"
    df.attrs["symbol"] = symbol
    df.attrs["timeframe_minutes"] = timeframe_minutes

    return df


# ---------------------------------------------------------------------------
# Convenience / CLI
# ---------------------------------------------------------------------------

def _demo() -> None:
    """Quick demonstration: generate synthetic data and label it."""
    logging.basicConfig(level=logging.INFO)

    logger.info("Generating synthetic 5-min EURUSD data (6 months)...")
    df = generate_sample_data()
    logger.info("Generated %d bars from %s to %s", len(df), df.index[0], df.index[-1])

    labeler = SessionLabeler()
    df = labeler.label(df)

    print(df.head(20).to_string())
    print(f"\nColumns: {list(df.columns)}")
    print(f"Shape:   {df.shape}")
    print(f"Dtypes:\n{df.dtypes}")


if __name__ == "__main__":
    _demo()
