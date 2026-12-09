"""
Bar-by-bar backtesting execution engine for the LIT (Liquidity Inducement
Theorem) trading strategy.

Provides:
    - CostModel: spread, slippage, commission, and pip-size configuration
    - BacktestResult: aggregated performance metrics, equity curve, trade list
    - BacktestEngine: core bar-by-bar simulator with zero lookahead bias
    - WalkForwardEngine: rolling walk-forward analysis with per-fold results

Design principles:
    - Zero lookahead: every decision uses only data available up to the
      current bar (inclusive).
    - Conservative ambiguity resolution: when SL and TP could both be hit on
      the same bar, the worse outcome (SL) is assumed.
    - Realistic cost modelling: spread + slippage applied at entry and exit.
    - 50/30/20 partial take-profit scheme aligned with PositionManager.

Dependencies: numpy, pandas, dataclasses (stdlib).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.backtest.kelly import KellyMetrics, KellyMode, KellySizer

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# CostModel
# ---------------------------------------------------------------------------

@dataclass
class CostModel:
    """Transaction-cost configuration.

    Attributes
    ----------
    spread_pips : float
        Bid-ask spread in pips (applied at entry).
    commission_per_lot : float
        Round-trip commission per standard lot in account currency.
    slippage_pips : float
        Average slippage in pips (applied at entry and exit).
    pip_size : float
        Value of one pip in price terms (default 0.0001 for major FX pairs).
    """

    spread_pips: float = 1.0
    commission_per_lot: float = 7.0
    slippage_pips: float = 0.5
    pip_size: float = 0.0001

    def total_entry_cost_pips(self) -> float:
        """Return total adverse pip adjustment at entry (spread + slippage)."""
        return self.spread_pips + self.slippage_pips

    def total_exit_cost_pips(self) -> float:
        """Return total adverse pip adjustment at exit (slippage only)."""
        return self.slippage_pips

    def entry_cost_price(self) -> float:
        """Entry cost converted to price units."""
        return self.total_entry_cost_pips() * self.pip_size

    def exit_cost_price(self) -> float:
        """Exit cost converted to price units."""
        return self.total_exit_cost_pips() * self.pip_size


# ---------------------------------------------------------------------------
# BacktestResult
# ---------------------------------------------------------------------------

@dataclass
class BacktestResult:
    """Comprehensive result container for a single backtest run.

    All derived metrics are populated at construction time by
    :meth:`BacktestEngine._compute_metrics`.
    """

    strategy_name: str = ""
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown_pct: float = 0.0
    expectancy_r: float = 0.0
    avg_win_r: float = 0.0
    avg_loss_r: float = 0.0
    equity_curve: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    trades: List[Dict[str, Any]] = field(default_factory=list)
    status: str = "OK"

    # Extended metrics (optional)
    initial_balance: float = 0.0
    final_balance: float = 0.0
    breakeven: int = 0
    max_drawdown_duration: int = 0
    longest_win_streak: int = 0
    longest_loss_streak: int = 0
    avg_trade_duration: float = 0.0

    # Kelly Criterion metrics
    kelly_metrics: Optional[KellyMetrics] = None

    def as_dict(self) -> Dict[str, Any]:
        """Serialize the result to a plain dictionary (compatible with main.py)."""
        return {
            "strategy_name": self.strategy_name,
            "total_trades": self.total_trades,
            "wins": self.wins,
            "losses": self.losses,
            "win_rate": self.win_rate,
            "profit_factor": self.profit_factor,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "max_drawdown_pct": self.max_drawdown_pct,
            "expectancy_r": self.expectancy_r,
            "avg_win_r": self.avg_win_r,
            "avg_loss_r": self.avg_loss_r,
            "equity_curve": self.equity_curve,
            "trades": self.trades,
            "status": self.status,
        }

    def summary(self) -> str:
        """Return a formatted multi-line summary of key metrics."""
        lines = [
            "=" * 60,
            "  BACKTEST RESULTS SUMMARY",
            "=" * 60,
            f"  Strategy:             {self.strategy_name}",
            f"  Status:               {self.status}",
            f"  Initial Balance:      ${self.initial_balance:>12,.2f}",
            f"  Final Balance:        ${self.final_balance:>12,.2f}",
            "-" * 60,
            f"  Total Trades:         {self.total_trades:>8d}",
            f"  Wins:                 {self.wins:>8d}",
            f"  Losses:               {self.losses:>8d}",
            f"  Win Rate:             {self.win_rate * 100:>7.1f}%",
            "-" * 60,
            f"  Avg Win (R):          {self.avg_win_r:>8.2f}",
            f"  Avg Loss (R):         {self.avg_loss_r:>8.2f}",
            f"  Profit Factor:        {self.profit_factor:>8.2f}",
            f"  Expectancy (R):       {self.expectancy_r:>8.2f}",
            "-" * 60,
            f"  Sharpe Ratio:         {self.sharpe_ratio:>8.2f}",
            f"  Sortino Ratio:        {self.sortino_ratio:>8.2f}",
            f"  Max Drawdown:         {self.max_drawdown_pct * 100:>7.2f}%",
        ]
        if self.kelly_metrics is not None:
            km = self.kelly_metrics
            lines += [
                "-" * 60,
                f"  Kelly Mode:           {km.mode:>8s}",
                f"  Kelly Fraction (mul): {km.fraction_multiplier:>8.2f}",
                f"  Mean Kelly f*:        {km.mean_kelly_fraction:>8.4f}",
                f"  Mean Risk %:          {km.mean_effective_risk_pct:>7.2f}%",
                f"  Neg-Edge Trades:      {km.times_kelly_was_negative:>8d}",
            ]
        lines += [
            "=" * 60,
        ]
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Internal position tracker
# ---------------------------------------------------------------------------

@dataclass
class _Position:
    """Engine-internal position state for the 50/30/20 partial TP scheme."""

    trade_id: str
    direction: str              # 'long' or 'short'
    entry_price: float          # fill price (after costs)
    raw_entry_price: float      # signal entry price (before costs)
    stop_loss: float            # current SL (may trail)
    initial_stop: float         # original SL (never changes)
    tp1: float
    tp2: float
    tp3: float
    lot_size: float
    remaining_lots: float
    risk_pct_used: float        # actual % of balance risked
    status: str = "open"        # open | partial_tp1 | partial_tp2 | closed
    realized_pnl: float = 0.0
    realized_r: float = 0.0
    entry_bar_idx: int = 0
    entry_timestamp: Any = None
    close_timestamp: Any = None
    signal_data: Dict[str, Any] = field(default_factory=dict)
    fills: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def risk_per_unit(self) -> float:
        """Absolute price risk from raw entry to initial stop."""
        return abs(self.raw_entry_price - self.initial_stop)

    @property
    def risk_pips(self) -> float:
        """Risk in pips (requires pip_size stored in signal_data)."""
        pip_size = self.signal_data.get("pip_size", 0.0001)
        return self.risk_per_unit / pip_size if pip_size > 0 else 0.0

    @property
    def is_open(self) -> bool:
        return self.status != "closed"


# ---------------------------------------------------------------------------
# BacktestEngine
# ---------------------------------------------------------------------------

class BacktestEngine:
    """Bar-by-bar backtesting engine with zero lookahead bias.

    Supports two strategy interface styles:

    1. **LIT strategy** -- ``strategy.scan_for_setup(htf_df, ltf_df, current_bar_idx)``
       Requires ``detector_results`` to be passed into :meth:`run`.
    2. **Benchmark strategy** -- ``strategy.scan_for_setup(df, current_bar_idx, ...)``
       Simpler interface used by :mod:`src.strategy.benchmarks`.

    The engine detects which interface a strategy exposes by inspecting the
    class name (heuristic: contains 'LIT') and falls through gracefully.

    Parameters
    ----------
    initial_balance : float
        Starting account balance in account currency (default 10 000).
    cost_model : CostModel
        Transaction cost assumptions (default CostModel()).
    risk_pct : float
        Risk per trade as a percentage of current equity (default 1.0 = 1%).
        Ignored when ``kelly_sizer`` is provided.
    kelly_sizer : KellySizer, optional
        Dynamic Kelly Criterion position sizer. When provided, overrides
        ``risk_pct`` with an adaptive Kelly-derived risk percentage that
        updates after each closed trade.
    """

    def __init__(
        self,
        initial_balance: float = 10_000.0,
        cost_model: Optional[CostModel] = None,
        risk_pct: float = 1.0,
        kelly_sizer: Optional[KellySizer] = None,
    ) -> None:
        self.initial_balance = initial_balance
        self.cost_model = cost_model if cost_model is not None else CostModel()
        self.risk_pct = risk_pct
        self.kelly_sizer = kelly_sizer

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(
        self,
        df: pd.DataFrame,
        strategy: Any,
        detector_results: Optional[Dict[str, Any]] = None,
    ) -> BacktestResult:
        """Execute a full bar-by-bar backtest.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV DataFrame with columns ``timestamp``, ``open``, ``high``,
            ``low``, ``close``, ``volume``.  Used as the LTF DataFrame for
            the LIT strategy and as the sole DataFrame for benchmarks.
        strategy : object
            A strategy object that exposes a ``scan_for_setup`` method.
        detector_results : dict, optional
            Pre-computed detector outputs (swings, liquidity pools, etc.).
            Required only for the LIT strategy; also used by NaiveSweep and
            TraditionalSR benchmarks that need a ``swings`` DataFrame.

        Returns
        -------
        BacktestResult
        """
        strategy_name = getattr(strategy, "name", strategy.__class__.__name__)

        # Normalise column names
        df = self._normalize_columns(df)
        n_bars = len(df)

        if n_bars < 2:
            return BacktestResult(
                strategy_name=strategy_name,
                status="INSUFFICIENT_DATA",
                initial_balance=self.initial_balance,
                final_balance=self.initial_balance,
            )

        # Determine strategy type
        is_lit = self._is_lit_strategy(strategy)

        # State
        balance = self.initial_balance
        equity_values: List[float] = []
        equity_timestamps: List[Any] = []
        open_positions: List[_Position] = []
        closed_trades: List[Dict[str, Any]] = []
        trade_counter = 0

        # Initialize Kelly sizer if provided
        if self.kelly_sizer is not None:
            self.kelly_sizer.initialize(self.initial_balance)

        # HTF DataFrame: default to df itself (strategies that need a
        # separate HTF feed should receive it via detector_results or
        # a custom wrapper).
        htf_df = df

        # Pre-extract arrays for speed
        timestamps = df["timestamp"].values
        opens = df["open"].values.astype(np.float64)
        highs = df["high"].values.astype(np.float64)
        lows = df["low"].values.astype(np.float64)
        closes = df["close"].values.astype(np.float64)

        # Limit order book: signals create limit orders valid for N bars.
        # Each entry is (signal, expiry_bar_idx).
        pending_orders: List[tuple] = []
        max_pending_bars = 5  # limit order validity window
        fill_rng = np.random.default_rng(seed=42)  # deterministic 1m fill sim

        logger.info(
            "BacktestEngine.run  |  strategy=%s  bars=%d  is_lit=%s",
            strategy_name, n_bars, is_lit,
        )

        for bar_idx in range(n_bars):
            current_bar = df.iloc[bar_idx]
            bar_ts = pd.Timestamp(timestamps[bar_idx])
            bar_open = float(opens[bar_idx])
            bar_high = float(highs[bar_idx])
            bar_low = float(lows[bar_idx])
            bar_close = float(closes[bar_idx])

            # ===========================================================
            # 1) Check pending limit orders for fill
            # ===========================================================
            remaining_orders: List[tuple] = []
            for sig, expiry in pending_orders:
                if bar_idx > expiry:
                    continue  # expired, discard

                limit_price = float(sig.entry_price)
                stop_loss_p = float(sig.stop_loss)

                # Check if this bar's range reaches the limit price
                # Also reject if the bar breaches the SL (SL hit before entry)
                filled = False
                if sig.direction == "long" and bar_low <= limit_price:
                    # For longs: if bar also breaches SL (bar_low < SL),
                    # price likely hit SL before or at entry — reject fill
                    if bar_low >= stop_loss_p:
                        filled = True
                elif sig.direction == "short" and bar_high >= limit_price:
                    # For shorts: if bar also breaches SL (bar_high > SL),
                    # price likely hit SL before or at entry — reject fill
                    if bar_high <= stop_loss_p:
                        filled = True

                if not filled:
                    remaining_orders.append((sig, expiry))
                    continue

                # --- Fill with 1m entry refinement ---
                refined = self._refined_limit_fill(
                    sig.direction, limit_price, stop_loss_p,
                    bar_high, bar_low, fill_rng,
                )
                fill_base = refined if refined is not None else limit_price
                risk_per_unit_p = abs(fill_base - stop_loss_p)

                valid = (risk_per_unit_p > 0
                         and balance > 0
                         and not (sig.direction == "long" and stop_loss_p >= fill_base)
                         and not (sig.direction == "short" and stop_loss_p <= fill_base))
                if valid:
                    if self.kelly_sizer is not None:
                        self.kelly_sizer.update_equity(balance)
                        if self.kelly_sizer.should_halt():
                            valid = False
                        else:
                            current_risk_pct = self.kelly_sizer.get_risk_pct(
                                getattr(sig, "setup_type", ""))
                    else:
                        current_risk_pct = self.risk_pct

                if valid:
                    risk_amount = balance * (current_risk_pct / 100.0)
                    pip_size = self.cost_model.pip_size
                    risk_pips = risk_per_unit_p / pip_size if pip_size > 0 else risk_per_unit_p
                    pip_value_per_lot = pip_size * 100_000
                    lot_size = risk_amount / (risk_pips * pip_value_per_lot) if (risk_pips * pip_value_per_lot) > 0 else 0.0

                    if lot_size > 0:
                        cost_adj = self.cost_model.entry_cost_price()
                        if sig.direction == "long":
                            fill_price = fill_base + cost_adj
                        else:
                            fill_price = fill_base - cost_adj

                        # Recalculate TPs from actual fill price & SL
                        risk = abs(fill_price - stop_loss_p)
                        if sig.direction == "long":
                            tp1 = fill_price + 2.0 * risk
                            tp2 = fill_price + 3.0 * risk
                            tp3 = fill_price + 5.0 * risk
                        else:
                            tp1 = fill_price - 2.0 * risk
                            tp2 = fill_price - 3.0 * risk
                            tp3 = fill_price - 5.0 * risk

                        commission = self.cost_model.commission_per_lot * lot_size
                        balance -= commission
                        trade_counter += 1

                        pos = _Position(
                            trade_id=str(uuid.uuid4())[:8],
                            direction=sig.direction,
                            entry_price=fill_price,
                            raw_entry_price=fill_base,
                            stop_loss=stop_loss_p,
                            initial_stop=stop_loss_p,
                            tp1=tp1,
                            tp2=tp2,
                            tp3=tp3,
                            lot_size=lot_size,
                            remaining_lots=lot_size,
                            risk_pct_used=current_risk_pct,
                            entry_bar_idx=bar_idx,
                            entry_timestamp=bar_ts,
                            signal_data={
                                "setup_type": getattr(sig, "setup_type", ""),
                                "entry_model": getattr(sig, "entry_model", ""),
                                "confidence_score": getattr(sig, "confidence_score", 0),
                                "htf_bias": getattr(sig, "htf_bias", ""),
                                "risk_reward": getattr(sig, "risk_reward", 0.0),
                                "pip_size": self.cost_model.pip_size,
                            },
                        )
                        open_positions.append(pos)
                # Whether filled or invalid, don't re-add to remaining
            pending_orders = remaining_orders

            # ===========================================================
            # 2) Update open positions -- check SL / TP hits
            # ===========================================================
            still_open: List[_Position] = []
            for pos in open_positions:
                self._update_position(pos, bar_high, bar_low, bar_close, bar_ts)
                if not pos.is_open:
                    balance += pos.realized_pnl
                    trade_rec = self._position_to_trade_record(pos)
                    closed_trades.append(trade_rec)
                    # Feed result to Kelly sizer for adaptive sizing
                    if self.kelly_sizer is not None:
                        self.kelly_sizer.record_trade(
                            r_multiple=pos.realized_r,
                            setup_type=pos.signal_data.get("setup_type", ""),
                        )
                        self.kelly_sizer.update_equity(balance)
                else:
                    still_open.append(pos)
            open_positions = still_open

            # ===========================================================
            # 3) Record equity (balance + mark-to-market open positions)
            # ===========================================================
            unrealized = self._calc_unrealized(open_positions, bar_close)
            equity_values.append(balance + unrealized)
            equity_timestamps.append(bar_ts)

            # ===========================================================
            # 4) Scan for new setup -- create limit order for future fill
            # ===========================================================
            signal = self._call_strategy(
                strategy, df, bar_idx, htf_df, detector_results, is_lit,
            )

            if signal is not None:
                # Place limit order valid for the next max_pending_bars bars
                # (cannot fill on the signal bar itself — that would be same-bar entry)
                pending_orders.append((signal, bar_idx + max_pending_bars))

        # ===========================================================
        # Close any remaining open positions at last bar's close
        # ===========================================================
        if open_positions:
            last_ts = pd.Timestamp(timestamps[-1])
            last_close = float(closes[-1])
            for pos in open_positions:
                self._close_at_price(pos, last_close, last_ts, "end_of_data")
                balance += pos.realized_pnl
                closed_trades.append(self._position_to_trade_record(pos))
                if self.kelly_sizer is not None:
                    self.kelly_sizer.record_trade(
                        r_multiple=pos.realized_r,
                        setup_type=pos.signal_data.get("setup_type", ""),
                    )

        # Collect Kelly metrics
        kelly_metrics = None
        if self.kelly_sizer is not None:
            kelly_metrics = self.kelly_sizer.get_kelly_metrics()

        # Build equity series
        equity_series = pd.Series(
            data=equity_values,
            index=pd.DatetimeIndex(equity_timestamps),
            name="equity",
        )

        result = self._compute_metrics(
            strategy_name=strategy_name,
            closed_trades=closed_trades,
            equity_curve=equity_series,
            initial_balance=self.initial_balance,
            final_balance=balance,
        )
        result.kelly_metrics = kelly_metrics
        return result

    # ------------------------------------------------------------------
    # Strategy dispatch
    # ------------------------------------------------------------------

    @staticmethod
    def _is_lit_strategy(strategy: Any) -> bool:
        """Heuristic: class name containing 'LIT' indicates the full strategy."""
        cls_name = strategy.__class__.__name__
        return "LIT" in cls_name.upper()

    def _call_strategy(
        self,
        strategy: Any,
        df: pd.DataFrame,
        bar_idx: int,
        htf_df: pd.DataFrame,
        detector_results: Optional[Dict[str, Any]],
        is_lit: bool,
    ) -> Any:
        """Call the strategy's scan_for_setup with the correct arguments.

        Returns a signal object (with direction, entry_price, stop_loss,
        tp1, tp2, tp3 attributes) or ``None``.
        """
        try:
            if is_lit:
                # LIT strategy: scan_for_setup(htf_df, ltf_df, current_bar_idx)
                return strategy.scan_for_setup(
                    htf_df=htf_df,
                    ltf_df=df,
                    current_bar_idx=bar_idx,
                )
            else:
                # Benchmark strategies have varied signatures.
                # Try (df, current_bar_idx) first, then with swings kwarg.
                try:
                    return strategy.scan_for_setup(df, current_bar_idx=bar_idx)
                except TypeError:
                    pass

                try:
                    return strategy.scan_for_setup(df, bar_idx)
                except TypeError:
                    pass

                # NaiveSweep / TraditionalSR need a swings DataFrame
                if detector_results and "swings" in detector_results:
                    swings = detector_results["swings"]
                    try:
                        return strategy.scan_for_setup(
                            df, swings, current_bar_idx=bar_idx,
                        )
                    except TypeError:
                        return strategy.scan_for_setup(df, swings, bar_idx)

                return None
        except Exception as exc:  # noqa: BLE001
            logger.debug("Strategy scan error at bar %d: %s", bar_idx, exc)
            return None

    # ------------------------------------------------------------------
    # Position management (50/30/20 partial TP scheme)
    # ------------------------------------------------------------------

    def _update_position(
        self,
        pos: _Position,
        bar_high: float,
        bar_low: float,
        bar_close: float,
        bar_ts: Any,
    ) -> None:
        """Apply SL/TP checks and partial-close logic to *pos*.

        TP structure (from PositionManager):
            - TP1 hit: close 50 % of original, move SL to breakeven.
            - TP2 hit: close 30 % of original, trail SL to TP1 level.
            - TP3 hit: close remaining 20 %.
            - SL hit at any stage: close whatever remains.

        Ambiguity rule: when SL and a TP could both be touched on the same
        bar, the SL is assumed to have been hit first (conservative).
        """
        if not pos.is_open:
            return

        direction = pos.direction
        is_long = direction == "long"
        exit_cost = self.cost_model.exit_cost_price()

        # --- Check stop-loss ---
        sl_hit = (bar_low <= pos.stop_loss) if is_long else (bar_high >= pos.stop_loss)

        # --- Check relevant TP ---
        tp_hit = False
        tp_level = None
        tp_label = ""

        if pos.status == "open":
            tp_hit = (bar_high >= pos.tp1) if is_long else (bar_low <= pos.tp1)
            if tp_hit:
                tp_level = pos.tp1
                tp_label = "tp1"
        elif pos.status == "partial_tp1":
            tp_hit = (bar_high >= pos.tp2) if is_long else (bar_low <= pos.tp2)
            if tp_hit:
                tp_level = pos.tp2
                tp_label = "tp2"
        elif pos.status == "partial_tp2":
            tp_hit = (bar_high >= pos.tp3) if is_long else (bar_low <= pos.tp3)
            if tp_hit:
                tp_level = pos.tp3
                tp_label = "tp3"

        # --- Ambiguity resolution ---
        if sl_hit and tp_hit and tp_level is not None:
            # Conservative: assume SL hit first (worse outcome)
            tp_hit = False

        # --- Process SL ---
        if sl_hit:
            sl_price = pos.stop_loss
            if is_long:
                sl_price -= exit_cost
            else:
                sl_price += exit_cost
            self._close_at_price(pos, sl_price, bar_ts, "stop_loss")
            return

        # --- Process TP ---
        if not tp_hit or tp_level is None:
            return

        if tp_label == "tp1":
            # Close 50 % of original position at TP1
            close_lots = pos.lot_size * 0.50
            tp_price = tp_level - exit_cost if is_long else tp_level + exit_cost
            self._partial_close(pos, close_lots, tp_price, bar_ts, "tp1")
            # Move SL to breakeven (fill price)
            pos.stop_loss = pos.entry_price
            pos.status = "partial_tp1"
            # Only one TP per bar — TP2/TP3 must wait for subsequent bars

        elif tp_label == "tp2":
            # Close 30 % of original position at TP2
            close_lots = min(pos.lot_size * 0.30, pos.remaining_lots)
            tp_price = tp_level - exit_cost if is_long else tp_level + exit_cost
            self._partial_close(pos, close_lots, tp_price, bar_ts, "tp2")
            # Trail SL to TP1 level
            pos.stop_loss = pos.tp1
            pos.status = "partial_tp2"
            # Only one TP per bar — TP3 must wait for a subsequent bar

        elif tp_label == "tp3":
            # Close remaining 20 % at TP3
            tp_price = tp_level - exit_cost if is_long else tp_level + exit_cost
            self._close_at_price(pos, tp_price, bar_ts, "tp3")

    # ------------------------------------------------------------------
    # Partial close helpers
    # ------------------------------------------------------------------

    def _partial_close(
        self,
        pos: _Position,
        lots: float,
        price: float,
        timestamp: Any,
        reason: str,
    ) -> None:
        """Close a portion of the position and record the fill."""
        lots = min(lots, pos.remaining_lots)
        if lots <= 0:
            return

        risk_per_unit = pos.risk_per_unit
        if pos.direction == "long":
            pnl_per_unit = price - pos.entry_price
        else:
            pnl_per_unit = pos.entry_price - price

        r_multiple = pnl_per_unit / risk_per_unit if risk_per_unit > 0 else 0.0
        # PnL in account currency: pips * pip_value_per_lot * lots
        pip_value_per_lot = self.cost_model.pip_size * 100_000  # e.g. $10/lot for 0.0001
        realized = pnl_per_unit / self.cost_model.pip_size * pip_value_per_lot * lots if self.cost_model.pip_size > 0 else pnl_per_unit * lots

        pos.fills.append({
            "timestamp": timestamp,
            "price": price,
            "lots": lots,
            "reason": reason,
            "pnl": realized,
            "r_multiple": r_multiple,
        })

        pos.realized_pnl += realized
        # Weight the R-multiple by the fraction of position closed
        pos.realized_r += r_multiple * (lots / pos.lot_size)
        pos.remaining_lots -= lots

        if pos.remaining_lots <= 1e-10:
            pos.remaining_lots = 0.0
            pos.status = "closed"
            pos.close_timestamp = timestamp

    def _close_at_price(
        self,
        pos: _Position,
        price: float,
        timestamp: Any,
        reason: str,
    ) -> None:
        """Close whatever lots remain in the position."""
        self._partial_close(pos, pos.remaining_lots, price, timestamp, reason)
        pos.status = "closed"
        pos.close_timestamp = timestamp

    # ------------------------------------------------------------------
    # Unrealized P&L
    # ------------------------------------------------------------------

    def _calc_unrealized(self, positions: List[_Position], bar_close: float) -> float:
        """Sum unrealized P&L across all open positions at the bar's close."""
        total = 0.0
        pip_size = self.cost_model.pip_size
        lot_unit = 100_000  # standard FX lot
        for pos in positions:
            if pos.direction == "long":
                price_diff = bar_close - pos.entry_price
            else:
                price_diff = pos.entry_price - bar_close
            # Convert price diff to USD P&L (same formula as realized)
            total += (price_diff / pip_size) * (pip_size * lot_unit) * pos.remaining_lots
        return total

    @staticmethod
    def _refined_limit_fill(
        direction: str,
        limit_price: float,
        stop_loss: float,
        bar_high: float,
        bar_low: float,
        rng: np.random.Generator,
    ) -> Optional[float]:
        """Simulate 1m entry refinement within an OB/FVG zone.

        Instead of filling at the zone midpoint (limit_price), model realistic
        intra-bar price action to find a better fill deeper in the zone.
        The fill is always within the bar's actual OHLC range AND within the
        entry zone, so no information is fabricated.

        Returns the refined fill price, or None if no valid fill is possible.
        """
        if direction == "long":
            if bar_low > limit_price:
                return None  # bar didn't reach zone
            # Zone runs from SL (bottom) up to limit_price (top)
            # Best case: fill near SL; worst case: fill at limit_price
            reachable_low = max(bar_low, stop_loss)
            reachable_high = limit_price
            if reachable_low > reachable_high:
                return None
            # Random fill within reachable zone, biased toward the lower half
            depth = rng.random() * 0.7  # 0-70% into the zone from bottom
            fill = reachable_high - depth * (reachable_high - reachable_low)
            return fill
        else:  # short
            if bar_high < limit_price:
                return None
            # Zone runs from limit_price (bottom) up to SL (top)
            reachable_low = limit_price
            reachable_high = min(bar_high, stop_loss)
            if reachable_low > reachable_high:
                return None
            depth = rng.random() * 0.7
            fill = reachable_low + depth * (reachable_high - reachable_low)
            return fill

    # ------------------------------------------------------------------
    # Trade record serialization
    # ------------------------------------------------------------------

    @staticmethod
    def _position_to_trade_record(pos: _Position) -> Dict[str, Any]:
        """Convert a closed _Position into a trade-record dict."""
        return {
            "trade_id": pos.trade_id,
            "direction": pos.direction,
            "entry_price": pos.entry_price,
            "raw_entry_price": pos.raw_entry_price,
            "stop_loss": pos.initial_stop,
            "tp1": pos.tp1,
            "tp2": pos.tp2,
            "tp3": pos.tp3,
            "lot_size": pos.lot_size,
            "realized_pnl": pos.realized_pnl,
            "realized_r": pos.realized_r,
            "entry_bar_idx": pos.entry_bar_idx,
            "entry_timestamp": pos.entry_timestamp,
            "close_timestamp": pos.close_timestamp,
            "fills": pos.fills,
            "setup_type": pos.signal_data.get("setup_type", ""),
            "entry_model": pos.signal_data.get("entry_model", ""),
            "confidence_score": pos.signal_data.get("confidence_score", 0),
            "htf_bias": pos.signal_data.get("htf_bias", ""),
            "risk_reward": pos.signal_data.get("risk_reward", 0.0),
            "risk_pct_used": pos.risk_pct_used,
        }

    # ------------------------------------------------------------------
    # Metric computation
    # ------------------------------------------------------------------

    def _compute_metrics(
        self,
        strategy_name: str,
        closed_trades: List[Dict[str, Any]],
        equity_curve: pd.Series,
        initial_balance: float,
        final_balance: float,
    ) -> BacktestResult:
        """Compute all performance metrics from closed trades and equity."""
        total_trades = len(closed_trades)

        if total_trades == 0:
            return BacktestResult(
                strategy_name=strategy_name,
                equity_curve=equity_curve,
                initial_balance=initial_balance,
                final_balance=final_balance,
                status="NO_TRADES",
            )

        # Win / loss classification
        pnls = np.array([t["realized_pnl"] for t in closed_trades])
        r_multiples = np.array([t["realized_r"] for t in closed_trades])

        wins_mask = pnls > 0
        losses_mask = pnls <= 0
        wins = int(np.sum(wins_mask))
        losses = int(np.sum(losses_mask))
        win_rate = wins / total_trades

        # Profit factor = gross wins / gross losses
        gross_wins = float(np.sum(pnls[wins_mask])) if wins > 0 else 0.0
        gross_losses = float(np.abs(np.sum(pnls[losses_mask]))) if losses > 0 else 0.0
        profit_factor = (
            gross_wins / gross_losses if gross_losses > 0 else float("inf")
        )

        # Expectancy in R
        expectancy_r = float(np.mean(r_multiples))

        # Average win / loss in R
        win_r_values = r_multiples[wins_mask]
        loss_r_values = r_multiples[losses_mask]
        avg_win_r = float(np.mean(win_r_values)) if len(win_r_values) > 0 else 0.0
        avg_loss_r = float(np.mean(loss_r_values)) if len(loss_r_values) > 0 else 0.0

        # Equity-curve-based metrics
        sharpe = self._compute_sharpe(equity_curve)
        sortino = self._compute_sortino(equity_curve)
        max_dd = self._compute_max_drawdown(equity_curve)
        max_dd_dur = self._compute_max_drawdown_duration(equity_curve)

        # Streaks
        longest_win = self._longest_streak(r_multiples, positive=True)
        longest_loss = self._longest_streak(r_multiples, positive=False)

        return BacktestResult(
            strategy_name=strategy_name,
            total_trades=total_trades,
            wins=wins,
            losses=losses,
            win_rate=win_rate,
            profit_factor=profit_factor,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            max_drawdown_pct=max_dd,
            expectancy_r=expectancy_r,
            avg_win_r=avg_win_r,
            avg_loss_r=avg_loss_r,
            equity_curve=equity_curve,
            trades=closed_trades,
            status="OK",
            initial_balance=initial_balance,
            final_balance=final_balance,
            max_drawdown_duration=max_dd_dur,
            longest_win_streak=longest_win,
            longest_loss_streak=longest_loss,
        )

    # ------------------------------------------------------------------
    # Sharpe ratio
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_sharpe(equity: pd.Series, annualization: float = 252.0) -> float:
        """Annualized Sharpe ratio from an equity curve.

        ``Sharpe = mean(daily_returns) / std(daily_returns) * sqrt(252)``
        """
        if len(equity) < 2:
            return 0.0

        returns = equity.pct_change().dropna()
        if len(returns) < 2:
            return 0.0

        mean_ret = float(np.mean(returns.values))
        std_ret = float(np.std(returns.values, ddof=1))

        if std_ret == 0.0:
            return 0.0

        return (mean_ret / std_ret) * np.sqrt(annualization)

    # ------------------------------------------------------------------
    # Sortino ratio
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_sortino(equity: pd.Series, annualization: float = 252.0) -> float:
        """Annualized Sortino ratio using downside deviation.

        ``Sortino = mean(daily_returns) / downside_std * sqrt(252)``
        """
        if len(equity) < 2:
            return 0.0

        returns = equity.pct_change().dropna().values
        if len(returns) < 2:
            return 0.0

        mean_ret = float(np.mean(returns))
        downside = returns[returns < 0]

        if len(downside) < 2:
            return float("inf") if mean_ret > 0 else 0.0

        downside_std = float(np.std(downside, ddof=1))
        if downside_std == 0.0:
            return 0.0

        return (mean_ret / downside_std) * np.sqrt(annualization)

    # ------------------------------------------------------------------
    # Maximum drawdown
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_max_drawdown(equity: pd.Series) -> float:
        """Maximum peak-to-trough drawdown as a fraction (0.0 -- 1.0)."""
        if len(equity) < 2:
            return 0.0

        values = equity.values.astype(float)
        running_max = np.maximum.accumulate(values)

        with np.errstate(divide="ignore", invalid="ignore"):
            drawdowns = np.where(
                running_max > 0,
                (running_max - values) / running_max,
                0.0,
            )

        max_dd = float(np.nanmax(drawdowns))
        return max_dd if np.isfinite(max_dd) else 0.0

    @staticmethod
    def _compute_max_drawdown_duration(equity: pd.Series) -> int:
        """Longest streak of bars spent in drawdown (below the running max)."""
        if len(equity) < 2:
            return 0

        values = equity.values.astype(float)
        running_max = np.maximum.accumulate(values)
        in_dd = running_max > values

        max_dur = 0
        current_dur = 0
        for flag in in_dd:
            if flag:
                current_dur += 1
                if current_dur > max_dur:
                    max_dur = current_dur
            else:
                current_dur = 0
        return max_dur

    # ------------------------------------------------------------------
    # Streak helper
    # ------------------------------------------------------------------

    @staticmethod
    def _longest_streak(r_multiples: np.ndarray, positive: bool) -> int:
        """Return the longest consecutive win or loss streak."""
        longest = 0
        current = 0
        for r in r_multiples:
            if (positive and r > 0) or (not positive and r <= 0):
                current += 1
                if current > longest:
                    longest = current
            else:
                current = 0
        return longest

    # ------------------------------------------------------------------
    # Column normalisation
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
        """Ensure lowercase column names; add ``timestamp`` from index if needed."""
        df = df.copy()
        df.columns = [c.lower() for c in df.columns]

        if "timestamp" not in df.columns:
            if isinstance(df.index, pd.DatetimeIndex):
                df["timestamp"] = df.index
            else:
                df["timestamp"] = pd.to_datetime(df.index)

        return df.reset_index(drop=True)


