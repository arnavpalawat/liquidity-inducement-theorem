"""
Dynamic Kelly Criterion position sizing for the LIT backtesting system.

Provides:
    - KellyCalculator: core Kelly fraction computation with multiple variants
    - KellySizer: online position sizer that updates from trade history
    - KellyMetrics: per-trade Kelly state for analysis and reporting

The Kelly Criterion determines the optimal fraction of capital to risk
per trade to maximize long-run geometric growth rate:

    f* = (p * b - q) / b

Where:
    p = probability of winning
    q = 1 - p (probability of losing)
    b = average win / average loss (payoff ratio)

This module extends the basic formula with:
    - Fractional Kelly (configurable multiplier for safety)
    - Rolling-window estimation (adapts to regime changes)
    - Bayesian shrinkage prior (handles small sample sizes)
    - Floor/ceiling clamps (never risk below min or above max)
    - Per-setup-type Kelly (different edge by trade type)
    - Drawdown-adjusted Kelly (reduce sizing in drawdowns)
"""

from __future__ import annotations

import logging
import math
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class KellyMode(Enum):
    """Position sizing mode."""
    FIXED = "fixed"              # Fixed risk_pct (no Kelly)
    FULL_KELLY = "full_kelly"    # f* directly
    HALF_KELLY = "half_kelly"    # 0.5 * f*
    QUARTER_KELLY = "quarter_kelly"  # 0.25 * f*
    CUSTOM = "custom"            # user-specified fraction multiplier


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class KellyState:
    """Snapshot of Kelly statistics at a point in time."""
    trade_number: int
    win_rate: float
    avg_win_r: float
    avg_loss_r: float       # positive magnitude
    payoff_ratio: float
    raw_kelly_fraction: float
    adjusted_kelly_fraction: float
    effective_risk_pct: float
    drawdown_scalar: float  # 1.0 = no adjustment, <1.0 = reduced

    # Rolling window stats
    rolling_win_rate: Optional[float] = None
    rolling_payoff: Optional[float] = None
    rolling_kelly: Optional[float] = None


@dataclass
class KellyMetrics:
    """Aggregated Kelly analysis for a completed backtest."""
    mode: str
    fraction_multiplier: float
    min_trades_for_kelly: int
    rolling_window: int

    # Time series of Kelly state at each trade
    history: List[KellyState] = field(default_factory=list)

    # Summary stats
    mean_kelly_fraction: float = 0.0
    median_kelly_fraction: float = 0.0
    min_kelly_fraction: float = 0.0
    max_kelly_fraction: float = 0.0
    mean_effective_risk_pct: float = 0.0
    times_kelly_was_negative: int = 0  # signals negative edge

    def compute_summary(self) -> None:
        """Populate summary stats from history."""
        if not self.history:
            return
        fracs = [s.raw_kelly_fraction for s in self.history]
        effs = [s.effective_risk_pct for s in self.history]
        self.mean_kelly_fraction = float(np.mean(fracs))
        self.median_kelly_fraction = float(np.median(fracs))
        self.min_kelly_fraction = float(np.min(fracs))
        self.max_kelly_fraction = float(np.max(fracs))
        self.mean_effective_risk_pct = float(np.mean(effs))
        self.times_kelly_was_negative = sum(1 for f in fracs if f < 0)


# ---------------------------------------------------------------------------
# KellyCalculator — pure math
# ---------------------------------------------------------------------------

