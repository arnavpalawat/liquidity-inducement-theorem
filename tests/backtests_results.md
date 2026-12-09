# LIT Backtesting Results

> **Status:** Template -- all data values are placeholders pending backtest execution.
>
> **Generated:** [TBD - Run backtest to populate]
>
> **Instrument:** EURUSD | **Timeframe:** M5 | **Period:** 6 months

---

## 1. Executive Summary

Does LIT produce a statistically significant, economically meaningful edge over naive benchmarks after transaction costs?

| Strategy | Win Rate | Profit Factor | Sharpe Ratio | Max Drawdown | Expectancy (R) |
|---|---|---|---|---|---|
| **LIT ISR (Full)** | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| LIT (Model A Only) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| LIT (Model B Only) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Random Entry | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| MA Crossover (20/50) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Naive Sweep Reversal | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Traditional S&R | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |

**Bottom-line verdict:** [TBD - Run backtest to populate]

---

## 2. Individual Claim Results (Phase 2)

Each LIT claim is tested as an independent, falsifiable hypothesis. A claim must achieve p < 0.05 with an economically meaningful effect size to be considered supported.

### H2.1 -- Liquidity Pools Form at Predictable Locations

| Field | Value |
|---|---|
| **Hypothesis** | Stop-loss clusters concentrate at swing H/L, equal H/L, round numbers, and session extremes |
| **H0** | Stop-loss clusters are uniformly distributed across price levels |
| **Test** | Reversal density ratio at pool levels vs. random control levels (chi-squared) |
| **Test Statistic** | [TBD - Run backtest to populate] |
| **p-value** | [TBD - Run backtest to populate] |
| **Effect Size** | [TBD - Run backtest to populate] |
| **Sample Size** | [TBD - Run backtest to populate] |
| **Verdict** | [TBD - Run backtest to populate] |

### H2.2 -- Price Reverses After Sweeping Liquidity Pools

