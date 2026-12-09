# LIT Rigorous Backtest Plan

**Objective:** Produce the first statistically rigorous, algorithmically reproducible backtest of the Liquidity Inducement Theorem. Every claim LIT makes gets tested in isolation and in combination. Results must be publishable-quality: large sample sizes, out-of-sample validation, benchmark comparisons, and full transaction cost modeling.

---

## Phase 0 — Data Infrastructure

### 0.1 Data Acquisition
- Obtain minute-level (M1) OHLCV data for all test instruments across a minimum of 10 years (2014-2024)
- **Tier 1 instruments** (primary test universe): EUR/USD, GBP/USD, USD/JPY, GBP/JPY
- **Tier 2 instruments** (cross-validation): AUD/USD, EUR/GBP, USD/CAD, NZD/USD
- **Futures** (regime comparison): ES (E-mini S&P 500), NQ (E-mini NASDAQ 100), GC (Gold)
- **Crypto** (high-volatility stress test): BTC/USD daily + hourly
- Source from reputable providers: Dukascopy (forex tick data), Yahoo Finance / Databento (futures), exchange APIs (crypto)

### 0.2 Data Quality Pipeline
- Detect and handle gaps, missing bars, weekend/holiday gaps, and daylight saving time shifts
- Normalize timestamps to UTC across all instruments
- Validate OHLC integrity (High >= Open/Close, Low <= Open/Close, Volume >= 0)
- Flag and log anomalous bars (spread > 5x ATR, volume = 0 during active session)
- Store cleaned data in a standardized format (Parquet or HDF5) with metadata

### 0.3 Session & Timezone Labeling
- Label every bar with its trading session: Asian (00:00-08:00 UTC), London (08:00-16:00 UTC), New York (13:00-22:00 UTC), overlap zones
- Compute and store session-level OHLC (Asian range high/low, London range, NY range)
- Label previous-day high (PDH), previous-day low (PDL), previous-week high/low, previous-month high/low for every bar
- Label kill zones: London KZ (07:00-10:00 UTC), NY KZ (12:00-15:00 UTC), London Close KZ (15:00-17:00 UTC)

### 0.4 Train/Test Split
- **In-sample (IS):** 2014-2019 (6 years) — used for rule development and parameter calibration
- **Out-of-sample (OOS):** 2020-2022 (3 years) — held out, touched only once for final validation
- **Walk-forward (WF):** 2023-2024 (2 years) — rolling 6-month train / 3-month test windows
- Never look at OOS data during development. Period.

**Commits at this phase:**
1. Data download scripts per instrument
2. Data cleaning and validation pipeline
3. Session/timezone labeling module
4. PDH/PDL/PWH/PWL computation
5. Kill zone labeling
6. Train/test split configuration and data partitioning
7. Data quality report generation (stats, gap counts, anomaly logs)
8. Unit tests for every data transformation

---

## Phase 1 — Structural Primitives

Build the atomic detection algorithms that all LIT setups depend on. Each primitive is tested independently before composition.

### 1.1 Swing Point Detection
- Implement swing high/low detection with configurable lookback (default: 5 bars left, 5 bars right)
- Test sensitivity to lookback parameter (3, 5, 10, 20 bars)
- Validate against manual markup on 500 randomly sampled chart segments
- Output: timestamp, price, type (swing high / swing low), strength (number of bars confirming)

### 1.2 Equal Highs / Equal Lows Detection
- Define "equal" as within a configurable tolerance (default: ATR(14) * 0.1)
- Detect clusters of 2+ swing highs or swing lows within tolerance
- Test tolerance sensitivity: 0.05x, 0.1x, 0.15x, 0.2x ATR
- Log false positive rate against random price data (permutation test)

### 1.3 Liquidity Pool Mapping
- **Buy-Side Liquidity (BSL):** All swing highs, equal highs, PDH, session highs, round numbers above price
- **Sell-Side Liquidity (SSL):** All swing lows, equal lows, PDL, session lows, round numbers below price
- Rank pools by recency, number of touches, and proximity
- For each pool, track: creation time, number of touches, distance from current price, swept (yes/no), sweep time

