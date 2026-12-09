"""Live data feed via OANDA candle polling."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional, Tuple

import pandas as pd

from src.broker.client import OandaClient
from src.broker.config import OandaConfig

logger = logging.getLogger(__name__)


class CandleAccumulator:
    """Rolling DataFrame buffer that converts OANDA candle format to detector format.

    Maintains a fixed-size window of candles in lowercase-column format
    compatible with the detector pipeline.
    """

    def __init__(self, max_bars: int = 2000) -> None:
        self._max_bars = max_bars
        self._df: Optional[pd.DataFrame] = None
        self._last_time: Optional[str] = None

    @property
    def df(self) -> Optional[pd.DataFrame]:
        """Current accumulated DataFrame (detector-ready format)."""
        return self._df

    @property
    def last_time(self) -> Optional[str]:
        """RFC3339 timestamp of the last complete candle."""
        return self._last_time

    @property
    def bar_count(self) -> int:
        return 0 if self._df is None else len(self._df)

    def ingest(self, raw_candles: list) -> int:
        """Ingest OANDA candle dicts and return count of new bars added.

        Only complete candles are ingested. Incomplete (in-progress) candles
        are filtered out.

        Parameters
        ----------
        raw_candles : list
            OANDA candle dicts with 'time', 'volume', 'complete', 'mid' keys.

        Returns
        -------
        int
            Number of new bars added.
        """
        complete = [c for c in raw_candles if c.get("complete", False)]
        if not complete:
            return 0

        rows = []
        for c in complete:
            mid = c.get("mid", {})
            rows.append({
                "timestamp": pd.Timestamp(c["time"]),
                "open": float(mid.get("o", 0)),
                "high": float(mid.get("h", 0)),
                "low": float(mid.get("l", 0)),
                "close": float(mid.get("c", 0)),
                "volume": int(c.get("volume", 0)),
            })

        new_df = pd.DataFrame(rows)

        if self._df is None:
            self._df = new_df.reset_index(drop=True)
            new_count = len(new_df)
        else:
            # Deduplicate: only add bars newer than last known
            if self._last_time is not None:
                last_ts = pd.Timestamp(self._last_time)
                new_df = new_df[new_df["timestamp"] > last_ts]

            if new_df.empty:
                return 0

            new_count = len(new_df)
            self._df = pd.concat([self._df, new_df], ignore_index=True)

            # Trim to max size
            if len(self._df) > self._max_bars:
                self._df = self._df.iloc[-self._max_bars :].reset_index(drop=True)

        if not self._df.empty:
            self._last_time = str(self._df["timestamp"].iloc[-1])

        return new_count


class LiveDataFeed:
    """Coordinates LTF and HTF candle polling via OandaClient.

    Tracks last fetch time for each timeframe and signals when new
    complete bars arrive.
    """

    def __init__(self, client: OandaClient, config: OandaConfig) -> None:
        self._client = client
        self._config = config
        self._ltf = CandleAccumulator(max_bars=2000)
        self._htf = CandleAccumulator(max_bars=500)

    @property
    def ltf_df(self) -> Optional[pd.DataFrame]:
        return self._ltf.df

    @property
    def htf_df(self) -> Optional[pd.DataFrame]:
        return self._htf.df

    @property
    def ltf_bar_count(self) -> int:
        return self._ltf.bar_count

    @property
    def htf_bar_count(self) -> int:
        return self._htf.bar_count

    def fetch_initial(self) -> Tuple[int, int]:
        """Fetch historical bars to warm up the detector pipeline.

        Returns
        -------
        tuple[int, int]
            (ltf_bars, htf_bars) loaded.
        """
        instrument = self._config.instrument
        warmup = self._config.warmup_bars

        logger.info(
            "Fetching initial %d LTF (%s) candles for %s...",
            warmup, self._config.ltf_granularity, instrument,
        )
        ltf_candles = self._client.get_candles(
            instrument,
            self._config.ltf_granularity,
            count=warmup,
        )
        ltf_new = self._ltf.ingest(ltf_candles)

        logger.info(
            "Fetching initial %d HTF (%s) candles for %s...",
            warmup, self._config.htf_granularity, instrument,
        )
        htf_candles = self._client.get_candles(
            instrument,
            self._config.htf_granularity,
            count=warmup,
        )
        htf_new = self._htf.ingest(htf_candles)

        logger.info("Initial data: %d LTF bars, %d HTF bars.", ltf_new, htf_new)
        return ltf_new, htf_new

    def poll(self) -> Tuple[int, int]:
        """Poll for new candles on both timeframes.

        Returns
        -------
        tuple[int, int]
            (new_ltf_bars, new_htf_bars).
        """
        instrument = self._config.instrument

        # Fetch recent candles (small count — just need new ones)
        ltf_candles = self._client.get_candles(
            instrument,
            self._config.ltf_granularity,
            count=5,
        )
        ltf_new = self._ltf.ingest(ltf_candles)

        htf_candles = self._client.get_candles(
            instrument,
            self._config.htf_granularity,
            count=5,
        )
        htf_new = self._htf.ingest(htf_candles)

        if ltf_new > 0 or htf_new > 0:
            logger.debug("Poll: +%d LTF, +%d HTF bars.", ltf_new, htf_new)

        return ltf_new, htf_new
