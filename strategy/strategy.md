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