### 1.4 Liquidity Sweep Detection
- Define sweep: price exceeds a liquidity level by at least X pips (configurable) then closes back inside within Y bars (configurable)
- Test parameter grid: X = {0.5, 1, 2, 5} pips; Y = {1, 3, 5, 10} bars
- Classify sweep type: wick sweep (single bar), multi-bar sweep, aggressive sweep (displacement follows immediately)
- Measure: How often do identified liquidity levels get swept? (hit rate)
- Measure: After a sweep, what is the distribution of subsequent price movement? (reversal depth, reversal probability at 10/20/50/100 bars)

### 1.5 Fair Value Gap (FVG) Detection
- Three-candle pattern: gap between candle 1 high and candle 3 low (bearish) or candle 1 low and candle 3 high (bullish)
- Minimum gap size filter: configurable (default: ATR(14) * 0.25)
- Track FVG lifecycle: creation, partial fill, full fill, invalidation
- Measure: FVG fill rate at 10/20/50/100/200 bars post-creation
- Measure: Price reaction at FVG (bounce rate, mean bounce magnitude)

### 1.6 Order Block Detection
- Identify the last opposing candle before a displacement move
- Displacement threshold: minimum 2x ATR body size with minimal overlap
- Track OB lifecycle: creation, first retest, mitigation, invalidation
- Measure: OB retest rate, bounce rate at retest, mean reaction magnitude

### 1.7 Break of Structure (BOS) & Change of Character (CHoCH)
- BOS: price closes beyond a swing high (bullish) or swing low (bearish) in the direction of the existing trend
- CHoCH: first BOS in the opposing direction (trend reversal signal)
- Require the swing being broken to be a confirmed swing point from 1.1
- Track: BOS accuracy (does price continue?), CHoCH accuracy (does trend actually reverse?)

### 1.8 Displacement Detection
- Large-bodied candle or consecutive candles with > 1.5x ATR range, minimal wicks, same direction
- Must leave an FVG (1.5) in its wake to qualify
- Classify: weak (1.5-2x ATR), moderate (2-3x ATR), strong (3x+ ATR)

**Commits at this phase:**
1. Swing point detection algorithm + unit tests
2. Equal highs/lows detection + tolerance sensitivity analysis
3. Liquidity pool mapper + ranking system
4. Liquidity sweep detector + parameter grid tests
5. FVG detection + lifecycle tracking
6. Order block detection + lifecycle tracking
7. BOS/CHoCH detection + accuracy measurement
8. Displacement detection + classification
9. Integration tests: primitives chained together on sample data
10. Visual validation tool: overlay detections on candlestick charts for spot-checking

---

## Phase 2 — Individual Claim Testing

Test each LIT claim as an independent, falsifiable hypothesis. This is NOT about trading yet — it's about whether the underlying market phenomena exist.

### 2.1 Hypothesis: Liquidity Pools Form at Predictable Locations
- **H0:** Stop-loss clusters are uniformly distributed across price levels
- **H1:** Stop-loss clusters concentrate at swing highs/lows, equal highs/lows, round numbers, and session extremes
- **Method:** For each identified liquidity pool, measure the density of subsequent price reversals at that level vs. random control levels
- **Metric:** Reversal density ratio (pool levels vs. random levels), chi-squared test
- **Sample:** All instruments, full in-sample period
- **Pass criterion:** Statistically significant (p < 0.01) concentration of reversals at pool levels

