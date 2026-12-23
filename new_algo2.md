# NSE F&O 5-Day Bullish/Bearish Reversal — Algorithm Documentation

---

## Strategy Overview

| Field | Bullish Template | Bearish Template |
|---|---|---|
| Strategy ID | 999064486 | 999064498 |
| Universe | NIFTY 50 cash stocks (NSE EQ) | NIFTY 50 stock futures (NFO) |
| Instrument Type | Cash Equity, CNC (Delivery) | Stock Futures, Current Month, NRML |
| Timeframe | Daily candles | Daily candles |
| Signal Candles | Completed candles only | Completed candles only |
| Entry Price | Next day's market OPEN | Next day's market OPEN |
| Stop-Loss | None | None |
| Target | None | None |
| Trailing Stop | None | None |

---

## Candle Offset Reference

| Notation | Meaning |
|---|---|
| -1 | Previous completed trading day (yesterday) |
| -2 | 2 trading days ago |
| -3 | 3 trading days ago |
| -4 | 4 trading days ago |
| -5 | 5 trading days ago |
| -6 | 6 trading days ago |

> The current forming candle (today, offset 0) is **never** used for signal calculation.  
> All 6 conditions are evaluated only on fully closed daily candles.

---

## Bullish Reversal — Full Algorithm

**Template ID:** 999064486  
**Universe:** NIFTY 50 cash stocks (NSE EQ, 50 stocks)  
**Instrument:** Cash equity, CNC delivery  

---

### Entry Condition

All 6 of the following must be TRUE simultaneously:

```
LOW(-1) < LOW(-2)
LOW(-1) < LOW(-3)
LOW(-1) < LOW(-4)
LOW(-1) < LOW(-5)
LOW(-1) < LOW(-6)
CLOSE(-1) > OPEN(-1)
```

**Step-by-step:**

```
Step 1: Take yesterday's Low → LOW(-1)

Step 2: Compare against each of the 5 days before it

        LOW(-1) < LOW(-2)   ← AND
        LOW(-1) < LOW(-3)   ← AND
        LOW(-1) < LOW(-4)   ← AND
        LOW(-1) < LOW(-5)   ← AND
        LOW(-1) < LOW(-6)   ← AND

Step 3: Check yesterday's candle body

        CLOSE(-1) > OPEN(-1)   ← bullish / green candle

Step 4: ALL 6 conditions must be TRUE simultaneously

Step 5: If TRUE → BUY 1 share of that stock at today's market OPEN
```

**Plain English:**  
Yesterday made a new 5-day Low AND closed bullish (green candle). Buy at the next open.

---

### Exit Condition

All 6 of the following must be TRUE simultaneously:

```
HIGH(-1) > HIGH(-2)
HIGH(-1) > HIGH(-3)
HIGH(-1) > HIGH(-4)
HIGH(-1) > HIGH(-5)
HIGH(-1) > HIGH(-6)
CLOSE(-1) < OPEN(-1)
```

**Step-by-step:**

```
Step 1: Take yesterday's High → HIGH(-1)

Step 2: Compare against each of the 5 days before it

        HIGH(-1) > HIGH(-2)   ← AND
        HIGH(-1) > HIGH(-3)   ← AND
        HIGH(-1) > HIGH(-4)   ← AND
        HIGH(-1) > HIGH(-5)   ← AND
        HIGH(-1) > HIGH(-6)   ← AND

Step 3: Check yesterday's candle body

        CLOSE(-1) < OPEN(-1)   ← bearish / red candle

Step 4: ALL 6 conditions must be TRUE simultaneously

Step 5: If TRUE → CLOSE / SELL the open long position at today's market OPEN
```

**Plain English:**  
Exit the long when the opposite (bearish) signal fires — yesterday made a new 5-day High AND closed bearish (red candle).

---

## Bearish Reversal — Full Algorithm

**Template ID:** 999064498  
**Universe:** NIFTY 50 stock futures (NFO, 49 instruments)  
**Instrument:** Stock futures, Current Month, NRML (positional overnight)  

---

### Entry Condition

All 6 of the following must be TRUE simultaneously:

