"""OANDA v20 REST API client wrapper."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import requests

from src.broker.config import OandaConfig

logger = logging.getLogger(__name__)


class OandaAPIError(Exception):
    """General OANDA API error."""

    def __init__(self, status_code: int, message: str, response_body: Any = None):
        self.status_code = status_code
        self.response_body = response_body
        super().__init__(f"OANDA API {status_code}: {message}")


class OrderRejectError(OandaAPIError):
    """Order was rejected by OANDA."""

    def __init__(self, reason: str, response_body: Any = None):
        super().__init__(400, f"Order rejected: {reason}", response_body)
        self.reason = reason


class OandaClient:
    """Synchronous wrapper around the OANDA v20 REST API.

    Handles authentication, retries with exponential backoff, and
    response parsing.
    """

    _MAX_RETRIES = 3
    _BACKOFF_BASE = 1.0  # seconds

    def __init__(self, config: OandaConfig) -> None:
        self._config = config
        self._session = requests.Session()
        self._session.headers.update(config.headers)
        self._base_url = config.api_url.rstrip("/")
        self._account_id = config.account_id

    # ------------------------------------------------------------------
    # Central request handler
    # ------------------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict] = None,
        json_body: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """Execute an HTTP request with retry logic for transient errors."""
        url = f"{self._base_url}{path}"
        last_exc: Optional[Exception] = None

        for attempt in range(self._MAX_RETRIES):
            try:
                resp = self._session.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    timeout=30,
                )

                if resp.status_code < 400:
                    return resp.json()

                body = resp.json() if resp.content else {}

                # Non-retryable client errors
                if 400 <= resp.status_code < 500:
                    error_msg = body.get("errorMessage", str(body))
                    if resp.status_code == 400 and "orderRejectTransaction" in body:
                        reject = body["orderRejectTransaction"]
                        raise OrderRejectError(
                            reject.get("rejectReason", error_msg), body
                        )
                    raise OandaAPIError(resp.status_code, error_msg, body)

                # 5xx — retryable
                last_exc = OandaAPIError(resp.status_code, str(body), body)
                logger.warning(
                    "OANDA %s %s returned %d (attempt %d/%d)",
                    method, path, resp.status_code, attempt + 1, self._MAX_RETRIES,
                )

            except (requests.ConnectionError, requests.Timeout) as exc:
                last_exc = exc
                logger.warning(
                    "Network error on %s %s (attempt %d/%d): %s",
                    method, path, attempt + 1, self._MAX_RETRIES, exc,
                )

            # Exponential backoff before retry
            if attempt < self._MAX_RETRIES - 1:
                sleep_time = self._BACKOFF_BASE * (2 ** attempt)
                time.sleep(sleep_time)

        raise last_exc  # type: ignore[misc]

    # ------------------------------------------------------------------
    # Account endpoints
    # ------------------------------------------------------------------

    def get_account_summary(self) -> Dict[str, Any]:
        """Fetch account summary (balance, NAV, unrealized P&L, etc.)."""
        data = self._request("GET", f"/v3/accounts/{self._account_id}/summary")
        return data.get("account", data)

    def get_account_balance(self) -> float:
        """Return the current account balance."""
        summary = self.get_account_summary()
        return float(summary["balance"])

    # ------------------------------------------------------------------
    # Pricing / candles
    # ------------------------------------------------------------------

    def get_candles(
        self,
        instrument: str,
        granularity: str,
        count: Optional[int] = None,
        from_time: Optional[str] = None,
        to_time: Optional[str] = None,
        price: str = "M",
    ) -> List[Dict[str, Any]]:
        """Fetch candlestick data.

        Parameters
        ----------
        instrument : str
            OANDA instrument name (e.g. 'EUR_USD').
        granularity : str
            Candle granularity (e.g. 'M5', 'H1').
        count : int, optional
            Number of candles to return (max 5000).
        from_time : str, optional
            RFC3339 start time.
        to_time : str, optional
            RFC3339 end time.
        price : str
            Price component: 'M' (mid), 'B' (bid), 'A' (ask), or combination.

        Returns
        -------
        list[dict]
            Raw OANDA candle dicts with 'time', 'volume', 'mid'/'bid'/'ask' keys.
        """
        params: Dict[str, Any] = {
            "granularity": granularity,
            "price": price,
        }
        if count is not None:
            params["count"] = min(count, 5000)
        if from_time is not None:
            params["from"] = from_time
        if to_time is not None:
            params["to"] = to_time

        data = self._request(
            "GET",
            f"/v3/instruments/{instrument}/candles",
            params=params,
        )
        return data.get("candles", [])

    def get_current_price(self, instrument: str) -> Dict[str, float]:
        """Get current bid/ask prices.

        Returns
        -------
        dict
            Keys: 'bid', 'ask', 'mid'.
        """
        data = self._request(
            "GET",
            f"/v3/accounts/{self._account_id}/pricing",
            params={"instruments": instrument},
        )
        prices = data.get("prices", [{}])[0]
        bid = float(prices["bids"][0]["price"])
        ask = float(prices["asks"][0]["price"])
        return {"bid": bid, "ask": ask, "mid": (bid + ask) / 2}

    # ------------------------------------------------------------------
    # Order endpoints
    # ------------------------------------------------------------------

    def place_market_order(
        self,
        instrument: str,
        units: int,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Place a market order.

        Parameters
        ----------
        units : int
            Positive for long, negative for short.
        """
        order: Dict[str, Any] = {
            "type": "MARKET",
            "instrument": instrument,
            "units": str(units),
            "timeInForce": "FOK",
        }
        if stop_loss is not None:
            order["stopLossOnFill"] = {"price": f"{stop_loss:.5f}"}
        if take_profit is not None:
            order["takeProfitOnFill"] = {"price": f"{take_profit:.5f}"}

        data = self._request(
            "POST",
            f"/v3/accounts/{self._account_id}/orders",
            json_body={"order": order},
        )
        return data

    def place_limit_order(
        self,
        instrument: str,
        units: int,
        price: float,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        time_in_force: str = "GTC",
    ) -> Dict[str, Any]:
        """Place a limit order."""
        order: Dict[str, Any] = {
            "type": "LIMIT",
            "instrument": instrument,
            "units": str(units),
            "price": f"{price:.5f}",
            "timeInForce": time_in_force,
        }
        if stop_loss is not None:
            order["stopLossOnFill"] = {"price": f"{stop_loss:.5f}"}
        if take_profit is not None:
            order["takeProfitOnFill"] = {"price": f"{take_profit:.5f}"}

        data = self._request(
            "POST",
            f"/v3/accounts/{self._account_id}/orders",
            json_body={"order": order},
        )
        return data

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        """Cancel a pending order."""
        return self._request(
            "PUT",
            f"/v3/accounts/{self._account_id}/orders/{order_id}/cancel",
        )

    # ------------------------------------------------------------------
    # Trade management
    # ------------------------------------------------------------------

    def get_open_trades(self) -> List[Dict[str, Any]]:
        """List all open trades on the account."""
        data = self._request(
            "GET",
            f"/v3/accounts/{self._account_id}/openTrades",
        )
        return data.get("trades", [])

    def close_trade(
        self, trade_id: str, units: Optional[int] = None
    ) -> Dict[str, Any]:
        """Close a trade (fully or partially).

        Parameters
        ----------
        trade_id : str
            OANDA trade ID.
        units : int, optional
            Number of units to close. If None, closes entire trade.
            Must match the sign of the original trade (positive for long,
            but OANDA expects the string "ALL" or a positive number for
            the units to close).

        Returns
        -------
        dict
            Response containing orderFillTransaction with realized P&L,
            and potentially a new trade ID for the remaining units.
        """
        body: Dict[str, str] = {}
        if units is not None:
            body["units"] = str(abs(units))
        else:
            body["units"] = "ALL"

        return self._request(
            "PUT",
            f"/v3/accounts/{self._account_id}/trades/{trade_id}/close",
            json_body=body,
        )

    def modify_trade(
        self,
        trade_id: str,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        trailing_stop_distance: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Modify SL/TP on an open trade."""
        body: Dict[str, Any] = {}
        if stop_loss is not None:
            body["stopLoss"] = {"price": f"{stop_loss:.5f}"}
        if take_profit is not None:
            body["takeProfit"] = {"price": f"{take_profit:.5f}"}
        if trailing_stop_distance is not None:
            body["trailingStopLoss"] = {"distance": f"{trailing_stop_distance:.5f}"}

        return self._request(
            "PUT",
            f"/v3/accounts/{self._account_id}/trades/{trade_id}/orders",
            json_body=body,
        )

    def get_pending_orders(self) -> List[Dict[str, Any]]:
        """List all pending orders."""
        data = self._request(
            "GET",
            f"/v3/accounts/{self._account_id}/pendingOrders",
        )
        return data.get("orders", [])