class KellyCalculator:
    """Stateless Kelly Criterion computation."""

    @staticmethod
    def basic_kelly(win_rate: float, payoff_ratio: float) -> float:
        """Classic Kelly fraction: f* = (p * b - q) / b

        Parameters
        ----------
        win_rate : float
            Probability of winning (0 to 1).
        payoff_ratio : float
            Average win / average loss magnitude (> 0).

        Returns
        -------
        float
            Optimal fraction of capital to risk. Can be negative
            (meaning the edge is negative — do not trade).
        """
        if payoff_ratio <= 0:
            return 0.0
        p = win_rate
        q = 1.0 - p
        return (p * payoff_ratio - q) / payoff_ratio

    @staticmethod
    def generalized_kelly(
        win_rate: float,
        avg_win_r: float,
        avg_loss_r: float,
    ) -> float:
        """Generalized Kelly for asymmetric payoffs in R-multiples.

        f* = (p / L) - (q / W)

        Where W = avg_win_r, L = |avg_loss_r|, and R-multiples are
        already normalized to risk units.

        This formulation handles the actual distribution of wins and
        losses better than the simple payoff-ratio version.
        """
        p = win_rate
        q = 1.0 - p
        w = abs(avg_win_r) if avg_win_r != 0 else 1e-10
        l = abs(avg_loss_r) if avg_loss_r != 0 else 1.0
        return (p / l) - (q / w)

    @staticmethod
    def bayesian_kelly(
        wins: int,
        losses: int,
        avg_win_r: float,
        avg_loss_r: float,
        prior_win_rate: float = 0.5,
        prior_strength: float = 10.0,
    ) -> float:
        """Kelly with Bayesian shrinkage toward a prior win rate.

        Useful when sample size is small. The prior pulls the estimate
        toward a conservative win rate, reducing overfit to noise.

        Parameters
        ----------
        wins, losses : int
            Observed counts.
        avg_win_r, avg_loss_r : float
            Average R-multiples (loss as negative or positive magnitude).
        prior_win_rate : float
            Prior belief about win rate (default 0.5 = no edge).
        prior_strength : float
            Equivalent sample size of the prior (default 10).
        """
        total = wins + losses
        if total == 0:
            return 0.0

        # Beta posterior mean
        alpha = prior_win_rate * prior_strength + wins
        beta = (1 - prior_win_rate) * prior_strength + losses
        posterior_p = alpha / (alpha + beta)

        payoff = abs(avg_win_r) / abs(avg_loss_r) if avg_loss_r != 0 else 1.0
        return KellyCalculator.basic_kelly(posterior_p, payoff)


# ---------------------------------------------------------------------------
# KellySizer — online position sizer
# ---------------------------------------------------------------------------

