"""OANDA configuration and environment loading."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional


_PRACTICE_URL = "https://api-fxpractice.oanda.com"
_LIVE_URL = "https://api-fxtrade.oanda.com"

# OANDA granularity strings
GRANULARITY_MAP = {
    "M1": "M1",
    "M5": "M5",
    "M15": "M15",
    "H1": "H1",
    "H4": "H4",
    "D": "D",
}


def pair_to_oanda(pair: str) -> str:
    """Convert e.g. 'EURUSD' -> 'EUR_USD'."""
    if "_" in pair:
        return pair
    if len(pair) == 6:
        return f"{pair[:3]}_{pair[3:]}"
    return pair


def oanda_to_pair(instrument: str) -> str:
    """Convert e.g. 'EUR_USD' -> 'EURUSD'."""
    return instrument.replace("_", "")


@dataclass
class OandaConfig:
    """OANDA v20 API configuration."""

    api_url: str = _PRACTICE_URL
    api_token: str = ""
    account_id: str = ""
    instrument: str = "EUR_USD"

    # Timeframes
    ltf_granularity: str = "M5"
    htf_granularity: str = "H1"

    # Risk parameters
    risk_pct: float = 1.0
    pip_size: float = 0.0001

    # Polling
    poll_interval: float = 5.0
    sync_interval: float = 60.0

    # Limits
    max_open_positions: int = 3
    max_daily_loss_pct: float = 3.0

    # Strategy config overrides (passed to LITStrategy)
    strategy_config: dict = field(default_factory=dict)

    # Historical bars to fetch on startup for detector warm-up
    warmup_bars: int = 1000

    @classmethod
    def from_env(cls) -> OandaConfig:
        """Load configuration from environment variables."""
        token = os.environ.get("OANDA_API_TOKEN", "")
        account_id = os.environ.get("OANDA_ACCOUNT_ID", "")
        instrument = os.environ.get("OANDA_INSTRUMENT", "EUR_USD")

        if not token:
            raise ValueError("OANDA_API_TOKEN environment variable is required")
        if not account_id:
            raise ValueError("OANDA_ACCOUNT_ID environment variable is required")

        # Normalize instrument format
        instrument = pair_to_oanda(instrument)

        api_url = os.environ.get("OANDA_API_URL", _PRACTICE_URL)
        ltf = os.environ.get("OANDA_LTF", "M5")
        htf = os.environ.get("OANDA_HTF", "H1")
        risk_pct = float(os.environ.get("OANDA_RISK_PCT", "1.0"))
        poll_interval = float(os.environ.get("OANDA_POLL_INTERVAL", "5.0"))
        max_daily_loss = float(os.environ.get("OANDA_MAX_DAILY_LOSS_PCT", "3.0"))

        return cls(
            api_url=api_url,
            api_token=token,
            account_id=account_id,
            instrument=instrument,
            ltf_granularity=ltf,
            htf_granularity=htf,
            risk_pct=risk_pct,
            poll_interval=poll_interval,
            max_daily_loss_pct=max_daily_loss,
        )

    @property
    def headers(self) -> dict:
        """HTTP headers for OANDA v20 API requests."""
        return {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
            "Accept-Datetime-Format": "RFC3339",
        }
