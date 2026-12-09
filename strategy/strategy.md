# LIT Trading Strategy v1.0
## Testable Liquidity Inducement Theorem Strategy

**Version:** 1.0
**Date:** December 2026
**Based on:** ReimFX LIT Methodology + 15-Agent Deep Research Synthesis
**Markets:** Forex (EUR/USD, GBP/USD, XAU/USD), Futures (ES, NQ)
**Style:** Intraday
**Timeframes:** 4H/1H (bias) → 15m/5m (setup) → 1m (entry)

---

> **Strategy Thesis:** Price moves from liquidity pool to liquidity pool. Institutions sweep obvious retail levels (inducement) to fill orders, then displace to the real target. We trade the displacement AFTER the sweep, never the sweep itself.

---

## 1. PRE-CONDITIONS (Must ALL be TRUE before ANY trade)

### 1.1 Session Filter
- [ ] Current time is within a Kill Zone:
  - **London KZ:** 02:00–05:00 EST
  - **New York KZ:** 07:00–10:00 EST
- [ ] Day is Tuesday, Wednesday, or Thursday (highest probability)
- [ ] No high-impact news within ±30 minutes (NFP, CPI, FOMC, rate decisions)

### 1.2 Higher Timeframe Bias (4H / Daily)
- [ ] Clear bullish OR bearish market structure on 4H (HH/HL or LH/LL)
- [ ] At least one unmitigated Order Block on 4H in the direction of bias
- [ ] Price is in DISCOUNT zone for longs or PREMIUM zone for shorts (relative to 4H range)