| Field | Value |
|---|---|
| **Hypothesis** | Post-sweep price shows a statistically significant reversal bias |
| **H0** | Post-sweep price movement is indistinguishable from post-non-sweep movement |
| **Test** | Mean/median return at +5/+10/+20/+50/+100 bars; t-test, Mann-Whitney U |
| **Test Statistic** | [TBD - Run backtest to populate] |
| **p-value** | [TBD - Run backtest to populate] |
| **Effect Size (Cohen's d)** | [TBD - Run backtest to populate] |
| **Sample Size (sweep events)** | [TBD - Run backtest to populate] |
| **Verdict** | [TBD - Run backtest to populate] |

### H2.3 -- FVGs Get Filled and Provide Reaction Zones

| Field | Value |
|---|---|
| **Hypothesis** | FVGs are filled at a rate significantly above random, and price reacts at FVG levels |
| **H0** | Price is equally likely to react at FVG levels as at random price levels |
| **Test** | Fill rate comparison + Wilcoxon signed-rank on bounce magnitude |
| **Test Statistic** | [TBD - Run backtest to populate] |
| **p-value** | [TBD - Run backtest to populate] |
| **Effect Size** | [TBD - Run backtest to populate] |
| **Fill Rate (10/50/100/500 bars)** | [TBD - Run backtest to populate] |
| **Verdict** | [TBD - Run backtest to populate] |

### H2.4 -- Order Blocks Provide High-Probability Reaction Zones

| Field | Value |
|---|---|
| **Hypothesis** | Order blocks produce statistically significant bounces vs. random zones |
| **H0** | Price reaction at order blocks is indistinguishable from reaction at random zones |
| **Test** | Bounce rate + magnitude at first retest vs. control zones |
| **Test Statistic** | [TBD - Run backtest to populate] |
| **p-value** | [TBD - Run backtest to populate] |
| **Effect Size** | [TBD - Run backtest to populate] |
| **Bounce Rate** | [TBD - Run backtest to populate] |
| **Verdict** | [TBD - Run backtest to populate] |

### H2.5 -- Kill Zone Timing Increases Setup Reliability

| Field | Value |
|---|---|
| **Hypothesis** | Patterns during kill zones have higher reversal rates than off-session |
| **H0** | Sweep-reversal patterns have equal probability of success regardless of time of day |
| **Test** | Reversal rate by session; ANOVA / Kruskal-Wallis |
| **Test Statistic** | [TBD - Run backtest to populate] |
| **p-value** | [TBD - Run backtest to populate] |
| **Effect Size** | [TBD - Run backtest to populate] |
| **KZ Reversal Rate vs. Off-Session** | [TBD - Run backtest to populate] |
| **Verdict** | [TBD - Run backtest to populate] |

### H2.6 -- CHoCH After Sweep Signals True Reversal

| Field | Value |
|---|---|
| **Hypothesis** | CHoCH events preceded by a sweep produce larger, more reliable trend reversals |
| **H0** | CHoCH events are equally reliable regardless of prior sweep |
| **Test** | Mean continuation: sweep-preceded vs. non-sweep-preceded CHoCH; Welch's t-test |
| **Test Statistic** | [TBD - Run backtest to populate] |
| **p-value** | [TBD - Run backtest to populate] |
| **Effect Size (Cohen's d)** | [TBD - Run backtest to populate] |
| **Sample Size** | [TBD - Run backtest to populate] |
| **Verdict** | [TBD - Run backtest to populate] |

### H2.7 -- The Full Inducement Cycle Has an Edge

| Field | Value |
|---|---|
| **Hypothesis** | The combined sweep -> CHoCH -> OB/FVG entry pattern has positive expectancy after costs |
| **H0** | The combined pattern performs no better than random entry with same risk management |
| **Test** | Expectancy, profit factor, Sharpe vs. matched random entries |
| **Test Statistic** | [TBD - Run backtest to populate] |
| **p-value** | [TBD - Run backtest to populate] |
| **Effect Size** | [TBD - Run backtest to populate] |
| **Expectancy (R)** | [TBD - Run backtest to populate] |
| **Verdict** | [TBD - Run backtest to populate] |

### Phase 2 Summary

| Hypothesis | H0 | Test Stat | p-value | Effect Size | Verdict |
|---|---|---|---|---|---|
| H2.1 Liquidity Pool Predictability | Uniform distribution | [TBD] | [TBD] | [TBD] | [TBD] |
| H2.2 Post-Sweep Reversal | No reversal bias | [TBD] | [TBD] | [TBD] | [TBD] |
| H2.3 FVG Fill & Reaction | Random reaction | [TBD] | [TBD] | [TBD] | [TBD] |
| H2.4 Order Block Reaction | Random reaction | [TBD] | [TBD] | [TBD] | [TBD] |
| H2.5 Kill Zone Timing | No time-of-day effect | [TBD] | [TBD] | [TBD] | [TBD] |
| H2.6 CHoCH After Sweep | No sweep dependency | [TBD] | [TBD] | [TBD] | [TBD] |
| H2.7 Full Inducement Cycle | No edge vs. random | [TBD] | [TBD] | [TBD] | [TBD] |

**Claims supported:** [TBD] / 7
**Multiple comparison correction applied:** Benjamini-Hochberg (FDR = 0.05)

---

## 3. Strategy Performance

### 3.1 In-Sample Results (Training Period)

**Period:** [TBD - Run backtest to populate]
**Bars:** [TBD - Run backtest to populate]

| Metric | LIT ISR | LIT Model A | LIT Model B | Random | MA Cross | Naive Sweep | Trad S&R |
|---|---|---|---|---|---|---|---|
| Total Trades | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Win Rate | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Avg Win (R) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Avg Loss (R) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Profit Factor | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Expectancy (R) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Sharpe Ratio | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Sortino Ratio | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Calmar Ratio | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Max Drawdown (%) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Max DD Duration | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Longest Win Streak | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Longest Loss Streak | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Avg Trade Duration | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |

#### Monthly Returns (In-Sample)

| Month | LIT ISR | LIT Model A | LIT Model B | Random | MA Cross | Naive Sweep | Trad S&R |
|---|---|---|---|---|---|---|---|
| Month 1 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Month 2 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Month 3 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Month 4 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Month 5 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Month 6 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |

### 3.2 Out-of-Sample Results (Test Period)

**Period:** [TBD - Run backtest to populate]
**Bars:** [TBD - Run backtest to populate]

| Metric | LIT ISR | LIT Model A | LIT Model B | Random | MA Cross | Naive Sweep | Trad S&R |
|---|---|---|---|---|---|---|---|
| Total Trades | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Win Rate | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Avg Win (R) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Avg Loss (R) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Profit Factor | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Expectancy (R) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Sharpe Ratio | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Sortino Ratio | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Calmar Ratio | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Max Drawdown (%) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Max DD Duration | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Longest Win Streak | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Longest Loss Streak | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Avg Trade Duration | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |

### 3.3 IS vs. OOS Degradation Analysis

| Metric | IS Value | OOS Value | Degradation (%) | Acceptable? |
|---|---|---|---|---|
| Sharpe Ratio | [TBD] | [TBD] | [TBD] | [TBD] (<30% = OK) |
| Win Rate | [TBD] | [TBD] | [TBD] | [TBD] (<5pp = OK) |
| Profit Factor | [TBD] | [TBD] | [TBD] | [TBD] (>1.0 = OK) |
| Expectancy (R) | [TBD] | [TBD] | [TBD] | [TBD] (>0 = OK) |
| Max Drawdown | [TBD] | [TBD] | [TBD] | [TBD] |

**Overfitting assessment:** [TBD - Run backtest to populate]

---

## 4. Setup-Level Breakdown

### 4.1 Performance by Setup Type

| Setup Type | Trades | Win Rate | Avg Win (R) | Avg Loss (R) | Expectancy (R) | Profit Factor |
|---|---|---|---|---|---|---|
| Judas Swing (Asian Sweep) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Equal High/Low Trap | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| PDH/PDL Sweep | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Session High/Low Sweep | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Round Number Sweep | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Internal Sweep (Continuation) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |

### 4.2 Performance by Session

| Session | Trades | Win Rate | Expectancy (R) | Profit Factor | Avg Trade Duration |
|---|---|---|---|---|---|
| London Kill Zone (07:00-10:00 UTC) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| NY Kill Zone (12:00-15:00 UTC) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| London Close KZ (15:00-17:00 UTC) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Asian Session (00:00-08:00 UTC) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Off-Hours | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |

### 4.3 Performance by Day of Week

| Day | Trades | Win Rate | Expectancy (R) | Profit Factor | Notes |
|---|---|---|---|---|---|
| Monday | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Tuesday | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Wednesday | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Thursday | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Friday | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |

### 4.4 Performance by Entry Model

| Entry Model | Description | Trades | Win Rate | Expectancy (R) | Profit Factor |
|---|---|---|---|---|---|
| Model A | OB 50% retracement entry | [TBD] | [TBD] | [TBD] | [TBD] |
| Model B | FVG edge entry | [TBD] | [TBD] | [TBD] | [TBD] |
| Model C | FVG 50% (CE) entry | [TBD] | [TBD] | [TBD] | [TBD] |

---

## 5. Robustness Analysis

### 5.1 Monte Carlo Simulation Results

**Method:** Reshuffle OOS trade order 10,000 times; compute equity curve, max drawdown, and final return for each shuffle.

| Metric | Mean | Median | 5th Percentile | 95th Percentile |
|---|---|---|---|---|
| Final Return (%) | [TBD] | [TBD] | [TBD] | [TBD] |
| Max Drawdown (%) | [TBD] | [TBD] | [TBD] | [TBD] |
| Sharpe Ratio | [TBD] | [TBD] | [TBD] | [TBD] |

#### Probability of Ruin

| Ruin Threshold | Probability | Assessment |
|---|---|---|
| -20% drawdown | [TBD - Run backtest to populate] | [TBD] |
| -30% drawdown | [TBD - Run backtest to populate] | [TBD] |
| -50% drawdown | [TBD - Run backtest to populate] | [TBD] |

### 5.2 Parameter Perturbation Summary

**Method:** Perturb each optimal parameter by +/-10%, +/-20%, +/-30% and re-run OOS backtest.

| Parameter | Optimal Value | +/-10% Sharpe | +/-20% Sharpe | +/-30% Sharpe | Fragile? |
|---|---|---|---|---|---|
| Swing Lookback | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Equal Level Tolerance | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Sweep Min Exceed (pips) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Sweep Max Bars to Close | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| FVG Min Gap (ATR mult) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| OB Displacement (ATR mult) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Displacement Body Min (ATR) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| SL Buffer (ATR mult) | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| TP R-Multiple | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |

**Overall fragility assessment:** [TBD - Run backtest to populate]

### 5.3 Cost Sensitivity Analysis

**Method:** Re-run OOS backtest with spread/slippage multiplied by increasing factors.

| Cost Level | Spread Mult | Slippage Mult | Net Return (%) | Sharpe | Profit Factor | Still Profitable? |
|---|---|---|---|---|---|---|
| Baseline | 1.0x | 1.0x | [TBD] | [TBD] | [TBD] | [TBD] |
| Moderate | 1.5x | 1.5x | [TBD] | [TBD] | [TBD] | [TBD] |
| High | 2.0x | 2.0x | [TBD] | [TBD] | [TBD] | [TBD] |
| Extreme | 3.0x | 3.0x | [TBD] | [TBD] | [TBD] | [TBD] |

**Breakeven spread:** [TBD - Run backtest to populate] pips
**Assessment:** [TBD - At what cost level does the edge vanish?]

### 5.4 Walk-Forward Efficiency

| Window | IS Period | OOS Period | IS Sharpe | OOS Sharpe | WFE | Params Stable? |
|---|---|---|---|---|---|---|
| Window 1 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Window 2 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Window 3 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Window 4 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Window 5 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| Window 6 | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] | [TBD] |
| **Average** | -- | -- | [TBD] | [TBD] | [TBD] | [TBD] |

**WFE threshold:** >0.5 = acceptable, <0.3 = likely overfit
**Parameter stability:** [TBD - <20% variation across windows = robust]

---

## 6. Attribution Analysis

### 6.1 Component Contribution

**Method:** Ablation study -- remove each LIT component one at a time and measure performance impact on OOS data.

| LIT Component | With Component (Sharpe) | Without Component (Sharpe) | Contribution (%) | Verdict |
|---|---|---|---|---|
| HTF Bias Filter | [TBD] | [TBD] | [TBD] | [TBD] |
| Kill Zone Timing | [TBD] | [TBD] | [TBD] | [TBD] |
| OB/FVG Entry Precision | [TBD] | [TBD] | [TBD] | [TBD] |
| Sweep Requirement | [TBD] | [TBD] | [TBD] | [TBD] |
| Inducement Veto | [TBD] | [TBD] | [TBD] | [TBD] |
| CHoCH Confirmation | [TBD] | [TBD] | [TBD] | [TBD] |

### 6.2 Is the Edge from LIT or from Risk Management?

| Test | Sharpe | Win Rate | Profit Factor | Conclusion |
|---|---|---|---|---|
| Full LIT Strategy | [TBD] | [TBD] | [TBD] | Baseline |
| Random Entry + LIT Risk Management | [TBD] | [TBD] | [TBD] | [TBD] |
| LIT Signal + Inverted Direction | [TBD] | [TBD] | [TBD] | [TBD] |
| LIT Signal + No Stop Loss | [TBD] | [TBD] | [TBD] | [TBD] |
| LIT Signal + Trailing Stop | [TBD] | [TBD] | [TBD] | [TBD] |

**Key question:** If random entry with the same risk management is also profitable, the edge is in risk management, not in LIT signal selection.

**Answer:** [TBD - Run backtest to populate]

### 6.3 Confluence Score Analysis

| Confluence Score (conditions met) | Trades | Win Rate | Expectancy (R) | Assessment |
|---|---|---|---|---|
| 3 of 7 conditions | [TBD] | [TBD] | [TBD] | [TBD] |
| 4 of 7 conditions | [TBD] | [TBD] | [TBD] | [TBD] |
| 5 of 7 conditions | [TBD] | [TBD] | [TBD] | [TBD] |
| 6 of 7 conditions | [TBD] | [TBD] | [TBD] | [TBD] |
| 7 of 7 conditions | [TBD] | [TBD] | [TBD] | [TBD] |

**Correlation between confluence and performance:** [TBD - Run backtest to populate]

---

## 7. LIT Component Verdicts

Summary of evidence for each core LIT concept after all testing phases.

| Concept | Claim | Evidence Rating | Statistical Significance | Practical Impact | Notes |
|---|---|---|---|---|---|
| Liquidity pools at swing points | Stops cluster predictably | [TBD] | [TBD] | [TBD] | Phase 2.1 results |
| Post-sweep reversal | Price reverses after sweep | [TBD] | [TBD] | [TBD] | Phase 2.2 results |
| FVG fill and reaction | FVGs provide reliable entries | [TBD] | [TBD] | [TBD] | Phase 2.3 results |
| Order block reaction | OBs provide reliable entries | [TBD] | [TBD] | [TBD] | Phase 2.4 results |
| Kill zone timing | Session timing improves reliability | [TBD] | [TBD] | [TBD] | Phase 2.5 results |
| CHoCH after sweep | Structural shift confirms reversal | [TBD] | [TBD] | [TBD] | Phase 2.6 results |
| Full inducement cycle | Combined setup has edge | [TBD] | [TBD] | [TBD] | Phase 2.7 results |
| Inducement veto | Avoiding inducement zones improves results | [TBD] | [TBD] | [TBD] | Ablation study |
| HTF bias alignment | Trend filter adds value | [TBD] | [TBD] | [TBD] | Ablation study |

**Evidence rating scale:** Strong (p < 0.01, large effect), Moderate (p < 0.05, medium effect), Weak (p < 0.10), None (p >= 0.10 or negative effect)

---

## 8. Conclusions

### 8.1 Does LIT Beat Random Entry with the Same Risk Management?

[TBD - Run backtest to populate]

This is the single most important question. If the answer is no, LIT does not provide a statistically detectable edge beyond the discipline of consistent risk management.

- **Statistical test:** [TBD]
- **p-value:** [TBD]
- **Effect size:** [TBD]
- **Verdict:** [TBD]

### 8.2 Which Components Actually Contribute?

[TBD - Run backtest to populate]

Based on the ablation analysis (Section 6), rank each LIT component by its marginal contribution to overall strategy performance:

1. [TBD - Component with largest contribution]
2. [TBD]
3. [TBD]
4. [TBD]
5. [TBD]

Components with negative or negligible contribution (candidates for removal):
- [TBD]

### 8.3 Recommended Configuration

Based on robustness analysis and walk-forward validation, the recommended LIT configuration is:

| Parameter | Recommended Value | Rationale |
|---|---|---|
| HTF Bias | [TBD] | [TBD] |
| Swing Lookback | [TBD] | [TBD] |
| Sweep Min Exceed | [TBD] | [TBD] |
| Entry Model | [TBD] | [TBD] |
| TP Method | [TBD] | [TBD] |
| Kill Zone Filter | [TBD] | [TBD] |
| Day-of-Week Filter | [TBD] | [TBD] |
| Risk per Trade | [TBD] | [TBD] |

### 8.4 Limitations and Caveats

1. **Data limitations:** [TBD - Synthetic vs. real data, data period, instruments tested]
2. **Lookahead bias risk:** [TBD - Canary check results, any identified leaks]
3. **Survivorship bias:** [TBD - Were failed strategies reported?]
4. **Transaction cost assumptions:** [TBD - Are cost models realistic for the target broker/execution venue?]
5. **Market regime dependency:** [TBD - Does LIT only work in certain regimes?]
6. **Sample size concerns:** [TBD - Are there enough trades for statistical power?]
7. **Multiple comparison problem:** [TBD - How many parameter combinations were tested? Correction applied?]
8. **Crowding risk:** [TBD - If many traders use the same levels, does the edge erode?]
9. **Execution gap:** [TBD - Backtest vs. live execution differences]
10. **Generalizability:** [TBD - Does the strategy generalize across instruments and time periods?]

---

> **Note:** All `[TBD]` values will be populated automatically when the full backtest pipeline is executed via `src.main.run_full_backtest()`. No results should be manually inserted -- all numbers must come from reproducible, version-controlled code with fixed random seeds.
