"""
Statistical hypothesis testing for Liquidity Inducement Theorem (LIT) strategy claims.

Phase 2 of the backtest plan: each LIT claim is tested as an independent,
falsifiable hypothesis using frequentist statistical tests from scipy.stats.

Tests implemented
-----------------
H2.1  Liquidity Pools Predictable  -- binomial test for sweep rate > 60%
H2.2  Post-Sweep Reversal          -- proportion z-test vs baseline reversal rate
H2.3  FVG Fill & Reaction          -- Mann-Whitney U on reaction magnitudes
H2.4  Order Block Reaction         -- Mann-Whitney U on OB vs random reaction
H2.5  Kill Zone Timing             -- chi-squared on KZ vs off-KZ reversal rates
H2.6  CHoCH After Sweep            -- proportion z-test on directional accuracy
H2.7  Full Inducement Cycle        -- one-sample t-test for positive expectancy

Top-level classes
-----------------
HypothesisTester     -- runs all 7 tests with Benjamini-Hochberg FDR correction
ResultsReporter      -- generates formatted markdown from backtest results
MonteCarloAnalyzer   -- trade-sequence permutation analysis
AttributionAnalyzer  -- P&L decomposition by strategy component
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy import stats

logger = logging.getLogger(__name__)

# =========================================================================
# Constants
# =========================================================================

_MIN_SAMPLE_SIZE: int = 10
_ALPHA: float = 0.05

# Kill-zone hour ranges (UTC)
_LONDON_KZ: Tuple[int, int] = (7, 10)   # 07:00--09:59
_NY_KZ: Tuple[int, int] = (12, 15)      # 12:00--14:59


# =========================================================================
# Helpers
# =========================================================================

def _evidence_rating(p_value: float, effect_size: float) -> str:
    """Classify evidence strength from *p_value* and *effect_size*."""
    if p_value < 0.001 and abs(effect_size) > 0.5:
        return "strong"
    if p_value < 0.01 and abs(effect_size) > 0.3:
        return "moderate"
    if p_value < 0.05 and abs(effect_size) > 0.1:
        return "weak"
    return "none"


def _cohens_d(group1: np.ndarray, group2: np.ndarray) -> float:
    """Cohen's d for two independent samples."""
    n1, n2 = len(group1), len(group2)
    if n1 < 2 or n2 < 2:
        return 0.0
    var1 = np.var(group1, ddof=1)
    var2 = np.var(group2, ddof=1)
    pooled_std = np.sqrt(((n1 - 1) * var1 + (n2 - 1) * var2) / (n1 + n2 - 2))
    if pooled_std == 0:
        return 0.0
    return float((np.mean(group1) - np.mean(group2)) / pooled_std)


def _cohens_h(p1: float, p2: float) -> float:
    """Cohen's h effect size for two proportions."""
    return 2.0 * (math.asin(math.sqrt(max(0, min(1, p1))))
                   - math.asin(math.sqrt(max(0, min(1, p2)))))


def _rank_biserial(u_stat: float, n1: int, n2: int) -> float:
    """Rank-biserial correlation as effect size for Mann-Whitney U."""
    denom = n1 * n2
    if denom == 0:
        return 0.0
    return 1.0 - (2.0 * u_stat) / denom


