"""Order execution: converts TradeSignal to OANDA orders."""

from __future__ import annotations

import logging
from typing import Optional

from src.backtest.kelly import KellySizer
from src.broker.client import OandaClient, OandaAPIError, OrderRejectError
from src.broker.config import OandaConfig
from src.strategy.lit_strategy import TradeSignal

logger = logging.getLogger(__name__)


class OrderExecutor:
    """Translates TradeSignal objects into OANDA API order calls.

    Handles position sizing (risk-based unit calculation) and order type
    selection based on entry model (A/B → Limit, C → Market).
    """

    def __init__(
        self,
        client: OandaClient,
        config: OandaConfig,
        kelly_sizer: Optional[KellySizer] = None,
    ) -> None:
        self._client = client
        self._config = config
        self._kelly_sizer = kelly_sizer

    def calculate_units(self, balance: float, signal: TradeSignal) -> int:
        """Calculate position size in units based on risk parameters.

        Uses: units = (balance * risk_pct/100) / |entry - SL|

        OANDA uses raw units (not lots). 1 standard lot = 100,000 units.

        Returns
        -------
        int
            Number of units (positive for long, negative for short).
        """
        if self._kelly_sizer is not None:
            risk_pct = self._kelly_sizer.get_risk_pct(signal.setup_type)
            logger.info("Kelly risk%%: %.2f%%", risk_pct)
        else:
            risk_pct = self._config.risk_pct
        risk_amount = balance * (risk_pct / 100.0)
        risk_per_unit = abs(signal.entry_price - signal.stop_loss)

        if risk_per_unit < self._config.pip_size:
            logger.warning(
                "Risk per unit (%.6f) is less than pip size — skipping.",
                risk_per_unit,
            )
            return 0

        units = int(risk_amount / risk_per_unit)

        # Clamp to reasonable bounds
        units = max(1, min(units, 10_000_000))

        if signal.direction == "short":
            units = -units

        return units

    def execute_signal(self, signal: TradeSignal) -> Optional[str]:
        """Execute a TradeSignal by placing the appropriate order on OANDA.

        Parameters
        ----------
        signal : TradeSignal
            The trade signal to execute.

        Returns
        -------
        str or None
            OANDA trade ID on successful fill, None on rejection/failure.
        """
        try:
            balance = self._client.get_account_balance()
        except OandaAPIError as exc:
            logger.error("Failed to fetch balance: %s", exc)
            return None

        units = self.calculate_units(balance, signal)
        if units == 0:
            logger.warning("Calculated 0 units for signal — skipping.")
            return None

        instrument = self._config.instrument

        logger.info(
            "Executing %s %s: %d units @ %.5f, SL=%.5f, TP1=%.5f (model %s)",
            signal.direction,
            instrument,
            units,
            signal.entry_price,
            signal.stop_loss,
            signal.tp1,
            signal.entry_model,
        )

        try:
            if signal.entry_model in ("A", "B"):
                # Limit order at the entry zone
                resp = self._client.place_limit_order(
                    instrument=instrument,
                    units=units,
                    price=signal.entry_price,
                    stop_loss=signal.stop_loss,
                    take_profit=signal.tp1,
                )
            else:
                # Model C: market order
                resp = self._client.place_market_order(
                    instrument=instrument,
                    units=units,
                    stop_loss=signal.stop_loss,
                    take_profit=signal.tp1,
                )

            # Extract trade ID from response
            trade_id = self._extract_trade_id(resp, signal.entry_model)

            if trade_id:
                logger.info("Order filled/placed — trade ID: %s", trade_id)
            else:
                logger.warning("Order placed but no trade ID in response.")

            return trade_id

        except OrderRejectError as exc:
            logger.warning("Order rejected: %s", exc.reason)
            return None
        except OandaAPIError as exc:
            logger.error("Order failed: %s", exc)
            return None

    def _extract_trade_id(self, resp: dict, entry_model: str) -> Optional[str]:
        """Extract the trade or order ID from an OANDA order response."""
        # Market orders: look for orderFillTransaction
        fill = resp.get("orderFillTransaction")
        if fill:
            # Trade IDs are in tradeOpened or tradesClosed
            opened = fill.get("tradeOpened")
            if opened:
                return str(opened["tradeID"])
            # Might have been filled and reduced an existing trade
            trades_opened = fill.get("tradesOpened", [])
            if trades_opened:
                return str(trades_opened[0]["tradeID"])

        # Limit orders: look for orderCreateTransaction
        create = resp.get("orderCreateTransaction")
        if create:
            return str(create.get("id", ""))

        return None