### 2.2 Hypothesis: Price Reverses After Sweeping Liquidity Pools
- **H0:** Post-sweep price movement is indistinguishable from post-non-sweep movement
- **H1:** Post-sweep price shows a statistically significant reversal bias
- **Method:** For every detected sweep, measure price change at +5, +10, +20, +50, +100 bars post-sweep. Compare to a matched control sample (same instrument, same session, same volatility, but no sweep)
- **Metric:** Mean return, median return, reversal rate (% that move > 1 ATR in the opposing direction), t-test, Mann-Whitney U test
- **Sample:** Minimum 2,000 sweep events across all instruments
- **Pass criterion:** Statistically significant reversal bias (p < 0.05) with economically meaningful effect size (Cohen's d > 0.2)

### 2.3 Hypothesis: FVGs Get Filled and Provide Reaction Zones
- **H0:** Price is equally likely to react at FVG levels as at random price levels
- **H1:** FVGs are filled at a rate significantly above random, and price reacts (bounces) at FVG levels
- **Method:** Track all FVGs. Measure fill rate at 10/50/100/500 bars. At fill, measure subsequent 10/20/50-bar price reaction. Compare to control zones (same size, random placement)
- **Metric:** Fill rate, bounce rate at fill, bounce magnitude, Wilcoxon signed-rank test
- **Pass criterion:** Fill rate significantly above random (p < 0.01), positive bounce rate and magnitude

### 2.4 Hypothesis: Order Blocks Provide High-Probability Reaction Zones
- **H0:** Price reaction at order blocks is indistinguishable from reaction at random zones
- **H1:** Order blocks produce statistically significant bounces
- **Method:** Track all order blocks. At first retest, measure price reaction over 10/20/50 bars. Compare to control zones
- **Metric:** Bounce rate, bounce magnitude, profit factor if traded as entries
- **Pass criterion:** Bounce rate > 55% with magnitude > 0.5 ATR, p < 0.05

### 2.5 Hypothesis: Kill Zone Timing Increases Setup Reliability
- **H0:** Sweep-reversal patterns have equal probability of success regardless of time of day
- **H1:** Patterns during kill zones (London KZ, NY KZ) have higher reversal rates
- **Method:** Stratify all sweep events by session. Compare reversal rates and magnitudes across sessions
- **Metric:** Reversal rate by session, ANOVA or Kruskal-Wallis test
- **Pass criterion:** Kill zone reversal rate significantly higher (p < 0.05) than off-session rate

### 2.6 Hypothesis: CHoCH After Sweep Signals True Reversal
- **H0:** CHoCH events are equally reliable regardless of prior sweep
- **H1:** CHoCH events preceded by a liquidity sweep produce larger and more reliable trend reversals
- **Method:** Classify CHoCH events by whether a liquidity sweep occurred within N bars prior. Compare post-CHoCH price movement
- **Metric:** Mean continuation after CHoCH (sweep-preceded vs. non-sweep-preceded), Welch's t-test
- **Pass criterion:** Sweep-preceded CHoCH shows significantly better continuation (p < 0.05)

### 2.7 Hypothesis: The Full Inducement Cycle (Sweep → CHoCH → OB/FVG Entry) Has an Edge
- **H0:** The combined pattern performs no better than random entry with same risk management
- **H1:** The combined pattern has positive expectancy after costs
- **Method:** Identify all events where: (1) liquidity pool exists, (2) price sweeps it, (3) CHoCH or BOS occurs on LTF, (4) FVG or OB forms. Simulate entry at OB/FVG, stop beyond sweep, target next liquidity pool. Compare to random entries matched for time, session, and risk parameters
- **Metric:** Expectancy per trade, profit factor, Sharpe ratio, win rate, vs. random benchmark
- **Pass criterion:** Positive expectancy > 0.1R after costs (p < 0.05)

**Commits at this phase:**
1. Hypothesis 2.1 test framework + results
2. Hypothesis 2.2 test framework + results
3. Hypothesis 2.3 test framework + results
4. Hypothesis 2.4 test framework + results
5. Hypothesis 2.5 test framework + results
6. Hypothesis 2.6 test framework + results
7. Hypothesis 2.7 combined test framework + results
8. Statistical summary report across all hypotheses
9. Visualization: distribution plots, heatmaps, effect size charts for each hypothesis
10. Peer-review: document every assumption, degrees of freedom, and multiple comparison corrections (Bonferroni/BH)

---

## Phase 3 — Strategy Construction

Using ONLY the claims that survived Phase 2 testing, build tradeable strategies. If a claim failed, it is excluded — no narrative-fitting.

### 3.1 Core Strategy: Inducement Sweep Reversal (ISR)
- **Entry rules** (all must be true):
  1. HTF bias established (price above/below 200-period MA on H4, or higher high/higher low structure intact)
  2. Identified liquidity pool on ITF (swing highs/lows, equal highs/lows, PDH/PDL)
  3. Price sweeps the liquidity pool (confirmed by sweep detector from 1.4)
  4. LTF CHoCH or BOS occurs within N bars of sweep (from 1.7)
  5. FVG or OB forms post-sweep (from 1.5/1.6)
  6. Entry at the 50% level of the OB or the edge of the FVG
  7. Trade occurs during a kill zone (from 0.3)
- **Stop loss:** Beyond the sweep wick + buffer (ATR * 0.2)
- **Take profit:** Next opposing liquidity pool, or fixed R-multiple (test both)
- **Risk per trade:** Fixed 1% of account
- Parameter variations to test:
  - HTF bias method: MA-based vs. structure-based vs. both
  - Sweep confirmation: immediate (1 bar) vs. delayed (3-5 bars)
  - Entry precision: OB 50% vs. FVG edge vs. FVG 50%
  - TP method: next pool vs. 2R vs. 3R vs. trailing (ATR-based)
  - Kill zone filter: on vs. off
  - Day-of-week filter: on vs. off (Tue-Thu only)

### 3.2 Continuation Strategy: Liquidity Grab Continuation (LGC)
- Same primitives, but for internal liquidity sweeps mid-trend (not reversals)
- Entry after sweep of an internal swing high/low followed by BOS in the trend direction
- Target: external liquidity (major swing high/low)

### 3.3 Trap Strategy: Range Boundary False Breakout
- Defined range (consolidation detected via ADX < 25 or Bollinger Band width < threshold)
- Price breaks range boundary (sweep), then re-enters and shows CHoCH
- Entry at the OB/FVG formed on re-entry
- Target: opposite range boundary or breakout in true direction

### 3.4 Benchmark Strategies (for comparison)
These are NOT LIT — they exist solely to contextualize LIT results:
1. **Random entry:** Enter long/short randomly at the same times LIT fires, with identical risk management (1% risk, same R-multiple targets). Run 10,000 Monte Carlo iterations
2. **Simple MA crossover:** 20/50 MA cross, same risk management
3. **Buy-and-hold:** Long exposure over the same periods
4. **Naive sweep reversal:** Enter on any sweep without HTF bias, without CHoCH, without OB/FVG — raw mean reversion on sweeps
5. **Traditional S&D:** Enter at untested supply/demand zones without sweep requirement

**Commits at this phase:**
1. ISR strategy rule engine
2. ISR parameter variation framework
3. LGC strategy rule engine
4. Trap strategy rule engine
5. Random entry benchmark generator
6. MA crossover benchmark
7. Buy-and-hold benchmark
8. Naive sweep benchmark
9. Traditional S&D benchmark
10. Strategy factory: unified interface to run any strategy on any instrument/timeframe

---

## Phase 4 — In-Sample Backtest Execution

Run all strategies on the in-sample period (2014-2019). This phase is for calibration, NOT for claiming results.

### 4.1 Execution Engine Requirements
- Bar-by-bar simulation (no lookahead bias — the engine must only see past data at each bar)
- Realistic fill model: market orders fill at next bar open with slippage; limit orders fill only if price trades through the level
- Slippage model: 0.5-1.0 pips for forex majors, 0.25-0.5 points for ES/NQ
- Spread model: use median historical spread per instrument per session (wider spreads in Asian session, tighter in London/NY overlap)
- Commission model: $3.50 per lot round-turn (forex), $4.50 per contract (futures)
- No partial fills, no order modification after submission (simulates real execution constraints)
- Maximum 2 concurrent positions per instrument (prevents over-leveraging on correlated signals)

### 4.2 Parameter Optimization (In-Sample Only)
- For each strategy, run a full grid search across parameter variations defined in Phase 3
- Record all parameter combinations and their results (no cherry-picking)
- Identify the top 5 parameter sets by Sharpe ratio
- Cross-validate: does the same parameter set work across all Tier 1 instruments? (robustness check)
- If performance is highly sensitive to parameters (top set Sharpe > 2x median set Sharpe), flag as likely overfit

### 4.3 Regime Analysis (In-Sample)
- Label market regimes: trending (ADX > 25), ranging (ADX < 20), volatile (ATR > 1.5x 50-period average), calm (ATR < 0.75x average)
- Break down every strategy's performance by regime
- Identify: does LIT work only in ranging markets? Only in volatile markets? Universally?
- This is critical — a strategy that works in one regime but fails in others has limited practical value

### 4.4 In-Sample Results Documentation
For each strategy/parameter combination, record:
- Total trades, win rate, average win, average loss
- Profit factor, expectancy per trade (R-multiple)
- Sharpe ratio (annualized), Sortino ratio, Calmar ratio
- Maximum drawdown (%), maximum drawdown duration
- Longest winning streak, longest losing streak
- Monthly return distribution (mean, median, std, skew, kurtosis)
- Trade duration distribution
- Performance by instrument, by session, by day of week, by regime

**Commits at this phase:**
1. Bar-by-bar execution engine with fill/slippage/spread/commission models
2. Lookahead bias prevention tests (critical — verify no future data leaks)
3. ISR in-sample run across all Tier 1 pairs
4. LGC in-sample run
5. Trap strategy in-sample run
6. All 5 benchmark strategies in-sample run
7. Parameter grid search results + sensitivity analysis
8. Regime labeling and regime-stratified results
9. Cross-instrument robustness analysis
10. In-sample results report with full metrics tables and equity curves

---

## Phase 5 — Out-of-Sample Validation

The moment of truth. Run the strategies (with parameters locked from Phase 4) on data they have never seen.

### 5.1 OOS Execution (2020-2022)
- Use the top 3 parameter sets from in-sample (not just the best — to test robustness)
- Run on ALL instruments (Tier 1, Tier 2, Futures, Crypto)
- Same execution engine, same cost models
- **No adjustments allowed.** Whatever the results are, they are.

### 5.2 Performance Degradation Analysis
- Compare IS vs. OOS metrics for every strategy
- Acceptable degradation: Sharpe drops by < 30%, win rate drops by < 5%, profit factor remains > 1.0
- If performance inverts (profitable IS, unprofitable OOS): flag as overfit, do NOT proceed to live
- Document the degradation honestly — this is the most important part of the entire backtest

### 5.3 COVID Regime Stress Test
- 2020 contained extreme volatility (March 2020 crash, V-recovery)
- Isolate performance during Feb-April 2020 specifically
- Did LIT strategies survive, or did they blow up during the liquidity crisis?
- Compare to benchmarks during the same period

### 5.4 Statistical Significance of OOS Results
- Bootstrap analysis: resample OOS trades 10,000 times, compute 95% confidence intervals for Sharpe, expectancy, and profit factor
- If the 95% CI for Sharpe includes 0, the strategy does not have a statistically significant edge
- Permutation test: shuffle trade outcomes (maintaining autocorrelation structure), compute p-value for observed Sharpe
- Multiple comparison correction: since we tested multiple strategies, apply Benjamini-Hochberg correction to p-values

### 5.5 OOS Results Documentation
- Same full metrics suite as Phase 4.4
- Side-by-side IS vs. OOS comparison tables
- Equity curve overlays (IS period + OOS period on same chart)
- Drawdown comparison
- Statistical significance summary

**Commits at this phase:**
1. OOS execution runs for ISR (all parameter sets)
2. OOS execution runs for LGC and Trap strategies
3. OOS execution runs for all benchmarks
4. IS vs. OOS degradation analysis
5. COVID-period stress test analysis
6. Bootstrap confidence interval computation
7. Permutation test framework + results
8. Multiple comparison corrections
9. Cross-instrument OOS results
10. OOS validation report: honest, complete, no cherry-picking

---

## Phase 6 — Walk-Forward Validation

The gold standard. Simulates what a trader would actually experience: calibrate on recent data, trade forward, recalibrate, repeat.

### 6.1 Walk-Forward Design
- Rolling windows: 6-month IS, 3-month OOS, sliding by 3 months
- For each window: optimize parameters on IS, run on OOS, record results
- Total: approximately 6-8 walk-forward windows across 2023-2024
- Track parameter stability: do optimal parameters change wildly between windows? (instability = unreliable strategy)

### 6.2 Walk-Forward Metrics
- Walk-forward efficiency (WFE): OOS performance / IS performance for each window
- WFE > 0.5 is acceptable; WFE < 0.3 suggests overfitting
- Aggregate OOS performance across all windows = the realistic expected performance

### 6.3 Adaptability Assessment
- Did the strategy need fundamentally different parameters in different windows?
- If parameters are stable (< 20% variation across windows): strategy has structural robustness
- If parameters shift dramatically: the "edge" is likely parameter-fitted noise

**Commits at this phase:**
1. Walk-forward engine (rolling train/test windows)
2. Per-window optimization and OOS execution
3. Parameter stability analysis across windows
4. WFE computation and reporting
5. Aggregate walk-forward performance
6. Walk-forward validation report

---

## Phase 7 — Monte Carlo & Robustness Analysis

Stress-test the surviving strategies to understand their fragility.

### 7.1 Monte Carlo Trade Simulation
- Take the OOS trade results (actual win/loss sequence)
- Reshuffle trade order 10,000 times
- For each shuffle: compute equity curve, max drawdown, final return
- Output: distribution of max drawdowns, probability of ruin (hitting -20%, -30%, -50%)
- This answers: "Even if the strategy is profitable on average, what are the worst-case paths?"

### 7.2 Parameter Perturbation
- Take the optimal parameters and perturb each by +/- 10%, 20%, 30%
- Re-run OOS backtest for each perturbation
- If performance collapses with small perturbations: strategy is fragile / overfit
- Heatmap of Sharpe ratio across parameter perturbation space

### 7.3 Cost Sensitivity Analysis
- Re-run OOS results with spread multiplied by 1.5x, 2x, 3x
- Re-run with slippage doubled and tripled
- At what cost level does the strategy break even? (cost breakeven threshold)
- If breakeven requires near-zero costs: the edge is too thin to trade

### 7.4 Market Condition Sensitivity
- Artificially inject different market conditions into the data:
  - Increase volatility by 50% (multiply returns by 1.5)
  - Decrease volatility by 50%
  - Add random noise (increase bar-to-bar variance)
  - Reduce trend persistence (randomize direction more)
- How does performance degrade under each condition?

### 7.5 Correlation with Other Strategies
- Does LIT's equity curve correlate with the benchmark strategies?
- If LIT and naive sweep reversal have r > 0.8: LIT adds no value over the simpler version
- If LIT and random entry have r > 0.5: the "edge" might just be risk management, not LIT

### 7.6 Crowding Analysis
- As LIT grows in popularity, more traders use the same levels
- Simulate: what happens if sweep levels get "pre-swept" (stops moved further out)?
- Degrade sweep detection by requiring larger sweep distances over time
- Does edge erode as the lookback period approaches present? (evidence of crowding)

**Commits at this phase:**
1. Monte Carlo trade shuffler + ruin probability computation
2. Parameter perturbation heatmaps
3. Cost sensitivity analysis
4. Volatility sensitivity analysis
5. Strategy correlation matrix
6. Crowding/edge erosion analysis
7. Robustness summary report

---

## Phase 8 — Attribution & Decomposition

Answer the hardest question: **Is the edge from LIT, or from risk management?**

### 8.1 Edge Attribution
- Compare full LIT strategy (all conditions) vs. stripped-down versions:
  - **LIT minus HTF bias:** Does removing the trend filter destroy performance?
  - **LIT minus kill zone filter:** Does session timing matter?
  - **LIT minus OB/FVG entry:** What if you enter immediately after sweep instead of waiting for OB/FVG?
  - **LIT minus sweep requirement:** What if you trade every CHoCH at an OB/FVG without requiring a sweep?
  - **LIT with random entries but same risk management:** 1% risk, 2R target, kill zone timing, but entries are random
- Each ablation tells you which component contributes to the edge (if any)

### 8.2 Risk Management Decomposition
- Run the LIT signal with different risk management schemes:
  - Fixed 1R stop / 2R target (default)
  - Fixed 1R stop / 3R target
  - Trailing stop (ATR-based)
  - No target (hold for N bars then exit)
  - Inverted: enter in the OPPOSITE direction of the LIT signal, same risk management
- If the inverted strategy is also profitable: the edge is in the risk management, not the signal

### 8.3 Signal Quality Scoring
- Assign a confluence score to each trade (how many LIT conditions were met: 1-7)
- Stratify results by confluence score
- If higher confluence = better results: the multi-condition framework adds value
- If no correlation: confluence is noise

**Commits at this phase:**
1. Ablation framework: toggle individual conditions on/off
2. LIT minus HTF bias results
3. LIT minus kill zone results
4. LIT minus OB/FVG entry results
5. LIT minus sweep results
6. Random entry with LIT risk management results
7. Inverted signal test
8. Risk management scheme comparison
9. Confluence score stratification
10. Attribution summary: "X% of edge comes from [component]"

---

## Phase 9 — Comparative Analysis & Final Report

### 9.1 Strategy Ranking
Rank all strategies (LIT variants + benchmarks) by:
- Risk-adjusted return (Sharpe, Sortino)
- Profit factor
- Maximum drawdown
- Win rate and expectancy
- Robustness (WFE, parameter stability, cost sensitivity)
- Complexity penalty: simpler is better when performance is comparable

### 9.2 LIT vs. Null Hypothesis
- **The critical question:** Does LIT beat a random entry strategy with the same risk management, trading at the same times, with the same position sizing?
- Report the answer with full statistical significance
- If YES: quantify the edge size (how much better? Is it economically significant after costs?)
- If NO: state clearly that LIT does not provide a statistically detectable edge beyond risk management discipline

### 9.3 LIT Component Value Summary
For each LIT concept, produce a verdict:

| Concept | Claim | Evidence Rating | Notes |
|---------|-------|----------------|-------|
| Liquidity pools at swing points | Predictable clustering | TBD | Phase 2.1 results |
| Post-sweep reversal | Price reverses after sweep | TBD | Phase 2.2 results |
| FVG fill & reaction | FVGs provide entries | TBD | Phase 2.3 results |
| Order block reaction | OBs provide entries | TBD | Phase 2.4 results |
| Kill zone timing | Sessions improve reliability | TBD | Phase 2.5 results |
| CHoCH after sweep | Structural shift confirms reversal | TBD | Phase 2.6 results |
| Full inducement cycle | Combined setup has edge | TBD | Phase 2.7 results |

### 9.4 Final Report Structure
1. Executive Summary (1 page: does LIT work?)
2. Methodology (data, definitions, statistical methods)
3. Individual Claim Results (Phase 2 findings)
4. Strategy Performance (IS, OOS, WF results)
5. Robustness Analysis (Monte Carlo, perturbation, cost sensitivity)
6. Attribution Analysis (what drives the results)
7. Comparative Ranking (LIT vs. all benchmarks)
8. Limitations and Caveats
9. Conclusions and Recommendations
10. Appendix: all parameter tables, full equity curves, raw data

**Commits at this phase:**
1. Strategy ranking computation
2. LIT vs. null hypothesis statistical test
3. Component value summary table
4. Executive summary draft
5. Methodology section
6. Results sections (claims, strategies, robustness, attribution)
7. Limitations and caveats
8. Final report compilation
9. All charts, tables, and visualizations
10. Code cleanup, documentation, and reproducibility guide

---

## Principles Governing the Entire Backtest

1. **No lookahead bias.** The simulation engine must never access future data. Test for this explicitly with canary checks (inject known future-only signals and verify they don't appear).
2. **No cherry-picking.** Report ALL results, including strategies that fail. Negative results are results.
3. **No narrative-fitting.** If the data says LIT doesn't work, that's the conclusion. The backtest is designed to find truth, not confirm a belief.
4. **Transaction costs always included.** Every performance number includes spread, slippage, and commission. "Pre-cost" results are supplementary only.
5. **Statistical rigor.** Every claim of significance includes a p-value, confidence interval, and effect size. Multiple comparison corrections applied throughout.
6. **Reproducibility.** Every result must be reproducible from raw data with a single command. Random seeds fixed and documented.
7. **Transparency.** All code, data transformations, and parameter choices are documented and version-controlled. Commit early, commit often.

---

## Commit Cadence Summary

| Phase | Description | Approximate Commits |
|-------|-------------|-------------------|
| 0 | Data Infrastructure | 8 |
| 1 | Structural Primitives | 10 |
| 2 | Individual Claim Testing | 10 |
| 3 | Strategy Construction | 10 |
| 4 | In-Sample Backtest | 10 |
| 5 | Out-of-Sample Validation | 10 |
| 6 | Walk-Forward Validation | 6 |
| 7 | Monte Carlo & Robustness | 7 |
| 8 | Attribution & Decomposition | 10 |
| 9 | Final Report | 10 |
| **Total** | | **~91 commits** |

Each commit should be atomic, tested, and accompanied by a clear message describing what was added/changed and why.