```
HIGH(-1) > HIGH(-2)
HIGH(-1) > HIGH(-3)
HIGH(-1) > HIGH(-4)
HIGH(-1) > HIGH(-5)
HIGH(-1) > HIGH(-6)
CLOSE(-1) < OPEN(-1)
```

**Step-by-step:**

```
Step 1: Take yesterday's High → HIGH(-1)

Step 2: Compare against each of the 5 days before it

        HIGH(-1) > HIGH(-2)   ← AND
        HIGH(-1) > HIGH(-3)   ← AND
        HIGH(-1) > HIGH(-4)   ← AND
        HIGH(-1) > HIGH(-5)   ← AND
        HIGH(-1) > HIGH(-6)   ← AND

Step 3: Check yesterday's candle body

        CLOSE(-1) < OPEN(-1)   ← bearish / red candle

Step 4: ALL 6 conditions must be TRUE simultaneously

Step 5: If TRUE → SHORT SELL 1 lot of that stock future at today's market OPEN
```

**Plain English:**  
Yesterday made a new 5-day High AND closed bearish (red candle). Short sell at the next open.

---

### Exit Condition

All 6 of the following must be TRUE simultaneously:

```
LOW(-1) < LOW(-2)
LOW(-1) < LOW(-3)
LOW(-1) < LOW(-4)
LOW(-1) < LOW(-5)
LOW(-1) < LOW(-6)
CLOSE(-1) > OPEN(-1)
```

**Step-by-step:**

```
Step 1: Take yesterday's Low → LOW(-1)

Step 2: Compare against each of the 5 days before it

        LOW(-1) < LOW(-2)   ← AND
        LOW(-1) < LOW(-3)   ← AND
        LOW(-1) < LOW(-4)   ← AND
        LOW(-1) < LOW(-5)   ← AND
        LOW(-1) < LOW(-6)   ← AND

Step 3: Check yesterday's candle body

        CLOSE(-1) > OPEN(-1)   ← bullish / green candle

Step 4: ALL 6 conditions must be TRUE simultaneously

Step 5: If TRUE → COVER / BUY BACK the open short position at today's market OPEN
```

**Plain English:**  
Exit the short when the opposite (bullish) signal fires — yesterday made a new 5-day Low AND closed bullish (green candle).

---

## Exit Rule Summary

| Template | Exit Logic | Type |
|---|---|---|
| Bullish | Bearish signal fires (5-day High + red candle) | Opposite signal (stop-and-reverse) |
| Bearish | Bullish signal fires (5-day Low + green candle) | Opposite signal (stop-and-reverse) |

---

## Risk Management

| Parameter | Value |
|---|---|
| Stop-Loss | None |
| Target | None |
| Trailing Stop | None |
| ATR Stop | None |
| Time-based Exit | None |
| Additional Indicators | None |

---

## Tradetron Keyword Reference

| Concept | Tradetron Keyword | Signature |
|---|---|---|
| Previous candle Low | `LOW` | `LOW(Symbol(...))` → Array |
| Previous candle High | `HIGH` | `HIGH(Symbol(...))` → Array |
| Previous candle Open | `OPEN` | `OPEN(Symbol(...))` → Array |
| Previous candle Close | `CLOSE` | `CLOSE(Symbol(...))` → Array |
| Candle at offset N | `Position` | `Position(Array, -N)` → Float |
| Daily timeframe | `'day'` | Inside `Symbol(..., 'day', 'All')` |
| Cash stock data source | `Instrument Name` | `'NSE,\|NIFTY 50\|,,,,,'` |
| Futures data source | `Instrument Name` | `'NFO,\|NIFTY 50 FUTSTK\|,,,,,'` |
| Buy / Long | `Buy/Sell = B` | Leg field |
| Sell / Short | `Buy/Sell = S` | Leg field |

---

## Tradetron Strategy URLs

| Template | Edit URL |
|---|---|
| Bullish Reversal (999064486) | https://tradetron.tech/strategies/999064486/edit |
| Bearish Reversal (999064498) | https://tradetron.tech/strategies/999064498/edit |

---

*Generated on: 2026-11-25*  
*Strategy name: NSE F&O 5-Day Bullish/Bearish Reversal*  
*Platform: Tradetron*

