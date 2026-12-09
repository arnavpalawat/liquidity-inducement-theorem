"""Persistent trade history for Kelly sizing across restarts."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_DEFAULT_DIR = os.path.expanduser("~/.lit")
_DEFAULT_FILE = "trade_history.json"


class TradeHistoryStore:
    """JSON-file-based trade log for persisting R-multiples.

    Stores completed trades so KellySizer can rebuild its state
    after a restart.

    Parameters
    ----------
    path : str or None
        Path to the JSON file. Defaults to ``~/.lit/trade_history.json``.
    """

    def __init__(self, path: Optional[str] = None) -> None:
        if path is None:
            path = os.path.join(_DEFAULT_DIR, _DEFAULT_FILE)
        self._path = path
        self._trades: List[Dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self._path):
            self._trades = []
            return
        try:
            with open(self._path, "r") as f:
                self._trades = json.load(f)
            logger.info("Loaded %d trades from %s", len(self._trades), self._path)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Failed to load trade history: %s", exc)
            self._trades = []

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        with open(self._path, "w") as f:
            json.dump(self._trades, f, indent=2)

    @property
    def trades(self) -> List[Dict[str, Any]]:
        return list(self._trades)

    def save_trade(
        self,
        r_multiple: float,
        setup_type: str = "",
        direction: str = "",
        entry_price: float = 0.0,
        exit_price: float = 0.0,
        timestamp: Optional[str] = None,
    ) -> None:
        """Append a completed trade and persist to disk."""
        if timestamp is None:
            timestamp = datetime.now(timezone.utc).isoformat()

        record = {
            "r_multiple": r_multiple,
            "setup_type": setup_type,
            "direction": direction,
            "entry_price": entry_price,
            "exit_price": exit_price,
            "timestamp": timestamp,
        }
        self._trades.append(record)
        self._save()
        logger.info(
            "Saved trade: R=%.2f, setup=%s, dir=%s",
            r_multiple, setup_type, direction,
        )

    def load_trades(self) -> List[Dict[str, Any]]:
        """Return all stored trades."""
        return list(self._trades)
