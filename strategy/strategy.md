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