# ---------------------------------------------------------------------------
# WalkForwardEngine
# ---------------------------------------------------------------------------

class WalkForwardEngine:
    """Rolling walk-forward analysis engine.

    Splits data into *n_folds* sequential train/test windows and runs a
    fresh backtest on each test window, producing one :class:`BacktestResult`
    per fold.

    Parameters
    ----------
    initial_balance : float
        Starting equity for each fold's backtest.
    cost_model : CostModel
        Transaction cost assumptions.
    risk_pct : float
        Risk per trade as a percentage of equity.
    kelly_sizer : KellySizer, optional
        Dynamic Kelly position sizer. A fresh copy of the sizer state
        is used per fold so each fold starts clean.
    """

    def __init__(
        self,
        initial_balance: float = 10_000.0,
        cost_model: Optional[CostModel] = None,
        risk_pct: float = 1.0,
        kelly_sizer: Optional[KellySizer] = None,
    ) -> None:
        self.initial_balance = initial_balance
        self.cost_model = cost_model if cost_model is not None else CostModel()
        self.risk_pct = risk_pct
        self.kelly_sizer = kelly_sizer

    def run_walk_forward(
        self,
        df: pd.DataFrame,
        strategy_factory: Callable[[], Any],
        n_folds: int = 5,
        train_ratio: float = 0.7,
        detector_results: Optional[Dict[str, Any]] = None,
    ) -> List[BacktestResult]:
        """Run a walk-forward backtest.

        Parameters
        ----------
        df : pd.DataFrame
            Full OHLCV DataFrame.
        strategy_factory : callable
            A zero-argument callable that returns a fresh strategy instance.
            Called once per fold so that each fold starts with clean state.
        n_folds : int
            Number of train/test folds (default 5).
        train_ratio : float
            Fraction of each window used for training / warm-up (default 0.7).
            The strategy is *not* re-fitted -- the train portion simply
            provides warm-up context; only the test portion is scored.
        detector_results : dict, optional
            Pre-computed detector outputs forwarded to each fold's engine.

        Returns
        -------
        list of BacktestResult
            One result per fold (test-window performance only).
        """
        n_bars = len(df)
        if n_bars < 2 or n_folds < 1:
            return []

        fold_size = n_bars // n_folds
        if fold_size < 10:
            logger.warning(
                "WalkForward: fold_size=%d is too small (n_bars=%d, n_folds=%d).",
                fold_size, n_bars, n_folds,
            )
            return []

        train_size = max(1, int(fold_size * train_ratio))
        test_size = fold_size - train_size
        if test_size < 1:
            test_size = 1
            train_size = fold_size - 1

        results: List[BacktestResult] = []

        for fold_idx in range(n_folds):
            window_start = fold_idx * test_size
            train_end = window_start + train_size
            test_end = min(train_end + test_size, n_bars)

            if train_end >= n_bars or test_end <= train_end:
                break

            test_df = df.iloc[train_end:test_end].reset_index(drop=True)
            if len(test_df) < 2:
                continue

            strategy = strategy_factory()
            # Create a fresh Kelly sizer per fold (clean state)
            fold_kelly = None
            if self.kelly_sizer is not None:
                import copy
                fold_kelly = copy.deepcopy(self.kelly_sizer)
            engine = BacktestEngine(
                initial_balance=self.initial_balance,
                cost_model=self.cost_model,
                risk_pct=self.risk_pct,
                kelly_sizer=fold_kelly,
            )

            result = engine.run(test_df, strategy, detector_results=detector_results)
            result.strategy_name = f"{result.strategy_name}_fold{fold_idx}"
            results.append(result)

            logger.info(
                "WalkForward fold %d/%d  |  bars %d-%d  |  trades=%d  sharpe=%.3f",
                fold_idx + 1, n_folds,
                train_end, test_end,
                result.total_trades, result.sharpe_ratio,
            )

        return results

    @staticmethod
    def aggregate_results(results: List[BacktestResult]) -> Dict[str, Any]:
        """Compute aggregate statistics across all fold results.

        Parameters
        ----------
        results : list of BacktestResult
            Output of :meth:`run_walk_forward`.

        Returns
        -------
        dict
            Aggregate metrics including mean Sharpe, mean win rate, etc.
        """
        if not results:
            return {}

        sharpes = [r.sharpe_ratio for r in results]
        win_rates = [r.win_rate for r in results if r.total_trades > 0]
        total_trades = sum(r.total_trades for r in results)

        return {
            "num_folds": len(results),
            "total_trades": total_trades,
            "mean_sharpe": float(np.mean(sharpes)),
            "std_sharpe": float(np.std(sharpes)),
            "mean_win_rate": float(np.mean(win_rates)) if win_rates else 0.0,
            "pct_profitable_folds": (
                sum(1 for s in sharpes if s > 0) / len(sharpes) * 100.0
            ),
        }
