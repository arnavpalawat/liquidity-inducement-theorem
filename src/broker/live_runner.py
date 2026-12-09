"""Main event loop for live paper trading."""

from __future__ import annotations

import logging
import signal
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import pandas as pd

from src.backtest.kelly import KellyMode, KellySizer
from src.broker.client import OandaClient, OandaAPIError
from src.broker.config import OandaConfig
from src.broker.data_feed import LiveDataFeed
from src.broker.executor import OrderExecutor
from src.broker.position_sync import LivePosition, LivePositionManager
from src.broker.trade_history import TradeHistoryStore
from src.data.loader import SessionLabeler
from src.main import _prepare_detector_df, _run_detectors, _swings_to_dicts
from src.strategy.lit_strategy import LITStrategy

logger = logging.getLogger(__name__)


class LiveRunner:
    """Main event loop for live LIT paper trading.

    Coordinates data feed polling, detector execution, strategy scanning,
    order execution, and position management.
    """

    def __init__(self, config: OandaConfig, use_kelly: bool = True) -> None:
        self._config = config
        self._client = OandaClient(config)
        self._feed = LiveDataFeed(self._client, config)
        self._labeler = SessionLabeler()

        # Kelly sizing
        self._kelly_sizer: Optional[KellySizer] = None
        self._trade_history: Optional[TradeHistoryStore] = None

        if use_kelly:
            self._kelly_sizer = KellySizer(
                mode=KellyMode.QUARTER_KELLY,
                fraction_multiplier=0.25,
                min_risk_pct=0.5,
                max_risk_pct=10.0,
                min_trades=3,
                rolling_window=50,
                use_bayesian=True,
                prior_win_rate=0.50,
                prior_strength=10.0,
            )
            self._trade_history = TradeHistoryStore()

        self._executor = OrderExecutor(self._client, config, kelly_sizer=self._kelly_sizer)
        self._position_mgr = LivePositionManager(
            self._client, config,
            kelly_sizer=self._kelly_sizer,
            trade_history=self._trade_history,
        )

        self._running = False
        self._last_sync_time = 0.0
        self._detector_results: Optional[Dict[str, Any]] = None
        self._circuit_breaker_active = False

    def run(self) -> None:
        """Start the live trading loop."""
        self._running = True
        self._install_signal_handlers()

        logger.info("=" * 60)
        logger.info("LIT Live Paper Trading — Starting")
        logger.info("=" * 60)
        logger.info("Instrument: %s", self._config.instrument)
        logger.info("LTF: %s, HTF: %s", self._config.ltf_granularity, self._config.htf_granularity)
        logger.info("Risk: %.1f%%, Max daily loss: %.1f%%", self._config.risk_pct, self._config.max_daily_loss_pct)
        logger.info("Poll interval: %.1fs", self._config.poll_interval)

        # Print account summary
        try:
            summary = self._client.get_account_summary()
            balance = float(summary.get("balance", 0))
            logger.info(
                "Account %s — Balance: %s, NAV: %s, Unrealized P&L: %s",
                summary.get("id", self._config.account_id),
                summary.get("balance", "?"),
                summary.get("NAV", "?"),
                summary.get("unrealizedPL", "?"),
            )
        except OandaAPIError as exc:
            logger.error("Failed to fetch account summary: %s", exc)
            return

        # Initialize Kelly sizing
        if self._kelly_sizer is not None:
            self._kelly_sizer.initialize(balance)
            # Replay trade history
            if self._trade_history is not None:
                past_trades = self._trade_history.load_trades()
                for t in past_trades:
                    self._kelly_sizer.record_trade(
                        t["r_multiple"], t.get("setup_type", "")
                    )
                logger.info(
                    "Kelly initialized: %d past trades replayed, risk%% = %.2f%%",
                    len(past_trades),
                    self._kelly_sizer.get_risk_pct(),
                )

        # Step 1: Fetch historical data for warm-up
        logger.info("Fetching historical data for detector warm-up...")
        ltf_bars, htf_bars = self._feed.fetch_initial()
        if ltf_bars < 100:
            logger.error("Insufficient LTF data (%d bars). Need at least 100.", ltf_bars)
            return

        # Step 2: Run initial detector pipeline
        logger.info("Running initial detector pipeline...")
        self._run_detector_pipeline()

        # Step 3: Main poll loop
        logger.info("Entering main poll loop (Ctrl+C to stop)...")
        logger.info("-" * 60)

        while self._running:
            try:
                self._poll_cycle()
                time.sleep(self._config.poll_interval)
            except KeyboardInterrupt:
                break
            except Exception as exc:
                logger.error("Error in poll cycle: %s", exc, exc_info=True)
                time.sleep(self._config.poll_interval)

        self.stop()

    def stop(self) -> None:
        """Graceful shutdown: cancel pending orders, log final state."""
        self._running = False
        logger.info("-" * 60)
        logger.info("Shutting down...")

        # Cancel pending limit orders
        try:
            pending = self._client.get_pending_orders()
            for order in pending:
                order_id = order.get("id")
                if order_id:
                    logger.info("Cancelling pending order %s", order_id)
                    try:
                        self._client.cancel_order(order_id)
                    except OandaAPIError as exc:
                        logger.warning("Failed to cancel order %s: %s", order_id, exc)
        except OandaAPIError as exc:
            logger.warning("Failed to fetch pending orders: %s", exc)

        # Log final position summary
        summary = self._position_mgr.get_summary()
        logger.info("Final position summary: %s", summary)
        logger.info("Shutdown complete.")

    def _poll_cycle(self) -> None:
        """Single iteration of the main loop."""
        # Poll for new bars
        new_ltf, new_htf = self._feed.poll()

        # If new bar arrived, re-run detectors and scan for setup
        if new_ltf > 0 or new_htf > 0:
            if new_ltf > 0:
                logger.info("New LTF bar(s): %d", new_ltf)
            if new_htf > 0:
                logger.info("New HTF bar(s): %d", new_htf)

            self._run_detector_pipeline()
            self._scan_and_execute()

        # Update positions with current price
        try:
            prices = self._client.get_current_price(self._config.instrument)
            self._position_mgr.update_all(prices["bid"], prices["ask"])
        except OandaAPIError as exc:
            logger.debug("Price fetch failed: %s", exc)

        # Periodic sync with OANDA
        now = time.time()
        if now - self._last_sync_time >= self._config.sync_interval:
            self._position_mgr.sync_with_oanda()
            self._check_circuit_breaker()
            # Update Kelly equity tracking
            if self._kelly_sizer is not None:
                try:
                    bal = self._client.get_account_balance()
                    self._kelly_sizer.update_equity(bal)
                except OandaAPIError:
                    pass
            self._last_sync_time = now

    def _run_detector_pipeline(self) -> None:
        """Run the full detector pipeline on accumulated data."""
        ltf_df = self._feed.ltf_df
        if ltf_df is None or len(ltf_df) < 100:
            return

        # Build a capitalized-column DataFrame for SessionLabeler
        labeled_df = self._to_labeled_df(ltf_df)

        # Run detectors using the imported pipeline from src.main
        det_df = ltf_df.copy()  # Already lowercase columns
        self._detector_results = _run_detectors(labeled_df, det_df)

    def _to_labeled_df(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert detector-format DataFrame to DataLoader-style for SessionLabeler."""
        labeled = df.rename(columns={
            "open": "Open",
            "high": "High",
            "low": "Low",
            "close": "Close",
            "volume": "Volume",
        })
        if "timestamp" in labeled.columns:
            labeled.index = pd.DatetimeIndex(labeled["timestamp"], name="Datetime")
        labeled = self._labeler.label(labeled)
        return labeled

    def _scan_and_execute(self) -> None:
        """Run strategy scan and execute any signal."""
        if self._circuit_breaker_active:
            logger.debug("Circuit breaker active — skipping signal scan.")
            return

        if self._detector_results is None:
            return

        ltf_df = self._feed.ltf_df
        htf_df = self._feed.htf_df
        if ltf_df is None or htf_df is None:
            return

        # Check position limits
        if self._position_mgr.open_count >= self._config.max_open_positions:
            logger.debug(
                "Max open positions reached (%d) — skipping.",
                self._config.max_open_positions,
            )
            return

        # Create strategy with pre-computed detector results
        strategy = LITStrategy(
            config=self._config.strategy_config,
            detector_results=self._detector_results,
        )

        current_bar_idx = len(ltf_df) - 1
        signal = strategy.scan_for_setup(htf_df, ltf_df, current_bar_idx)

        if signal is None:
            return

        logger.info(
            "SIGNAL: %s %s @ %.5f (SL=%.5f, TP1=%.5f, TP2=%.5f, TP3=%.5f) "
            "confidence=%d, model=%s, setup=%s",
            signal.direction.upper(),
            self._config.instrument,
            signal.entry_price,
            signal.stop_loss,
            signal.tp1,
            signal.tp2,
            signal.tp3,
            signal.confidence_score,
            signal.entry_model,
            signal.setup_type,
        )

        # Execute the signal
        trade_id = self._executor.execute_signal(signal)

        if trade_id:
            # Register position for partial TP management
            units = self._executor.calculate_units(
                self._client.get_account_balance(), signal
            )
            pos = LivePosition(
                oanda_trade_id=trade_id,
                signal=signal,
                initial_units=abs(units),
                remaining_units=abs(units),
            )
            # For limit orders (Model A/B), mark as pending
            if signal.entry_model in ("A", "B"):
                pos.pending_order_id = trade_id

            self._position_mgr.register_position(pos)

    def _check_circuit_breaker(self) -> None:
        """Check if daily loss exceeds the configured maximum."""
        try:
            balance = self._client.get_account_balance()
        except OandaAPIError:
            return

        daily_pnl = self._position_mgr.daily_pnl
        daily_loss_pct = abs(daily_pnl) / balance * 100 if balance > 0 else 0

        if daily_pnl < 0 and daily_loss_pct >= self._config.max_daily_loss_pct:
            if not self._circuit_breaker_active:
                logger.warning(
                    "CIRCUIT BREAKER ACTIVATED: Daily loss %.2f%% >= %.2f%% limit. "
                    "New signals paused.",
                    daily_loss_pct,
                    self._config.max_daily_loss_pct,
                )
                self._circuit_breaker_active = True
        else:
            if self._circuit_breaker_active:
                logger.info("Circuit breaker reset.")
            self._circuit_breaker_active = False

    def _install_signal_handlers(self) -> None:
        """Install signal handlers for graceful shutdown."""

        def _handler(signum, frame):
            logger.info("Received signal %d — stopping...", signum)
            self._running = False

        signal.signal(signal.SIGINT, _handler)
        signal.signal(signal.SIGTERM, _handler)