def _compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute Average True Range over *period* bars."""
    high = df["high"]
    low = df["low"]
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.rolling(window=period, min_periods=1).mean()


def _bootstrap_ci(
    data: np.ndarray, n_bootstrap: int = 5000, alpha: float = 0.05
) -> Tuple[float, float]:
    """Return bootstrap confidence interval for the mean of *data*."""
    if len(data) == 0:
        return (0.0, 0.0)
    rng = np.random.default_rng(42)
    means = np.array(
        [rng.choice(data, size=len(data), replace=True).mean()
         for _ in range(n_bootstrap)]
    )
    lower = float(np.percentile(means, 100 * alpha / 2))
    upper = float(np.percentile(means, 100 * (1 - alpha / 2)))
    return (lower, upper)


def _benjamini_hochberg(
    p_values: List[Optional[float]],
    alpha: float = _ALPHA,
) -> List[Optional[float]]:
    """Apply Benjamini-Hochberg FDR correction.

    Returns adjusted p-values.  None entries are preserved as None.
    """
    indexed = [(i, p) for i, p in enumerate(p_values) if p is not None]
    if not indexed:
        return list(p_values)

    indexed.sort(key=lambda x: x[1])
    m = len(indexed)
    adjusted = [None] * len(p_values)

    prev_adj = 1.0
    for rank_from_end, (orig_idx, raw_p) in enumerate(reversed(indexed)):
        rank = m - rank_from_end  # 1-based rank
        adj_p = min(raw_p * m / rank, 1.0)
        if rank_from_end > 0:
            adj_p = min(adj_p, prev_adj)
        prev_adj = adj_p
        adjusted[orig_idx] = adj_p

    return adjusted


def _is_in_kill_zone(ts: pd.Timestamp) -> bool:
    """Return True if *ts* falls within London or New York kill zones (UTC)."""
    hour = ts.hour
    return (_LONDON_KZ[0] <= hour < _LONDON_KZ[1]) or (_NY_KZ[0] <= hour < _NY_KZ[1])


def _measure_reaction(
    df: pd.DataFrame,
    bar_idx: int,
    direction: str,
    n_bars: int = 5,
) -> Optional[float]:
    """Measure the ATR-normalised price reaction over *n_bars* after *bar_idx*.

    For bullish: max(high) - close at bar_idx, normalised by ATR.
    For bearish: close at bar_idx - min(low), normalised by ATR.
    """
    start = bar_idx + 1
    end = min(bar_idx + n_bars + 1, len(df))
    if start >= end:
        return None

    atr_series = _compute_atr(df)
    local_atr = atr_series.iloc[bar_idx]
    if local_atr <= 0 or np.isnan(local_atr):
        local_atr = 1.0

    if direction == "bullish":
        return float(
            (df["high"].iloc[start:end].max() - df["close"].iloc[bar_idx]) / local_atr
        )
    else:
        return float(
            (df["close"].iloc[bar_idx] - df["low"].iloc[start:end].min()) / local_atr
        )


def _check_reversal(
    df: pd.DataFrame,
    bar_idx: int,
    sweep_direction: str,
    n_bars: int = 10,
) -> bool:
    """Check whether price reversed within *n_bars* after a sweep.

    BSL sweep (bullish penetration) -> reversal = price closes below sweep close.
    SSL sweep -> reversal = price closes above sweep close.
    """
    close_at_sweep = df["close"].iloc[bar_idx]
    end = min(bar_idx + n_bars + 1, len(df))

    for i in range(bar_idx + 1, end):
        if sweep_direction == "bsl":
            if df["close"].iloc[i] < close_at_sweep:
                return True
        else:
            if df["close"].iloc[i] > close_at_sweep:
                return True
    return False


# =========================================================================
# HypothesisTester -- top-level orchestrator called from main.py
# =========================================================================

class HypothesisTester:
    """Run all seven Phase-2 hypothesis tests and apply FDR correction.

    Parameters
    ----------
    alpha : float
        Significance level (default 0.05).
    reversal_lookback : int
        Bars to look ahead when checking post-sweep reversal.
    reaction_bars : int
        Bars to measure reaction magnitude.
    """

    def __init__(
        self,
        alpha: float = _ALPHA,
        reversal_lookback: int = 10,
        reaction_bars: int = 5,
    ) -> None:
        self.alpha = alpha
        self.reversal_lookback = reversal_lookback
        self.reaction_bars = reaction_bars

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def run_all(
        self,
        det_df: pd.DataFrame,
        detector_results: Dict[str, Any],
    ) -> Dict[str, Dict[str, Any]]:
        """Execute all 7 hypothesis tests and return FDR-corrected results.

        Parameters
        ----------
        det_df : pd.DataFrame
            OHLCV DataFrame (lowercase columns: timestamp, open, high, low,
            close, volume).
        detector_results : dict
            Output of ``_run_detectors``: sweeps, liquidity_pools, fvgs,
            order_blocks, structure_breaks, displacements, inducements, etc.

        Returns
        -------
        dict
            ``{hypothesis_name: {h0, test_statistic, p_value, effect_size,
            verdict, adjusted_p_value, n_observations, details}}``
        """
        ordered_names: List[str] = [
            "H2.1_Liquidity_Pools_Predictable",
            "H2.2_Post_Sweep_Reversal",
            "H2.3_FVG_Fill_Reaction",
            "H2.4_Order_Block_Reaction",
            "H2.5_Kill_Zone_Timing",
            "H2.6_CHoCH_After_Sweep",
            "H2.7_Full_Inducement_Cycle",
        ]

        raw: Dict[str, Dict[str, Any]] = {
            ordered_names[0]: self._test_h2_1(det_df, detector_results),
            ordered_names[1]: self._test_h2_2(det_df, detector_results),
            ordered_names[2]: self._test_h2_3(det_df, detector_results),
            ordered_names[3]: self._test_h2_4(det_df, detector_results),
            ordered_names[4]: self._test_h2_5(det_df, detector_results),
            ordered_names[5]: self._test_h2_6(det_df, detector_results),
            ordered_names[6]: self._test_h2_7(det_df, detector_results),
        }

        # --- Benjamini-Hochberg FDR correction ---
        raw_p = [raw[n].get("p_value") for n in ordered_names]
        adjusted = _benjamini_hochberg(raw_p, self.alpha)

        for name, adj_p in zip(ordered_names, adjusted):
            res = raw[name]
            res["adjusted_p_value"] = adj_p
            if adj_p is not None and res["verdict"] != "INSUFFICIENT_DATA":
                res["verdict"] = "REJECT" if adj_p < self.alpha else "FAIL_TO_REJECT"

        return raw

    # ------------------------------------------------------------------ #
    # H2.1  Liquidity Pools Predictable
    # ------------------------------------------------------------------ #

    def _test_h2_1(
        self,
        det_df: pd.DataFrame,
        dr: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Binomial test: identified liquidity pools swept at > 60% rate.

        H0: sweep_rate <= 0.60
        """
        result: Dict[str, Any] = {
            "h0": "Identified liquidity pools are swept at a rate <= 60%.",
            "test_statistic": None,
            "p_value": None,
            "effect_size": None,
            "verdict": "INSUFFICIENT_DATA",
            "adjusted_p_value": None,
            "n_observations": 0,
            "details": {},
        }

        pools = dr.get("liquidity_pools", [])
        if len(pools) < _MIN_SAMPLE_SIZE:
            result["details"] = {"n_pools": len(pools)}
            return result

        n_swept = sum(1 for p in pools if p.swept)
        n_total = len(pools)
        observed_rate = n_swept / n_total
        threshold = 0.60

        # scipy.stats.binom_test is deprecated in newer scipy; use binomtest
        try:
            binom_res = stats.binomtest(n_swept, n_total, threshold, alternative="greater")
            p_value = float(binom_res.pvalue)
        except AttributeError:
            p_value = float(stats.binom_test(n_swept, n_total, threshold, alternative="greater"))

        result["test_statistic"] = round(observed_rate, 6)
        result["p_value"] = p_value
        result["effect_size"] = round(_cohens_h(observed_rate, threshold), 4)
        result["n_observations"] = n_total
        result["verdict"] = "REJECT" if p_value < self.alpha else "FAIL_TO_REJECT"
        result["details"] = {
            "n_pools": n_total,
            "n_swept": n_swept,
            "observed_rate": round(observed_rate, 4),
            "threshold": threshold,
        }
        return result

    # ------------------------------------------------------------------ #
    # H2.2  Post-Sweep Reversal
    # ------------------------------------------------------------------ #

    def _test_h2_2(
        self,
        det_df: pd.DataFrame,
        dr: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Two-proportion z-test: post-sweep reversal rate vs baseline.

        H0: P(reversal | sweep) = P(reversal | no sweep)
        """
        result: Dict[str, Any] = {
            "h0": "Post-sweep reversal rate equals the baseline (non-sweep) reversal rate.",
            "test_statistic": None,
            "p_value": None,
            "effect_size": None,
            "verdict": "INSUFFICIENT_DATA",
            "adjusted_p_value": None,
            "n_observations": 0,
            "details": {},
        }

        sweeps = dr.get("sweeps", [])
        if len(sweeps) < _MIN_SAMPLE_SIZE:
            result["details"] = {"n_sweeps": len(sweeps)}
            return result

        sweep_indices = set()
        sweep_reversals = 0
        for sw in sweeps:
            idx = sw.sweep_bar_index
            if idx >= len(det_df) - self.reversal_lookback:
                continue
            sweep_indices.add(idx)
            if _check_reversal(det_df, idx, sw.pool.pool_type, self.reversal_lookback):
                sweep_reversals += 1

        n_sweep = len(sweep_indices)
        if n_sweep < _MIN_SAMPLE_SIZE:
            result["details"] = {"n_sweeps_valid": n_sweep}
            return result
        p_sweep = sweep_reversals / n_sweep

        # Baseline: sample non-sweep bars
        rng = np.random.RandomState(42)
        non_sweep_candidates = [
            i for i in range(len(det_df) - self.reversal_lookback)
            if i not in sweep_indices
        ]
        sample_size = min(len(non_sweep_candidates), n_sweep * 3, 2000)
        if sample_size < _MIN_SAMPLE_SIZE:
            result["details"] = {"n_sweeps": n_sweep, "baseline_sample": sample_size}
            return result

        sampled = rng.choice(non_sweep_candidates, size=sample_size, replace=False)
        baseline_reversals = 0
        for idx in sampled:
            direction = "bsl" if rng.random() < 0.5 else "ssl"
            if _check_reversal(det_df, idx, direction, self.reversal_lookback):
                baseline_reversals += 1

        n_baseline = sample_size
        p_baseline = baseline_reversals / n_baseline

        # Proportion z-test (one-sided)
        p_pooled = (sweep_reversals + baseline_reversals) / (n_sweep + n_baseline)
        if p_pooled in (0.0, 1.0):
            result["details"] = {
                "p_sweep": round(p_sweep, 4),
                "p_baseline": round(p_baseline, 4),
            }
            return result

        se = math.sqrt(p_pooled * (1 - p_pooled) * (1 / n_sweep + 1 / n_baseline))
        z_stat = (p_sweep - p_baseline) / se
        p_value = float(1.0 - stats.norm.cdf(z_stat))

        result["test_statistic"] = round(z_stat, 4)
        result["p_value"] = p_value
        result["effect_size"] = round(_cohens_h(p_sweep, max(p_baseline, 1e-10)), 4)
        result["n_observations"] = n_sweep + n_baseline
        result["verdict"] = "REJECT" if p_value < self.alpha else "FAIL_TO_REJECT"
        result["details"] = {
            "n_sweeps": n_sweep,
            "sweep_reversal_rate": round(p_sweep, 4),
            "n_baseline": n_baseline,
            "baseline_reversal_rate": round(p_baseline, 4),
        }
        return result

    # ------------------------------------------------------------------ #
    # H2.3  FVG Fill & Reaction
    # ------------------------------------------------------------------ #

    def _test_h2_3(
        self,
        det_df: pd.DataFrame,
        dr: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Mann-Whitney U: reaction at FVG zones vs random zones.

        H0: reaction magnitude at FVG zones = reaction at random zones.
        """
        result: Dict[str, Any] = {
            "h0": "Price reaction at FVG zones equals reaction at random (non-FVG) zones.",
            "test_statistic": None,
            "p_value": None,
            "effect_size": None,
            "verdict": "INSUFFICIENT_DATA",
            "adjusted_p_value": None,
            "n_observations": 0,
            "details": {},
        }

        fvgs = dr.get("fvgs", [])
        if not fvgs:
            return result

        highs = det_df["high"].values.astype(np.float64)
        lows = det_df["low"].values.astype(np.float64)
        n = len(det_df)

        # Measure reaction when price first touches an unfilled FVG
        fvg_reactions: List[float] = []
        for fvg in fvgs:
            start = fvg.candle3_idx + 1
            end = min(start + 100, n)
            for j in range(start, end):
                touched = False
                if fvg.gap_type == "bullish" and lows[j] <= fvg.top:
                    touched = True
                    reaction = _measure_reaction(det_df, j, "bullish", self.reaction_bars)
                elif fvg.gap_type == "bearish" and highs[j] >= fvg.bottom:
                    touched = True
                    reaction = _measure_reaction(det_df, j, "bearish", self.reaction_bars)
                else:
                    continue

                if touched and reaction is not None:
                    fvg_reactions.append(reaction)
                    break

        if len(fvg_reactions) < _MIN_SAMPLE_SIZE:
            result["details"] = {"n_fvg_touches": len(fvg_reactions)}
            return result

        # Baseline: random bars
        rng = np.random.RandomState(43)
        n_baseline = min(len(fvg_reactions) * 3, 2000)
        safe_end = n - self.reaction_bars - 1
        if safe_end < _MIN_SAMPLE_SIZE:
            return result

        random_bars = rng.randint(1, safe_end, size=n_baseline)
        baseline_reactions: List[float] = []
        for idx in random_bars:
            direction = "bullish" if rng.random() < 0.5 else "bearish"
            reaction = _measure_reaction(det_df, idx, direction, self.reaction_bars)
            if reaction is not None:
                baseline_reactions.append(reaction)

        if len(baseline_reactions) < _MIN_SAMPLE_SIZE:
            result["details"] = {
                "n_fvg_touches": len(fvg_reactions),
                "n_baseline": len(baseline_reactions),
            }
            return result

        fvg_arr = np.array(fvg_reactions)
        bl_arr = np.array(baseline_reactions)

        u_stat, p_value = stats.mannwhitneyu(fvg_arr, bl_arr, alternative="greater")
        effect = _rank_biserial(u_stat, len(fvg_arr), len(bl_arr))

        result["test_statistic"] = float(u_stat)
        result["p_value"] = float(p_value)
        result["effect_size"] = round(effect, 4)
        result["n_observations"] = len(fvg_arr) + len(bl_arr)
        result["verdict"] = "REJECT" if p_value < self.alpha else "FAIL_TO_REJECT"
        result["details"] = {
            "n_fvg_touches": len(fvg_arr),
            "fvg_mean_reaction": round(float(np.mean(fvg_arr)), 6),
            "n_baseline": len(bl_arr),
            "baseline_mean_reaction": round(float(np.mean(bl_arr)), 6),
        }
        return result

    # ------------------------------------------------------------------ #
    # H2.4  Order Block Reaction
    # ------------------------------------------------------------------ #

    def _test_h2_4(
        self,
        det_df: pd.DataFrame,
        dr: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Mann-Whitney U: reaction at OBs vs random price levels.

        H0: reaction at OB zones = reaction at random price levels.
        """
        result: Dict[str, Any] = {
            "h0": "Price reaction at order blocks equals reaction at random price levels.",
            "test_statistic": None,
            "p_value": None,
            "effect_size": None,
            "verdict": "INSUFFICIENT_DATA",
            "adjusted_p_value": None,
            "n_observations": 0,
            "details": {},
        }

        order_blocks = dr.get("order_blocks", [])
        if not order_blocks:
            return result

        highs = det_df["high"].values.astype(np.float64)
        lows = det_df["low"].values.astype(np.float64)
        n = len(det_df)

        ob_reactions: List[float] = []
        for ob in order_blocks:
            start = ob.created_at + 1
            end = min(start + 200, n)
            for j in range(start, end):
                touched = False
                if ob.ob_type == "bullish" and lows[j] <= ob.top:
                    touched = True
                    reaction = _measure_reaction(det_df, j, "bullish", self.reaction_bars)
                elif ob.ob_type == "bearish" and highs[j] >= ob.bottom:
                    touched = True
                    reaction = _measure_reaction(det_df, j, "bearish", self.reaction_bars)
                else:
                    continue

                if touched and reaction is not None:
                    ob_reactions.append(reaction)
                    break

        if len(ob_reactions) < _MIN_SAMPLE_SIZE:
            result["details"] = {"n_ob_touches": len(ob_reactions)}
            return result

        rng = np.random.RandomState(44)
        n_baseline = min(len(ob_reactions) * 3, 2000)
        safe_end = n - self.reaction_bars - 1
        if safe_end < _MIN_SAMPLE_SIZE:
            return result

        random_bars = rng.randint(1, safe_end, size=n_baseline)
        baseline_reactions: List[float] = []
        for idx in random_bars:
            direction = "bullish" if rng.random() < 0.5 else "bearish"
            reaction = _measure_reaction(det_df, idx, direction, self.reaction_bars)
            if reaction is not None:
                baseline_reactions.append(reaction)

        if len(baseline_reactions) < _MIN_SAMPLE_SIZE:
            result["details"] = {
                "n_ob_touches": len(ob_reactions),
                "n_baseline": len(baseline_reactions),
            }
            return result

        ob_arr = np.array(ob_reactions)
        bl_arr = np.array(baseline_reactions)

        u_stat, p_value = stats.mannwhitneyu(ob_arr, bl_arr, alternative="greater")
        effect = _rank_biserial(u_stat, len(ob_arr), len(bl_arr))

        result["test_statistic"] = float(u_stat)
        result["p_value"] = float(p_value)
        result["effect_size"] = round(effect, 4)
        result["n_observations"] = len(ob_arr) + len(bl_arr)
        result["verdict"] = "REJECT" if p_value < self.alpha else "FAIL_TO_REJECT"
        result["details"] = {
            "n_ob_touches": len(ob_arr),
            "ob_mean_reaction": round(float(np.mean(ob_arr)), 6),
            "n_baseline": len(bl_arr),
            "baseline_mean_reaction": round(float(np.mean(bl_arr)), 6),
        }
        return result

    # ------------------------------------------------------------------ #
    # H2.5  Kill Zone Timing
    # ------------------------------------------------------------------ #

    def _test_h2_5(
        self,
        det_df: pd.DataFrame,
        dr: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Chi-squared test: sweeps during kill zones vs off-KZ.

        H0: reversal rate is independent of kill-zone timing.
        """
        result: Dict[str, Any] = {
            "h0": "Post-sweep reversal rate is independent of kill-zone timing.",
            "test_statistic": None,
            "p_value": None,
            "effect_size": None,
            "verdict": "INSUFFICIENT_DATA",
            "adjusted_p_value": None,
            "n_observations": 0,
            "details": {},
        }

        sweeps = dr.get("sweeps", [])
        if len(sweeps) < _MIN_SAMPLE_SIZE:
            result["details"] = {"n_sweeps": len(sweeps)}
            return result

        kz_rev = 0
        kz_no = 0
        off_rev = 0
        off_no = 0

        for sw in sweeps:
            idx = sw.sweep_bar_index
            if idx >= len(det_df) - self.reversal_lookback:
                continue

            ts = det_df["timestamp"].iloc[idx]
            if not isinstance(ts, pd.Timestamp):
                ts = pd.Timestamp(ts)

            is_kz = _is_in_kill_zone(ts)
            reversed_ = _check_reversal(
                det_df, idx, sw.pool.pool_type, self.reversal_lookback
            )

            if is_kz:
                if reversed_:
                    kz_rev += 1
                else:
                    kz_no += 1
            else:
                if reversed_:
                    off_rev += 1
                else:
                    off_no += 1

        table = np.array([[kz_rev, kz_no], [off_rev, off_no]])
        total = int(table.sum())

        if total < _MIN_SAMPLE_SIZE or table.min() == 0:
            result["details"] = {
                "contingency_table": table.tolist(),
                "note": "One or more cells are zero; insufficient data.",
            }
            return result

        chi2, p_value, dof, _ = stats.chi2_contingency(table, correction=True)

        min_dim = min(table.shape) - 1
        cramers_v = math.sqrt(chi2 / (total * max(min_dim, 1))) if total > 0 else 0.0

        kz_total = kz_rev + kz_no
        off_total = off_rev + off_no
        kz_rate = kz_rev / kz_total if kz_total > 0 else 0.0
        off_rate = off_rev / off_total if off_total > 0 else 0.0

        result["test_statistic"] = round(float(chi2), 4)
        result["p_value"] = float(p_value)
        result["effect_size"] = round(cramers_v, 4)
        result["n_observations"] = total
        result["verdict"] = "REJECT" if p_value < self.alpha else "FAIL_TO_REJECT"
        result["details"] = {
            "contingency_table": table.tolist(),
            "kz_reversal_rate": round(kz_rate, 4),
            "off_kz_reversal_rate": round(off_rate, 4),
            "kz_sweeps": kz_total,
            "off_kz_sweeps": off_total,
            "dof": dof,
        }
        return result

    # ------------------------------------------------------------------ #
    # H2.6  CHoCH After Sweep
    # ------------------------------------------------------------------ #

    def _test_h2_6(
        self,
        det_df: pd.DataFrame,
        dr: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Proportion z-test: CHoCH directional accuracy with/without sweep.

        H0: P(correct direction | CHoCH after sweep) = P(correct | CHoCH alone)
        """
        result: Dict[str, Any] = {
            "h0": "CHoCH directional accuracy is the same with or without a preceding sweep.",
            "test_statistic": None,
            "p_value": None,
            "effect_size": None,
            "verdict": "INSUFFICIENT_DATA",
            "adjusted_p_value": None,
            "n_observations": 0,
            "details": {},
        }

        structure_breaks = dr.get("structure_breaks", [])
        sweeps = dr.get("sweeps", [])

        chochs = [b for b in structure_breaks if b.break_type == "choch"]
        if len(chochs) < _MIN_SAMPLE_SIZE:
            result["details"] = {"n_chochs": len(chochs)}
            return result

        # Build set: bar indices reachable within reversal_lookback of a sweep
        sweep_bar_set = set()
        for sw in sweeps:
            for offset in range(self.reversal_lookback + 1):
                sweep_bar_set.add(sw.sweep_bar_index + offset)

        post_sweep_correct = 0
        post_sweep_total = 0
        no_sweep_correct = 0
        no_sweep_total = 0

        for choch in chochs:
            idx = choch.break_bar_idx
            if idx + self.reversal_lookback >= len(det_df):
                continue

            preceded = idx in sweep_bar_set

            future_close = det_df["close"].iloc[
                min(idx + self.reversal_lookback, len(det_df) - 1)
            ]
            current_close = det_df["close"].iloc[idx]

            correct = (
                (choch.direction == "bullish" and future_close > current_close)
                or (choch.direction == "bearish" and future_close < current_close)
            )

            if preceded:
                post_sweep_total += 1
                post_sweep_correct += int(correct)
            else:
                no_sweep_total += 1
                no_sweep_correct += int(correct)

        if post_sweep_total < 5 or no_sweep_total < 5:
            result["details"] = {
                "post_sweep_chochs": post_sweep_total,
                "no_sweep_chochs": no_sweep_total,
            }
            return result

        p1 = post_sweep_correct / post_sweep_total
        p2 = no_sweep_correct / no_sweep_total

        p_pooled = (post_sweep_correct + no_sweep_correct) / (post_sweep_total + no_sweep_total)
        if p_pooled in (0.0, 1.0):
            result["details"] = {"p_post_sweep": round(p1, 4), "p_no_sweep": round(p2, 4)}
            return result

        se = math.sqrt(
            p_pooled * (1 - p_pooled) * (1 / post_sweep_total + 1 / no_sweep_total)
        )
        z_stat = (p1 - p2) / se
        p_value = float(1.0 - stats.norm.cdf(z_stat))

        result["test_statistic"] = round(z_stat, 4)
        result["p_value"] = p_value
        result["effect_size"] = round(_cohens_h(p1, max(p2, 1e-10)), 4)
        result["n_observations"] = post_sweep_total + no_sweep_total
        result["verdict"] = "REJECT" if p_value < self.alpha else "FAIL_TO_REJECT"
        result["details"] = {
            "post_sweep_accuracy": round(p1, 4),
            "post_sweep_n": post_sweep_total,
            "no_sweep_accuracy": round(p2, 4),
            "no_sweep_n": no_sweep_total,
        }
        return result

    # ------------------------------------------------------------------ #
    # H2.7  Full Inducement Cycle
    # ------------------------------------------------------------------ #

    def _test_h2_7(
        self,
        det_df: pd.DataFrame,
        dr: Dict[str, Any],
    ) -> Dict[str, Any]:
        """One-sample t-test: full LIT cycle has positive expectancy.

        Cycle: inducement -> sweep -> displacement -> CHoCH -> OB entry.
        H0: mean return of full-cycle trades = 0
        """
        result: Dict[str, Any] = {
            "h0": "The full LIT inducement cycle has zero expected return.",
            "test_statistic": None,
            "p_value": None,
            "effect_size": None,
            "verdict": "INSUFFICIENT_DATA",
            "adjusted_p_value": None,
            "n_observations": 0,
            "details": {},
        }

        inducements = dr.get("inducements", [])
        sweeps = dr.get("sweeps", [])
        displacements = dr.get("displacements", [])
        structure_breaks = dr.get("structure_breaks", [])
        order_blocks = dr.get("order_blocks", [])

        if not inducements or not sweeps:
            result["details"] = {
                "n_inducements": len(inducements),
                "n_sweeps": len(sweeps),
            }
            return result

        displacement_ranges = [
            (d.start_idx, d.end_idx, d.direction) for d in displacements
        ]
        choch_breaks = [b for b in structure_breaks if b.break_type == "choch"]

        cycle_returns: List[float] = []

        for ind in inducements:
            if not ind.swept or ind.swept_at is None:
                continue

            sweep_idx = ind.swept_at

            # 1. Displacement near the sweep?
            has_disp = any(
                sweep_idx - 2 <= d_start <= sweep_idx + 5
                for d_start, d_end, d_dir in displacement_ranges
            )
            if not has_disp:
                continue

            # 2. CHoCH after the sweep?
            choch_found = None
            for b in choch_breaks:
                if sweep_idx < b.break_bar_idx <= sweep_idx + self.reversal_lookback:
                    choch_found = b
                    break
            if choch_found is None:
                continue

            # 3. OB near the CHoCH?
            ob_found = None
            for ob in order_blocks:
                if sweep_idx <= ob.created_at <= choch_found.break_bar_idx + 5:
                    ob_found = ob
                    break
            if ob_found is None:
                continue

            # 4. Simulate entry at OB midpoint
            entry_idx = ob_found.created_at
            exit_idx = min(entry_idx + self.reversal_lookback, len(det_df) - 1)
            if exit_idx >= len(det_df):
                continue

            entry_price = (ob_found.top + ob_found.bottom) / 2.0
            exit_price = det_df["close"].iloc[exit_idx]
            if entry_price == 0:
                continue

            if ob_found.ob_type == "bullish":
                ret = (exit_price - entry_price) / entry_price
            else:
                ret = (entry_price - exit_price) / entry_price

            cycle_returns.append(ret)

        if len(cycle_returns) < _MIN_SAMPLE_SIZE:
            result["details"] = {"n_full_cycles": len(cycle_returns)}
            return result

        arr = np.array(cycle_returns)
        t_stat, p_two = stats.ttest_1samp(arr, 0.0)
        # One-sided: mean > 0
        p_value = float(p_two / 2.0) if t_stat > 0 else float(1.0 - p_two / 2.0)

        mean_ret = float(np.mean(arr))
        std_ret = float(np.std(arr, ddof=1))
        cohens_d_val = mean_ret / std_ret if std_ret > 0 else 0.0

        result["test_statistic"] = round(float(t_stat), 4)
        result["p_value"] = p_value
        result["effect_size"] = round(cohens_d_val, 4)
        result["n_observations"] = len(arr)
        result["verdict"] = "REJECT" if p_value < self.alpha else "FAIL_TO_REJECT"
        result["details"] = {
            "n_full_cycles": len(arr),
            "mean_return": round(mean_ret, 6),
            "std_return": round(std_ret, 6),
            "median_return": round(float(np.median(arr)), 6),
            "positive_pct": round(float((arr > 0).mean()), 4),
        }
        return result


# =========================================================================
# ResultsReporter
# =========================================================================

class ResultsReporter:
    """Generate a formatted markdown report from backtest results."""

    def generate(self, report: Dict[str, Any]) -> str:
        """Create a markdown-formatted summary string.

        Parameters
        ----------
        report : dict
            Full report dict from ``_generate_report`` in main.py, containing
            keys: metadata, detector_summary, strategy_results,
            hypothesis_results.

        Returns
        -------
        str
            Markdown-formatted report.
        """
        lines: List[str] = []
        meta = report.get("metadata", {})
        det = report.get("detector_summary", {})
        strat = report.get("strategy_results", {})
        hyp = report.get("hypothesis_results", {})

        # --- Header ---
        lines.append("# LIT Backtest Report")
        lines.append("")
        lines.append(f"**Pair:** {meta.get('pair', 'N/A')}  ")
        lines.append(f"**Timeframe:** {meta.get('timeframe', 'N/A')}  ")
        lines.append(f"**Bars:** {meta.get('n_bars', 'N/A')}  ")
        lines.append(f"**Generated:** {meta.get('run_timestamp', 'N/A')}  ")
        lines.append("")

        # --- Detector Summary ---
        lines.append("## Detector Summary")
        lines.append("")
        lines.append("| Metric | Count |")
        lines.append("|--------|------:|")
        for key, value in det.items():
            label = key.replace("_", " ").title()
            lines.append(f"| {label} | {value} |")
        lines.append("")

        # --- Strategy Performance ---
        lines.append("## Strategy Performance")
        lines.append("")
        lines.append(
            "| Strategy | Trades | Win% | PF | Sharpe | MaxDD | Expectancy | Status |"
        )
        lines.append(
            "|----------|-------:|-----:|---:|-------:|------:|-----------:|--------|"
        )
        for name, res in strat.items():
            trades = res.get("total_trades", 0)
            wr = self._fmt_pct(res.get("win_rate"))
            pf = self._fmt_f(res.get("profit_factor"))
            sr = self._fmt_f(res.get("sharpe_ratio"))
            mdd = self._fmt_pct(res.get("max_drawdown_pct"))
            exp = self._fmt_f(res.get("expectancy_r"))
            status = res.get("status", "OK")
            lines.append(
                f"| {name} | {trades} | {wr} | {pf} | {sr} | {mdd} | {exp} | {status} |"
            )
        lines.append("")

        # --- Hypothesis Tests ---
        lines.append("## Hypothesis Test Results")
        lines.append("")
        lines.append(
            "| Hypothesis | H0 | p-value | Adj. p | Effect Size | Verdict |"
        )
        lines.append(
            "|------------|-----|--------:|-------:|------------:|---------|"
        )
        for name, res in hyp.items():
            h0 = res.get("h0", "N/A")
            if len(h0) > 50:
                h0 = h0[:47] + "..."
            pval = self._fmt_f(res.get("p_value"))
            adj_p = self._fmt_f(res.get("adjusted_p_value"))
            eff = self._fmt_f(res.get("effect_size"))
            verdict = res.get("verdict", "N/A")
            if verdict == "REJECT":
                verdict = f"**{verdict}**"
            lines.append(
                f"| {name} | {h0} | {pval} | {adj_p} | {eff} | {verdict} |"
            )
        lines.append("")

        # --- Verdict summary ---
        lines.append("### Summary")
        lines.append("")
        n_reject = sum(1 for r in hyp.values() if r.get("verdict") == "REJECT")
        n_fail = sum(1 for r in hyp.values() if r.get("verdict") == "FAIL_TO_REJECT")
        n_insuf = sum(1 for r in hyp.values() if r.get("verdict") == "INSUFFICIENT_DATA")
        n_total = len(hyp)
        lines.append(f"- **Rejected (significant):** {n_reject}/{n_total} hypotheses")
        lines.append(f"- **Failed to reject:** {n_fail}/{n_total} hypotheses")
        lines.append(f"- **Insufficient data:** {n_insuf}/{n_total} hypotheses")
        lines.append("")
        lines.append(
            f"*All p-values corrected using Benjamini-Hochberg FDR at alpha={_ALPHA}.*"
        )
        lines.append("")

        return "\n".join(lines)

    @staticmethod
    def _fmt_f(value: Optional[float], decimals: int = 4) -> str:
        if value is None:
            return "N/A"
        return f"{value:.{decimals}f}"

    @staticmethod
    def _fmt_pct(value: Optional[float], decimals: int = 1) -> str:
        if value is None:
            return "N/A"
        return f"{value * 100:.{decimals}f}%"


# =========================================================================
# MonteCarloAnalyzer
# =========================================================================

class MonteCarloAnalyzer:
    """Permutation-based Monte Carlo analysis of trade sequences.

    Shuffles the order of trades to build a null distribution of key
    performance metrics, then compares the observed (sequential) metric
    against that distribution.

    Parameters
    ----------
    seed : int
        Random seed for reproducibility.
    """

    def __init__(self, seed: int = 42) -> None:
        self.seed = seed

    def run_simulation(
        self,
        trades: Sequence[Dict[str, Any]],
        n_sims: int = 10_000,
    ) -> Dict[str, Any]:
        """Run Monte Carlo permutation analysis.

        Parameters
        ----------
        trades : sequence of dict
            Each dict must have at least a ``'pnl'`` key (float).  Optional:
            ``'return_r'`` (risk-normalised return).
        n_sims : int
            Number of random permutations (default 10 000).

        Returns
        -------
        dict
            observed_sharpe, observed_max_dd, observed_total_pnl,
            simulated_sharpes (ndarray), simulated_max_dds (ndarray),
            sharpe_p_value, max_dd_p_value, n_sims.
        """
        empty = {
            "observed_sharpe": None,
            "observed_max_dd": None,
            "observed_total_pnl": None,
            "simulated_sharpes": np.array([]),
            "simulated_max_dds": np.array([]),
            "sharpe_p_value": None,
            "max_dd_p_value": None,
            "n_sims": 0,
        }
        if not trades:
            return empty

        pnls = np.array(
            [t.get("pnl", t.get("return_r", 0.0)) for t in trades],
            dtype=np.float64,
        )
        if len(pnls) < 2:
            return empty

        obs_sharpe = self._sharpe(pnls)
        obs_max_dd = self._max_drawdown(pnls)
        obs_total = float(pnls.sum())

        rng = np.random.RandomState(self.seed)
        sim_sharpes = np.empty(n_sims, dtype=np.float64)
        sim_max_dds = np.empty(n_sims, dtype=np.float64)

        for i in range(n_sims):
            shuffled = rng.permutation(pnls)
            sim_sharpes[i] = self._sharpe(shuffled)
            sim_max_dds[i] = self._max_drawdown(shuffled)

        sharpe_p = (
            float((sim_sharpes >= obs_sharpe).mean())
            if not np.isnan(obs_sharpe)
            else None
        )
        dd_p = (
            float((sim_max_dds <= obs_max_dd).mean())
            if not np.isnan(obs_max_dd)
            else None
        )

        return {
            "observed_sharpe": obs_sharpe,
            "observed_max_dd": obs_max_dd,
            "observed_total_pnl": obs_total,
            "simulated_sharpes": sim_sharpes,
            "simulated_max_dds": sim_max_dds,
            "sharpe_p_value": sharpe_p,
            "max_dd_p_value": dd_p,
            "n_sims": n_sims,
        }

    @staticmethod
    def _sharpe(pnls: np.ndarray) -> float:
        """Annualised Sharpe ratio (assuming ~252 trading days)."""
        if len(pnls) < 2:
            return float("nan")
        std = pnls.std(ddof=1)
        if std == 0:
            return float("nan")
        return float(pnls.mean() / std * math.sqrt(252))

    @staticmethod
    def _max_drawdown(pnls: np.ndarray) -> float:
        """Maximum drawdown from a P&L series (fraction of peak equity)."""
        if len(pnls) == 0:
            return float("nan")
        equity = np.cumsum(pnls)
        peak = np.maximum.accumulate(equity)
        drawdown = peak - equity
        with np.errstate(divide="ignore", invalid="ignore"):
            dd_pct = np.where(peak > 0, drawdown / peak, 0.0)
        return float(np.max(dd_pct))


# =========================================================================
# AttributionAnalyzer
# =========================================================================

class AttributionAnalyzer:
    """Decompose trade-level P&L into contributions from each LIT component.

    Components
    ----------
    - **sweep_signal**: trade followed a liquidity sweep
    - **fvg_confluence**: entry at an FVG zone
    - **ob_confluence**: entry at an order block
    - **kill_zone_timing**: trade during a kill zone
    - **choch_confirmation**: CHoCH present before entry
    - **full_cycle**: complete inducement cycle active

    Each trade's P&L is attributed proportionally to the active components.
    """

    COMPONENTS: Tuple[str, ...] = (
        "sweep_signal",
        "fvg_confluence",
        "ob_confluence",
        "kill_zone_timing",
        "choch_confirmation",
        "full_cycle",
    )

    def decompose(
        self,
        trades: Sequence[Dict[str, Any]],
        detector_results: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Attribute aggregate P&L to each strategy component.

        Parameters
        ----------
        trades : sequence of dict
            Each trade dict should contain:
            - ``'pnl'`` (float): trade profit/loss
            - ``'entry_bar_idx'`` (int): bar index of entry
            - ``'entry_timestamp'`` (pd.Timestamp or str, optional)
            - ``'components'`` (dict, optional): pre-tagged boolean flags.
        detector_results : dict
            Detector outputs from ``_run_detectors``.

        Returns
        -------
        dict
            total_pnl, component_pnl, component_trade_count,
            component_avg_pnl, n_trades.
        """
        empty_result = {
            "total_pnl": 0.0,
            "component_pnl": {c: 0.0 for c in self.COMPONENTS},
            "component_trade_count": {c: 0 for c in self.COMPONENTS},
            "component_avg_pnl": {c: 0.0 for c in self.COMPONENTS},
            "n_trades": 0,
        }
        if not trades:
            return empty_result

        # Build lookup indices
        sweep_bars = set()
        for sw in detector_results.get("sweeps", []):
            for offset in range(11):
                sweep_bars.add(sw.sweep_bar_index + offset)

        fvg_zones = [
            (fvg.candle3_idx, fvg.candle3_idx + 100)
            for fvg in detector_results.get("fvgs", [])
        ]
        ob_zones = [
            (ob.created_at, ob.created_at + 200)
            for ob in detector_results.get("order_blocks", [])
        ]
        choch_bars = set()
        for b in detector_results.get("structure_breaks", []):
            if b.break_type == "choch":
                for offset in range(11):
                    choch_bars.add(b.break_bar_idx + offset)

        comp_pnl = {c: 0.0 for c in self.COMPONENTS}
        comp_count = {c: 0 for c in self.COMPONENTS}
        total_pnl = 0.0

        for trade in trades:
            pnl = trade.get("pnl", 0.0)
            total_pnl += pnl
            entry_idx = trade.get("entry_bar_idx", -1)

            components = trade.get("components")
            if components is None:
                components = self._auto_tag(
                    entry_idx, trade, sweep_bars, fvg_zones, ob_zones, choch_bars
                )

            active = [c for c in self.COMPONENTS if components.get(c, False)]
            if not active:
                continue

            share = pnl / len(active)
            for comp in active:
                comp_pnl[comp] += share
                comp_count[comp] += 1

        comp_avg = {
            c: comp_pnl[c] / comp_count[c] if comp_count[c] > 0 else 0.0
            for c in self.COMPONENTS
        }

        return {
            "total_pnl": round(total_pnl, 6),
            "component_pnl": {k: round(v, 6) for k, v in comp_pnl.items()},
            "component_trade_count": comp_count,
            "component_avg_pnl": {k: round(v, 6) for k, v in comp_avg.items()},
            "n_trades": len(trades),
        }

    def _auto_tag(
        self,
        entry_idx: int,
        trade: Dict[str, Any],
        sweep_bars: set,
        fvg_zones: list,
        ob_zones: list,
        choch_bars: set,
    ) -> Dict[str, bool]:
        """Automatically tag components based on bar index proximity."""
        tags: Dict[str, bool] = {c: False for c in self.COMPONENTS}
        if entry_idx < 0:
            return tags

        tags["sweep_signal"] = entry_idx in sweep_bars

        for start, end in fvg_zones:
            if start <= entry_idx <= end:
                tags["fvg_confluence"] = True
                break

        for start, end in ob_zones:
            if start <= entry_idx <= end:
                tags["ob_confluence"] = True
                break

        ts = trade.get("entry_timestamp")
        if ts is not None:
            if not isinstance(ts, pd.Timestamp):
                ts = pd.Timestamp(ts)
            tags["kill_zone_timing"] = _is_in_kill_zone(ts)

        tags["choch_confirmation"] = entry_idx in choch_bars

        tags["full_cycle"] = (
            tags["sweep_signal"]
            and tags["choch_confirmation"]
            and (tags["fvg_confluence"] or tags["ob_confluence"])
        )

        return tags