### 1.3 Structural Requirements
- [ ] Inside bars are IGNORED — do not count them as structure
- [ ] Valid swings require a 3-Candle Formation (3CF): swing point candle with lower/higher candles on BOTH sides
- [ ] BOS requires candle BODY close beyond the swing (wicks don't count)

---

## 2. INDUCEMENT IDENTIFICATION

### 2.1 What Counts as Inducement
Inducement = the obvious level between current price and the REAL order block. It is a trap.

**Inducement Types (check for ALL of these):**
1. **First pullback after BOS** — Default inducement. The initial retracement after structure breaks.
2. **Equal highs/lows** — Two or more swing points at the same price level. Retail traders see "breakout" or "double top/bottom."
3. **Trendline liquidity** — 3+ touch trendline with stops clustered behind it.
4. **Previous session H/L** — Asian range high/low, previous day high/low.
5. **Minor order blocks** — Small OBs that look valid but sit IN FRONT of the real zone.

### 2.2 The Inducement Veto Rule (CRITICAL)

> **Before EVERY entry, ask: "Is my entry point the inducement?"**
> **If YES → VETO the trade. Do NOT enter.**

**Veto Checklist:**
- [ ] Is this the first pullback after BOS? → If YES, this is inducement. SKIP.
- [ ] Are there equal highs/lows AT this level? → If YES, inducement. SKIP.
- [ ] Would most retail traders mark this as an entry? → If YES, inducement. SKIP.
- [ ] Is there a deeper, unmitigated OB BEHIND this level? → If YES, wait for that one.

**The correct entry is at the REAL zone behind the inducement — never at the inducement itself.**

---

## 3. ORDER BLOCK RULES (LIT-Specific)

### 3.1 Valid Order Block Definition
An OB is valid ONLY if it meets ALL of these criteria:

- [ ] **Takes liquidity from the previous candle:**
  - Bullish OB: Last bearish candle before displacement UP, whose LOW is BELOW the previous candle's low
  - Bearish OB: Last bullish candle before displacement DOWN, whose HIGH is ABOVE the previous candle's high
- [ ] **Has FVG(s) after it:** Displacement from the OB must leave at least one Fair Value Gap
- [ ] **Is unmitigated:** Price has not returned to this OB since it formed
- [ ] **Is in the correct zone:** Bullish OB must be in DISCOUNT (below 50% of range). Bearish OB must be in PREMIUM (above 50% of range)
- [ ] **Is NOT an inside bar:** Inside bar candles are never valid OBs

### 3.2 Order Block Hierarchy
```
Priority 1: 4H/Daily OB    → Destination zone (the REAL target)
Priority 2: 1H/15m OB      → Refined zone within HTF OB
Priority 3: 5m/1m OB       → Precision entry within refined zone
AVOID:      Inducement OB   → The first OB after inducement = TRAP
```

### 3.3 Fair Value Gap (FVG) Rules
- FVG = 3-candle gap where Candle 1 and Candle 3 do NOT overlap
- FVGs formed AFTER inducement sweep = highest probability
- **Consequent Encroachment (CE):** The 50% midpoint of the FVG = sniper entry level
- Inside bars do NOT create valid FVGs
- FVG must align with HTF bias direction

---

## 4. THE SETUP: LIT CYCLE (Build Up → Inducement → Mitigation)

### 4.1 Phase Detection

**Phase 1 — BUILD UP (Asian Session / Pre-Kill Zone)**
- Price is consolidating or trending slowly
- Swing points are forming → liquidity accumulates
- Mark: Asian H/L, Previous Day H/L, equal H/L, trendlines
- Action: OBSERVE ONLY. Mark levels. Do not trade.

**Phase 2 — INDUCEMENT (Kill Zone Opens)**
- Price moves toward an obvious level (inducement target)
- This is the Judas Swing — the fake move before the real one
- Price sweeps inducement level → triggers retail stops
- Look for: Wick beyond the level, aggressive candle, spike in volume
- Action: WAIT. The sweep must COMPLETE before you act.

**Phase 3 — MITIGATION + EXPANSION (Post-Sweep)**
- After the sweep, price DISPLACES away from the swept level
- Displacement = strong, full-bodied candles showing institutional participation
- Price reaches the REAL order block (behind the inducement)
- LTF structural shift occurs (CHoCH on 1m/5m)
- Action: THIS IS YOUR ENTRY ZONE.

### 4.2 Setup Validation Checklist
- [ ] Build Up phase visible (range/consolidation formed)
- [ ] Inducement level was identified BEFORE it was swept
- [ ] Sweep occurred (wick beyond the inducement level)
- [ ] Displacement followed the sweep (strong impulsive candles)
- [ ] Price has reached or is approaching the real OB
- [ ] LTF CHoCH or structural shift confirmed

---

## 5. ENTRY MODELS (Choose ONE per trade)

### Model A: Standard Entry (Recommended — 70% of trades)
**Trigger:** LTF CHoCH after inducement sweep

1. Inducement swept ✓
2. Displacement occurs (strong candles away from sweep)
3. Wait for 5m or 1m CHoCH within/near the HTF OB
4. Mark the LTF OB that caused the CHoCH
5. **Enter:** Limit order at the LTF OB (or CE of FVG within it)
6. **Stop:** Beyond the HTF OB extreme (or beyond the sweep wick if tighter)
7. **Why:** Balances confirmation with risk-reward

### Model B: Aggressive Entry (Advanced — 20% of trades)
**Trigger:** Limit order at HTF OB immediately after sweep

1. Inducement swept ✓
2. Displacement begins
3. **Enter:** Limit order at the HTF OB zone (no LTF confirmation)
4. **Stop:** Beyond the HTF OB extreme
5. **Why:** Best RR but lowest win rate. Use only when HTF bias is overwhelmingly clear + kill zone timing is perfect

### Model C: Conservative Entry (Cautious — 10% of trades)
**Trigger:** Full LTF BOS after sweep, entry on pullback

1. Inducement swept ✓
2. Displacement occurs ✓
3. LTF CHoCH occurs ✓
4. Wait for LTF BOS (trend continuation confirmed on LTF)
5. **Enter:** On the pullback after LTF BOS
6. **Stop:** Below/above the LTF swing created by the BOS
7. **Why:** Highest win rate but worst RR. Use during uncertain conditions or high-volatility sessions

### Entry Refinement: The Reaccumulation Fractal
For precision (Model A supplement):
- After sweep + displacement, look for mini-consolidation on 1m/30s
- This reaccumulation pattern is the final confirmation
- Entry on the breakout from the reaccumulation
- Allows the tightest possible stop placement

---

## 6. STOP LOSS RULES

### Placement (Choose based on entry model)

| Entry Model | Stop Placement | Typical Size (Forex Majors) |
|------------|----------------|---------------------------|
| Model A (Standard) | Beyond the LTF OB extreme that caused CHoCH | 8–20 pips |
| Model B (Aggressive) | Beyond the HTF OB extreme | 15–35 pips |
| Model C (Conservative) | Beyond the LTF swing from BOS | 5–15 pips |

### Stop Loss Rules (Non-Negotiable)
1. **NEVER move stop further from entry** — only closer or to breakeven
2. **Stop must be at a structural level** — never an arbitrary pip distance
3. **If stop is too wide for 1% risk** → reduce lot size or SKIP the trade
4. **Move to breakeven** after TP1 is hit

---

## 7. TAKE PROFIT & TRADE MANAGEMENT

### Target Structure

| Target | Location | Action |
|--------|----------|--------|
| **TP1** | 1:2 RR — Previous significant swing point | Close 50% of position. Move SL to breakeven. |
| **TP2** | 1:3 RR — Next liquidity pool (opposing session H/L or equal H/L) | Close 30% of position. Trail SL behind LTF structure. |
| **TP3** | 1:5+ RR — Opposing HTF POI (4H OB, daily level) | Close remaining 20%. This is the runner. |

### Management Rules
1. **Minimum acceptable RR:** 1:2 (if TP1 cannot achieve 1:2, do NOT take the trade)
2. **After TP1:** Stop to breakeven. The trade is now risk-free.
3. **After TP2:** Trail stop behind each new LTF swing in profit direction
4. **Never close a runner early** unless LTF structure breaks against you
5. **If price stalls at TP1 for >30 minutes:** Close entire position (momentum lost)

### Aggressive vs. Passive Targets (Enigma Principle)
- **Aggressive targets** (session extremes, HTF OBs): Use during high-momentum displacement, Tuesday-Thursday, clean sweep
- **Passive targets** (previous swing, FVG fill): Use during Friday, London close, low-momentum conditions

---

## 8. RISK MANAGEMENT (Non-Negotiable)

### Position Sizing
```
Position Size = (Account Balance × Risk%) / |Entry - Stop Loss|

Standard Risk: 1.0% per trade
Learning Phase: 0.5% per trade
High Conviction (A+ only): 1.5% max
ABSOLUTE MAX: 2.0% — NEVER exceed this
```

### Daily / Weekly Limits

| Limit | Threshold | Action |
|-------|-----------|--------|
| Max trades per kill zone | 1 | After 1 trade in a KZ, stop. Wait for next KZ. |
| Max trades per day | 2 | After 2 trades, done for the day regardless of outcome. |
| Max concurrent positions | 2 | No more than 2 open trades at once. |
| Daily loss limit | 2% | Hit 2% daily loss → stop trading for the day. |
| Weekly loss limit | 4% | Hit 4% weekly loss → reduce to 0.5% risk next week. |
| 2 consecutive losses | — | Stop trading that session. Review before next session. |
| 5 consecutive losses | — | Return to 0.5% risk. Review all 5 trades in journal. |

### Correlation Rule
- Do NOT hold same-direction trades on correlated pairs simultaneously
- EUR/USD long + GBP/USD long = doubled risk → pick ONE
- XAU/USD and USD pairs are inversely correlated → check alignment

### The 60/100 Confidence Score
Score every setup before entry. Minimum 60 to trade.

| Factor | Max Score | Criteria |
|--------|-----------|----------|
| HTF bias alignment | /20 | Clear 4H structure in trade direction |
| Inducement completed | /20 | Obvious level swept with displacement |
| LTF confirmation | /20 | CHoCH/BOS on 5m or 1m |
| Kill zone timing | /20 | Within London or NY KZ |
| Confluence | /20 | FVG + OB overlap, session level, premium/discount |
| **TOTAL** | **/100** | **Minimum 60 to enter. Below 60 = WAIT.** |

---

## 9. SIGNATURE TRADE SETUPS

### Setup 1: Judas Swing (Primary — Take 60% of the time)
**The daily cycle bread-and-butter trade.**

```
Conditions:
  1. Asian session range marked (H/L)
  2. 4H bias is clear (bullish or bearish)
  3. London KZ opens

Sequence:
  1. London sweeps Asian H or L (the Judas Swing)
  2. Sweep creates displacement away from the swept level
  3. Identify the OB that formed from the rejection
  4. Wait for 5m/1m CHoCH at or near the OB
  5. Enter on the LTF OB (Model A entry)

Stop: Beyond Asian session extreme or OB extreme
TP1: Opposing Asian session extreme (1:2+)
TP2: Previous day H/L (1:3+)
TP3: 4H OB or major liquidity pool (1:5+)
```

### Setup 2: Equal Highs/Lows Trap
**Engineered liquidity sweep trade.**

```
Conditions:
  1. Two or more equal highs or lows visible on 15m/1H
  2. HTF OB exists BEYOND the equal levels
  3. Within a kill zone

Sequence:
  1. Price approaches the equal levels
  2. Breakout occurs → retail traders enter → TRAP
  3. Price wicks through the equals and immediately reverses
  4. Displacement toward the real OB beyond
  5. Enter at the OB after LTF CHoCH

Stop: Beyond the equal level sweep wick
TP1: Origin of the equal levels formation (1:2+)
TP2: Opposing liquidity pool (1:3+)
```

### Setup 3: Trendline Liquidity Sweep
**Why trendlines fail — and how to profit from it.**

```
Conditions:
  1. Clear trendline with 3+ touches on 15m/1H
  2. Stops clustered behind trendline
  3. HTF OB exists beyond the trendline

Sequence:
  1. Price breaks the trendline → retail stops triggered
  2. This is NOT a breakout — it IS inducement
  3. Price reaches the real OB beyond the broken trendline
  4. LTF CHoCH confirms reversal at the OB
  5. Enter at the validated OB

Stop: Beyond the real OB extreme
TP1: Back through the trendline (1:2+)
TP2: Opposing swing point (1:3+)
```

### Setup 4: Internal → External Liquidity
**Range breakout after internal sweep.**

```
Conditions:
  1. Visible consolidation range on 15m/1H
  2. Internal liquidity (minor swings within range) identifiable
  3. External liquidity (range H/L) = the real target

Sequence:
  1. Price sweeps internal liquidity (minor swing within range)
  2. This confirms the direction of the external target
  3. Enter in the direction of the external liquidity target
  4. After internal sweep confirms, look for LTF OB entry

Stop: Beyond the internal sweep zone
TP1: Range midpoint (1:2+)
TP2: External liquidity — range extreme (1:3-1:6)
```

### Setup 5: NY Continuation After London Sweep
**Two-session trade.**

```
Conditions:
  1. London KZ produced a Judas Swing + valid sweep
  2. NY KZ opens with price in the same direction as London's real move
  3. NY creates its own minor inducement before continuing

Sequence:
  1. London sweep established the real direction
  2. NY opens → creates a minor pullback (NY inducement)
  3. NY sweeps its own minor inducement
  4. Enter on the LTF confirmation after NY's sweep
  5. Ride the continuation of London's move

Stop: Beyond NY's inducement sweep wick
TP1: London session extreme (1:2+)
TP2: HTF target (1:3+)
```

### Setup 6: M5 Precision Scalp (Advanced)
**Micro-timeframe sniper entry.**

```
Conditions:
  1. 4H/1H bias clear + approaching a known POI
  2. 15m shows inducement + sweep completed
  3. Currently within a kill zone

Sequence:
  1. Drop to 5m → identify the OB from the sweep
  2. Drop to 1m → look for reaccumulation pattern
  3. Enter on 1m breakout from reaccumulation
  4. Stop: 2.5-5 pips behind 1m structure swing
  5. Target: 1:3-1:5 RR minimum

Risk: Use 0.5% due to tight stops and higher frequency
Max: 1 attempt per setup (if stopped, do not re-enter at same level)
```

---

## 10. DAILY EXECUTION ROUTINE (The Simplicity Approach)

### Pre-Market (Before Any Kill Zone)
```
Time: 30-60 minutes before London KZ (or NY KZ if skipping London)

□ Open Daily chart → Determine bullish or bearish bias
□ Open 4H chart → Mark unmitigated OBs, liquidity pools, FVGs
□ Mark Previous Day High and Low
□ Mark Asian Session High and Low
□ Identify inducement levels between current price and 4H POIs
□ Check economic calendar → Flag high-impact events
□ Set alerts at key levels (inducement levels, OBs)
□ Calculate position size for 1% risk at likely SL distances
□ Write daily bias note: "Today I am [bullish/bearish] because [reason]"
```

### During Kill Zone
```
□ Is price approaching a marked inducement level? → Watch closely
□ Has the inducement been swept? → If NO, continue waiting
□ Did displacement follow the sweep? → If NO, the sweep may not be complete
□ Run the Inducement Veto checklist
□ Score the setup (60/100 minimum)
□ Execute entry if all criteria met
□ Set SL and TP immediately (no "I'll manage it later")
□ Screenshot the entry for the journal
```

### Post-Trade / Post-Session
```
□ Log the trade in journal (see Section 12)
□ Did the LIT Cycle play out as expected?
□ Was my inducement identification correct?
□ Did I follow ALL rules? (Be honest)
□ Emotional state: calm / anxious / frustrated / confident
□ One lesson learned today: ___
```

### Weekly Review (Sunday)
```
□ Total trades taken: ___
□ Win rate: ___%
□ Average RR achieved: ___
□ Profit factor: ___
□ Rules violations: ___
□ Best setup of the week: ___
□ Worst trade of the week (and why): ___
□ Adjustments for next week: ___
```

---

## 11. TRADE JOURNAL TEMPLATE

```
═══════════════════════════════════════════
TRADE #___  |  Date: ___  |  Day: ___
═══════════════════════════════════════════

PAIR/INSTRUMENT: ___
SESSION: London / NY
SETUP TYPE: Judas / Equal H-L / Trendline / Int→Ext / NY Cont / M5

─── PRE-TRADE ANALYSIS ───
4H Bias: Bullish / Bearish
4H POI: ___
Inducement Level: ___
Was inducement swept? Y / N
Displacement visible? Y / N
LTF Confirmation: CHoCH / BOS / Reaccum
Confidence Score: ___/100

─── EXECUTION ───
Entry Model: A (Standard) / B (Aggressive) / C (Conservative)
Entry Price: ___
Stop Loss: ___
TP1: ___  |  TP2: ___  |  TP3: ___
Risk-Reward: ___
Position Size: ___
Risk %: ___

─── RESULT ───
Outcome: WIN / LOSS / BE
P&L (R-multiple): ___
Actual RR: ___
Partials taken at: ___

─── REVIEW ───
Valid LIT setup? Y / N
All rules followed? Y / N
Emotional state: ___
What I did well: ___
What I'd improve: ___
Screenshot: [filename]
═══════════════════════════════════════════
```

---

## 12. BACKTESTING PROTOCOL

### Method
1. Use TradingView bar replay
2. Set 4H chart → mark zones BEFORE scrolling forward
3. Advance candle by candle on 15m/5m
4. Execute as if live — no peeking ahead
5. Record every trade in the journal template

### Minimum Sample Sizes
| Phase | Trades Required | Purpose |
|-------|----------------|---------|
| Initial validation | 50 | Does the strategy have a positive expectancy? |
| Statistical confidence | 100 | Is the edge consistent? |
| Full validation | 200+ | Stress test across different market conditions |

### Metrics to Track
- Win rate by setup type (which setups work best?)
- Average RR by entry model (A vs B vs C)
- Performance by session (London vs NY)
- Performance by day (Tue/Wed/Thu vs Mon/Fri)
- Performance by pair/instrument
- Max consecutive losses
- Maximum drawdown
- Profit factor (gross profit / gross loss — target >1.5)

### Pass/Fail Criteria
| Metric | PASS | FAIL |
|--------|------|------|
| Win rate (100+ trades) | ≥ 45% | < 40% |
| Profit factor | ≥ 1.3 | < 1.0 |
| Average RR | ≥ 1:2 | < 1:1.5 |
| Max drawdown | < 15% | > 20% |
| Expectancy per trade | > 0.3R | < 0R |

---

## 13. MARKET-SPECIFIC NOTES

### EUR/USD
- Deepest liquidity, cleanest inducement patterns
- Best during London and London/NY overlap
- Typical SL: 10-20 pips | Typical daily range: 60-100 pips

### GBP/USD
- More volatile, wider inducement wicks
- Strong London session moves
- Typical SL: 15-25 pips | Typical daily range: 80-130 pips

### XAU/USD (Gold)
- Respects round numbers ($50-$100 intervals) as inducement
- London sets direction, NY provides continuation
- Typical SL: $3-$8 | Typical daily range: $20-$40

### ES (E-mini S&P 500)
- Globex range = "Asian session" equivalent
- 9:30 AM open sweeps pre-market liquidity
- Typical SL: 3-8 points | Focus on 8:30-11:00 AM ET

### NQ (E-mini Nasdaq)
- More volatile than ES, wider everything
- Better for 1:3+ RR due to larger moves
- Typical SL: 10-25 points | Same timing as ES

---

## VERSION HISTORY

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | Dec 2026 | Initial strategy — full framework based on ReimFX LIT + 15-agent research |