class KellySizer:
    """Dynamic position sizer using rolling Kelly Criterion.

    Integrates into BacktestEngine by replacing fixed ``risk_pct`` with
    an adaptive Kelly-derived risk percentage, updated after each closed
    trade.

    Parameters
    ----------
    mode : KellyMode
        Sizing mode (default HALF_KELLY for safety).
    fraction_multiplier : float
        Custom multiplier when mode is CUSTOM (default 0.5).
    min_trades : int
        Minimum closed trades before activating Kelly; uses
        ``fallback_risk_pct`` until then (default 20).
    rolling_window : int
        Number of recent trades for rolling estimates. 0 = use all
        history (default 50).
    min_risk_pct : float
        Floor — never risk less than this % (default 0.25).
    max_risk_pct : float
        Ceiling — never risk more than this % (default 5.0).
    fallback_risk_pct : float
        Risk % used before min_trades reached (default 1.0).
    drawdown_reduction : bool
        Scale down Kelly fraction during drawdowns (default True).
    max_drawdown_for_halt : float
        Stop trading if drawdown exceeds this % (default 25.0).
    use_bayesian : bool
        Use Bayesian shrinkage for small samples (default True).
    prior_win_rate : float
        Bayesian prior win rate (default 0.45 — conservative).
    prior_strength : float
        Bayesian prior equivalent sample size (default 10).
    per_setup_kelly : bool
        Track separate Kelly fractions per setup_type (default False).
    """

    def __init__(
        self,
        mode: KellyMode = KellyMode.HALF_KELLY,
        fraction_multiplier: float = 0.5,
        min_trades: int = 20,
        rolling_window: int = 50,
        min_risk_pct: float = 0.25,
        max_risk_pct: float = 5.0,
        fallback_risk_pct: float = 1.0,
        drawdown_reduction: bool = True,
        max_drawdown_for_halt: float = 25.0,
        use_bayesian: bool = True,
        prior_win_rate: float = 0.45,
        prior_strength: float = 10.0,
        per_setup_kelly: bool = False,
    ) -> None:
        self.mode = mode
        self.min_trades = min_trades
        self.rolling_window = rolling_window
        self.min_risk_pct = min_risk_pct
        self.max_risk_pct = max_risk_pct
        self.fallback_risk_pct = fallback_risk_pct
        self.drawdown_reduction = drawdown_reduction
        self.max_drawdown_for_halt = max_drawdown_for_halt
        self.use_bayesian = use_bayesian
        self.prior_win_rate = prior_win_rate
        self.prior_strength = prior_strength
        self.per_setup_kelly = per_setup_kelly

        # Resolve fraction multiplier from mode
        if mode == KellyMode.FULL_KELLY:
            self._frac_mult = 1.0
        elif mode == KellyMode.HALF_KELLY:
            self._frac_mult = 0.5
        elif mode == KellyMode.QUARTER_KELLY:
            self._frac_mult = 0.25
        elif mode == KellyMode.CUSTOM:
            self._frac_mult = fraction_multiplier
        else:
            self._frac_mult = 0.0  # FIXED mode — Kelly not used

        # Trade history (R-multiples)
        self._trade_results: deque = deque(maxlen=rolling_window if rolling_window > 0 else None)
        self._all_results: List[float] = []
        self._all_wins: int = 0
        self._all_losses: int = 0

        # Per-setup tracking
        self._setup_results: Dict[str, deque] = {}

        # State
        self._peak_equity: float = 0.0
        self._current_equity: float = 0.0
        self._kelly_history: List[KellyState] = []

    # -----------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------

    def initialize(self, initial_balance: float) -> None:
        """Call at start of backtest to set initial equity."""
        self._peak_equity = initial_balance
        self._current_equity = initial_balance

    def update_equity(self, current_balance: float) -> None:
        """Update equity tracking after each bar or trade."""
        self._current_equity = current_balance
        self._peak_equity = max(self._peak_equity, current_balance)

    def record_trade(self, r_multiple: float, setup_type: str = "") -> None:
        """Record a completed trade result.

        Parameters
        ----------
        r_multiple : float
            Realized R-multiple of the trade (positive = win, negative = loss).
        setup_type : str
            Optional setup type for per-setup Kelly tracking.
        """
        self._trade_results.append(r_multiple)
        self._all_results.append(r_multiple)
        if r_multiple > 0:
            self._all_wins += 1
        else:
            self._all_losses += 1

        if self.per_setup_kelly and setup_type:
            if setup_type not in self._setup_results:
                self._setup_results[setup_type] = deque(
                    maxlen=self.rolling_window if self.rolling_window > 0 else None
                )
            self._setup_results[setup_type].append(r_multiple)

    def get_risk_pct(self, setup_type: str = "") -> float:
        """Return the current risk percentage for the next trade.

        This is the main method called by BacktestEngine before sizing
        a new position.

        Parameters
        ----------
        setup_type : str
            Optional — if per_setup_kelly is enabled, uses setup-specific stats.

        Returns
        -------
        float
            Risk percentage (e.g., 1.5 means risk 1.5% of equity).
        """
        if self.mode == KellyMode.FIXED:
            return self.fallback_risk_pct

        total = self._all_wins + self._all_losses
        if total < self.min_trades:
            return self.fallback_risk_pct

        # Choose the result set
        if self.per_setup_kelly and setup_type and setup_type in self._setup_results:
            results = list(self._setup_results[setup_type])
            if len(results) < max(10, self.min_trades // 2):
                results = list(self._trade_results)
        else:
            results = list(self._trade_results)

        if len(results) < 5:
            return self.fallback_risk_pct

        # Compute stats
        r_arr = np.array(results)
        wins_mask = r_arr > 0
        losses_mask = r_arr <= 0
        n_wins = int(np.sum(wins_mask))
        n_losses = int(np.sum(losses_mask))
        n_total = len(r_arr)

        win_rate = n_wins / n_total if n_total > 0 else 0.0
        avg_win = float(np.mean(r_arr[wins_mask])) if n_wins > 0 else 0.0
        avg_loss = float(np.mean(np.abs(r_arr[losses_mask]))) if n_losses > 0 else 1.0

        # Raw Kelly
        if self.use_bayesian and total < 50:
            raw_kelly = KellyCalculator.bayesian_kelly(
                wins=n_wins,
                losses=n_losses,
                avg_win_r=avg_win,
                avg_loss_r=avg_loss,
                prior_win_rate=self.prior_win_rate,
                prior_strength=self.prior_strength,
            )
        else:
            payoff = avg_win / avg_loss if avg_loss > 0 else 1.0
            raw_kelly = KellyCalculator.basic_kelly(win_rate, payoff)

        # Apply fraction multiplier
        adjusted = raw_kelly * self._frac_mult

        # Drawdown adjustment
        dd_scalar = 1.0
        if self.drawdown_reduction and self._peak_equity > 0:
            dd_pct = (self._peak_equity - self._current_equity) / self._peak_equity * 100
            if dd_pct >= self.max_drawdown_for_halt:
                # Halt trading — return 0
                self._record_state(
                    total, win_rate, avg_win, avg_loss,
                    raw_kelly, adjusted, 0.0, 0.0,
                    results,
                )
                return 0.0
            if dd_pct > 5.0:
                # Linear reduction: at 5% DD → 100%, at max_dd → 0%
                dd_scalar = max(0.0, 1.0 - (dd_pct - 5.0) / (self.max_drawdown_for_halt - 5.0))
                adjusted *= dd_scalar

        # Convert Kelly fraction to risk percentage
        # Kelly fraction represents optimal % of bankroll to wager.
        # We express it as a risk_pct (% of equity).
        risk_pct = adjusted * 100.0  # fraction → percentage

        # Clamp
        if risk_pct < 0:
            risk_pct = self.min_risk_pct  # negative edge → use minimum
        risk_pct = max(self.min_risk_pct, min(self.max_risk_pct, risk_pct))

        self._record_state(
            total, win_rate, avg_win, avg_loss,
            raw_kelly, adjusted, risk_pct, dd_scalar,
            results,
        )

        return risk_pct

    def get_kelly_metrics(self) -> KellyMetrics:
        """Return comprehensive Kelly analysis after backtest completion."""
        metrics = KellyMetrics(
            mode=self.mode.value,
            fraction_multiplier=self._frac_mult,
            min_trades_for_kelly=self.min_trades,
            rolling_window=self.rolling_window,
            history=list(self._kelly_history),
        )
        metrics.compute_summary()
        return metrics

    def should_halt(self) -> bool:
        """Return True if drawdown exceeds max_drawdown_for_halt."""
        if self._peak_equity <= 0:
            return False
        dd_pct = (self._peak_equity - self._current_equity) / self._peak_equity * 100
        return dd_pct >= self.max_drawdown_for_halt

    # -----------------------------------------------------------------
    # Internal
    # -----------------------------------------------------------------

    def _record_state(
        self,
        trade_num: int,
        win_rate: float,
        avg_win: float,
        avg_loss: float,
        raw_kelly: float,
        adjusted: float,
        eff_risk_pct: float,
        dd_scalar: float,
        rolling_results: List[float],
    ) -> None:
        """Record a Kelly state snapshot."""
        payoff = avg_win / avg_loss if avg_loss > 0 else 0.0

        # Rolling stats (from the window)
        r_arr = np.array(rolling_results)
        r_wins = r_arr[r_arr > 0]
        r_losses = r_arr[r_arr <= 0]
        rolling_wr = len(r_wins) / len(r_arr) if len(r_arr) > 0 else 0.0
        rolling_avg_w = float(np.mean(r_wins)) if len(r_wins) > 0 else 0.0
        rolling_avg_l = float(np.mean(np.abs(r_losses))) if len(r_losses) > 0 else 1.0
        rolling_payoff = rolling_avg_w / rolling_avg_l if rolling_avg_l > 0 else 0.0
        rolling_kelly = KellyCalculator.basic_kelly(rolling_wr, rolling_payoff)

        state = KellyState(
            trade_number=trade_num,
            win_rate=win_rate,
            avg_win_r=avg_win,
            avg_loss_r=avg_loss,
            payoff_ratio=payoff,
            raw_kelly_fraction=raw_kelly,
            adjusted_kelly_fraction=adjusted,
            effective_risk_pct=eff_risk_pct,
            drawdown_scalar=dd_scalar,
            rolling_win_rate=rolling_wr,
            rolling_payoff=rolling_payoff,
            rolling_kelly=rolling_kelly,
        )
        self._kelly_history.append(state)
