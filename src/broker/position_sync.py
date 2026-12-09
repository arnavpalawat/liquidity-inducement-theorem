"""Live position management with 50/30/20 partial take-profit scheme."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.backtest.kelly import KellySizer
from src.broker.client import OandaClient, OandaAPIError
from src.broker.config import OandaConfig
from src.broker.trade_history import TradeHistoryStore
from src.strategy.lit_strategy import TradeSignal

logger = logging.getLogger(__name__)


@dataclass
class LivePosition:
    """Tracks a live position with partial TP management.

    Mirrors the backtest Position dataclass but adds OANDA-specific
    fields for trade ID tracking and API synchronization.
    """

    oanda_trade_id: str
    signal: TradeSignal
    initial_units: int
    remaining_units: int
    status: str = "open"  # open, partial_tp1, partial_tp2, closed
    current_stop: float = 0.0
    realized_pnl: float = 0.0
    fills: List[Dict] = field(default_factory=list)
    pending_order_id: Optional[str] = None  # For limit orders not yet filled

    def __post_init__(self) -> None:
        if self.current_stop == 0.0:
            self.current_stop = self.signal.stop_loss

    @property
    def direction(self) -> str:
        return self.signal.direction

    @property
    def is_long(self) -> bool:
        return self.direction == "long"


class LivePositionManager:
    """Manages live positions with the 50/30/20 partial TP scheme.

    Checks positions against current price and executes partial closes
    via the OANDA API when TP levels are hit.
    """

    def __init__(
        self,
        client: OandaClient,
        config: OandaConfig,
        kelly_sizer: Optional[KellySizer] = None,
        trade_history: Optional[TradeHistoryStore] = None,
    ) -> None:
        self._client = client
        self._config = config
        self._kelly_sizer = kelly_sizer
        self._trade_history = trade_history
        self._positions: Dict[str, LivePosition] = {}  # keyed by oanda_trade_id
        self._daily_pnl: float = 0.0
        self._daily_pnl_date: Optional[str] = None

    @property
    def open_positions(self) -> List[LivePosition]:
        return [p for p in self._positions.values() if p.status != "closed"]

    @property
    def open_count(self) -> int:
        return len(self.open_positions)

    @property
    def daily_pnl(self) -> float:
        return self._daily_pnl

    def register_position(self, pos: LivePosition) -> None:
        """Register a new position for tracking."""
        self._positions[pos.oanda_trade_id] = pos
        logger.info(
            "Registered position %s: %s %d units, SL=%.5f",
            pos.oanda_trade_id, pos.direction, pos.initial_units, pos.current_stop,
        )

    def update_all(self, bid: float, ask: float) -> None:
        """Check all open positions against current price and execute partials.

        Parameters
        ----------
        bid : float
            Current bid price (used for long exits).
        ask : float
            Current ask price (used for short exits).
        """
        for pos in list(self.open_positions):
            try:
                self._update_position(pos, bid, ask)
            except Exception as exc:
                logger.error(
                    "Error updating position %s: %s", pos.oanda_trade_id, exc
                )

    def _update_position(
        self, pos: LivePosition, bid: float, ask: float
    ) -> None:
        """Update a single position based on current price."""
        # Use bid for long exits, ask for short exits
        exit_price = bid if pos.is_long else ask

        signal = pos.signal

        if pos.status == "open":
            self._check_tp1(pos, exit_price, signal)
        elif pos.status == "partial_tp1":
            self._check_tp2(pos, exit_price, signal)
        elif pos.status == "partial_tp2":
            self._check_tp3(pos, exit_price, signal)

    def _check_tp1(
        self, pos: LivePosition, price: float, signal: TradeSignal
    ) -> None:
        """TP1 hit: close 50%, move SL to breakeven."""
        tp1_hit = (
            (pos.is_long and price >= signal.tp1)
            or (not pos.is_long and price <= signal.tp1)
        )
        if not tp1_hit:
            return

        close_units = int(abs(pos.initial_units) * 0.50)
        if close_units < 1:
            close_units = 1

        logger.info(
            "TP1 hit for %s @ %.5f — closing %d units (50%%)",
            pos.oanda_trade_id, price, close_units,
        )

        try:
            resp = self._client.close_trade(pos.oanda_trade_id, units=close_units)
            self._process_partial_close(pos, resp, close_units, "tp1", price)

            # Move SL to breakeven
            new_stop = signal.entry_price
            self._client.modify_trade(pos.oanda_trade_id, stop_loss=new_stop)
            pos.current_stop = new_stop
            pos.status = "partial_tp1"

            logger.info(
                "TP1 partial done. SL moved to breakeven (%.5f). Remaining: %d units.",
                new_stop, pos.remaining_units,
            )
        except OandaAPIError as exc:
            logger.error("Failed TP1 partial close for %s: %s", pos.oanda_trade_id, exc)

    def _check_tp2(
        self, pos: LivePosition, price: float, signal: TradeSignal
    ) -> None:
        """TP2 hit: close 30% of original, trail SL to TP1."""
        tp2_hit = (
            (pos.is_long and price >= signal.tp2)
            or (not pos.is_long and price <= signal.tp2)
        )
        if not tp2_hit:
            return

        close_units = int(abs(pos.initial_units) * 0.30)
        if close_units < 1:
            close_units = 1
        close_units = min(close_units, abs(pos.remaining_units))

        logger.info(
            "TP2 hit for %s @ %.5f — closing %d units (30%%)",
            pos.oanda_trade_id, price, close_units,
        )

        try:
            resp = self._client.close_trade(pos.oanda_trade_id, units=close_units)
            self._process_partial_close(pos, resp, close_units, "tp2", price)

            # Trail SL to TP1
            new_stop = signal.tp1
            self._client.modify_trade(pos.oanda_trade_id, stop_loss=new_stop)
            pos.current_stop = new_stop
            pos.status = "partial_tp2"

            logger.info(
                "TP2 partial done. SL trailed to TP1 (%.5f). Remaining: %d units.",
                new_stop, pos.remaining_units,
            )
        except OandaAPIError as exc:
            logger.error("Failed TP2 partial close for %s: %s", pos.oanda_trade_id, exc)

    def _check_tp3(
        self, pos: LivePosition, price: float, signal: TradeSignal
    ) -> None:
        """TP3 hit: close remaining 20%."""
        tp3_hit = (
            (pos.is_long and price >= signal.tp3)
            or (not pos.is_long and price <= signal.tp3)
        )
        if not tp3_hit:
            return

        remaining = abs(pos.remaining_units)
        logger.info(
            "TP3 hit for %s @ %.5f — closing remaining %d units (20%%)",
            pos.oanda_trade_id, price, remaining,
        )

        try:
            resp = self._client.close_trade(pos.oanda_trade_id)
            self._process_partial_close(pos, resp, remaining, "tp3", price)
            pos.status = "closed"
            self._record_closed_trade(pos, price)
            logger.info("Position %s fully closed at TP3.", pos.oanda_trade_id)
        except OandaAPIError as exc:
            logger.error("Failed TP3 close for %s: %s", pos.oanda_trade_id, exc)

    def _process_partial_close(
        self,
        pos: LivePosition,
        resp: dict,
        units_closed: int,
        reason: str,
        price: float,
    ) -> None:
        """Process an OANDA partial close response.

        Handles trade ID reassignment (OANDA creates a new trade for
        the remaining units on partial close).
        """
        fill = resp.get("orderFillTransaction", {})
        realized = float(fill.get("pl", 0))
        pos.realized_pnl += realized
        self._daily_pnl += realized
        pos.remaining_units = abs(pos.remaining_units) - units_closed

        pos.fills.append({
            "reason": reason,
            "units_closed": units_closed,
            "price": price,
            "realized_pnl": realized,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        # Handle trade ID reassignment on partial close
        # OANDA may return a new trade ID for the remaining units
        trades_reduced = fill.get("tradeReduced")
        if trades_reduced:
            new_id = str(trades_reduced.get("tradeID", pos.oanda_trade_id))
            if new_id != pos.oanda_trade_id:
                old_id = pos.oanda_trade_id
                del self._positions[old_id]
                pos.oanda_trade_id = new_id
                self._positions[new_id] = pos
                logger.info(
                    "Trade ID reassigned: %s -> %s", old_id, new_id
                )

    def sync_with_oanda(self) -> None:
        """Reconcile local state with OANDA's open trades.

        Handles externally closed trades (SL fills, manual closes)
        and ensures consistency.
        """
        try:
            oanda_trades = self._client.get_open_trades()
        except OandaAPIError as exc:
            logger.warning("Failed to sync with OANDA: %s", exc)
            return

        oanda_ids = {str(t["id"]) for t in oanda_trades}

        # Mark positions as closed if no longer on OANDA
        for trade_id, pos in list(self._positions.items()):
            if pos.status == "closed":
                continue
            if trade_id not in oanda_ids and pos.pending_order_id is None:
                logger.info(
                    "Position %s no longer open on OANDA — marking closed.",
                    trade_id,
                )
                pos.status = "closed"
                # Estimate exit at current stop (SL hit is the most common case)
                self._record_closed_trade(pos, pos.current_stop)

        # Reset daily P&L tracking at day boundary
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if self._daily_pnl_date != today:
            self._daily_pnl = 0.0
            self._daily_pnl_date = today

    def _record_closed_trade(self, pos: LivePosition, exit_price: float) -> None:
        """Compute R-multiple and record the trade for Kelly sizing."""
        signal = pos.signal
        risk = abs(signal.entry_price - signal.stop_loss)
        if risk < 1e-10:
            return
        if signal.direction == "long":
            r_multiple = (exit_price - signal.entry_price) / risk
        else:
            r_multiple = (signal.entry_price - exit_price) / risk

        if self._kelly_sizer is not None:
            self._kelly_sizer.record_trade(r_multiple, signal.setup_type)
        if self._trade_history is not None:
            self._trade_history.save_trade(
                r_multiple=r_multiple,
                setup_type=signal.setup_type,
                direction=signal.direction,
                entry_price=signal.entry_price,
                exit_price=exit_price,
            )
        logger.info(
            "Recorded trade R=%.2f for %s (%s)",
            r_multiple, pos.oanda_trade_id, signal.setup_type,
        )

    def get_summary(self) -> Dict:
        """Return a summary of all tracked positions."""
        return {
            "open": len(self.open_positions),
            "total_tracked": len(self._positions),
            "daily_pnl": self._daily_pnl,
            "positions": [
                {
                    "id": p.oanda_trade_id,
                    "direction": p.direction,
                    "status": p.status,
                    "remaining_units": p.remaining_units,
                    "realized_pnl": p.realized_pnl,
                    "fills": len(p.fills),
                }
                for p in self._positions.values()
            ],
        }
