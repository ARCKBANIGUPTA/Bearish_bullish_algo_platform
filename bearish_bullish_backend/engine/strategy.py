"""5-day breakout strategy (pure functions – no I/O).

BULLISH : LTP > highest high of the previous N completed trading sessions
BEARISH : LTP < lowest low  of the previous N completed trading sessions
NEUTRAL : otherwise

"Previous N sessions" are the N daily candles dated strictly before the current
session date, so today's still-forming candle never contaminates the window.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timezone
from typing import Any, Iterable
from zoneinfo import ZoneInfo

import pandas as pd

from models import Signal, SignalResult

IST = ZoneInfo("Asia/Kolkata")
CANDLE_COLUMNS = ["date", "open", "high", "low", "close", "volume"]


def _parse_candle_date(ts: Any) -> date | None:
    """Groww returns ISO strings ('2025-09-24T00:00:00') or epoch seconds/ms."""
    if ts is None:
        return None
    if isinstance(ts, (int, float)) and not isinstance(ts, bool):
        seconds = ts / 1000 if ts > 10**11 else ts
        return datetime.fromtimestamp(seconds, tz=timezone.utc).astimezone(IST).date()
    if isinstance(ts, str):
        text = ts.strip()
        if text.isdigit():
            return _parse_candle_date(int(text))
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(IST)
        return parsed.date()
    return None


def candles_to_frame(rows: Iterable[Any]) -> pd.DataFrame:
    """Normalise raw Groww candle rows ([ts, o, h, l, c, vol, oi?]) into a clean DataFrame.

    Output columns: date (datetime.date), open, high, low, close, volume.
    Rows with missing/invalid high, low or close are dropped; duplicates keep the last row.

    Groww's 1-day candles usually come back with open = None (verified Nov 2026), so a
    missing open is filled with the previous session's close, clamped into that day's
    [low, high] range (or the day's close for the first row). The breakout strategy only
    uses high/low/close; the filled open only affects how the chart draws the candle body.
    """
    records = []
    for row in rows or []:
        if not isinstance(row, (list, tuple)) or len(row) < 5:
            continue
        d = _parse_candle_date(row[0])
        if d is None:
            continue
        records.append((d, row[1], row[2], row[3], row[4], row[5] if len(row) > 5 else None))

    df = pd.DataFrame.from_records(records, columns=CANDLE_COLUMNS)
    if df.empty:
        return df
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["high", "low", "close"])
    df = df[(df["high"] > 0) & (df["low"] > 0) & (df["close"] > 0)]
    df = df.drop_duplicates(subset="date", keep="last").sort_values("date").reset_index(drop=True)

    missing_open = df["open"].isna() | (df["open"] <= 0)
    if missing_open.any():
        filled = df["close"].shift(1).fillna(df["close"]).clip(lower=df["low"], upper=df["high"])
        df.loc[missing_open, "open"] = filled[missing_open]
    return df


def prior_window(daily: pd.DataFrame, session_date: date, lookback: int) -> pd.DataFrame:
    """The `lookback` most recent completed sessions strictly before `session_date`."""
    if daily.empty:
        return daily
    return daily[daily["date"] < session_date].tail(lookback)


def _valid_price(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value) and value > 0


def classify(
    symbol: str,
    daily: pd.DataFrame,
    ltp: float | None,
    session_date: date,
    lookback: int = 5,
) -> SignalResult | None:
    """Classify one symbol. Returns None when there is not enough data to decide."""
    if daily is None or daily.empty:
        return None

    window = prior_window(daily, session_date, lookback)
    if len(window) < lookback:
        return None

    price = ltp
    if not _valid_price(price):
        # Fall back to the current session's daily close if the LTP call failed.
        today = daily[daily["date"] == session_date]
        if today.empty:
            return None
        price = float(today["close"].iloc[-1])
        if not _valid_price(price):
            return None
    price = float(price)

    high_n = float(window["high"].max())
    low_n = float(window["low"].min())
    prev_close = float(window["close"].iloc[-1])

    if price > high_n:
        signal, breakout = Signal.BULLISH, (price - high_n) / high_n * 100
    elif price < low_n:
        signal, breakout = Signal.BEARISH, (low_n - price) / low_n * 100
    else:
        signal, breakout = Signal.NEUTRAL, 0.0

    change = (price - prev_close) / prev_close * 100 if prev_close else 0.0

    return SignalResult(
        symbol=symbol,
        signal=signal,
        ltp=round(price, 2),
        high_5d=round(high_n, 2),
        low_5d=round(low_n, 2),
        prev_close=round(prev_close, 2),
        change_pct=round(change, 2),
        breakout_pct=round(breakout, 2),
        session_date=session_date,
    )


# --------------------------------------------------------------------- Version 2
# 5-Day Bullish/Bearish Reversal (new_algo2.md). Completed daily candles only:
# -1 = last completed session before today, -2..-6 = the five sessions before it.
#
# BULLISH : LOW(-1)  < LOW(-2..-6)  each  AND CLOSE(-1) > OPEN(-1)   (new 5-day low, green)
# BEARISH : HIGH(-1) > HIGH(-2..-6) each  AND CLOSE(-1) < OPEN(-1)   (new 5-day high, red)
# Entry is at today's open; each side exits when the opposite signal fires.


def completed_sessions(daily: pd.DataFrame, session_date: date) -> pd.DataFrame:
    return daily[daily["date"] < session_date]


def _v2_days(daily: pd.DataFrame | None, session_date: date, lookback: int):
    """(day -1 row, days -2..-(N+1)) or None when there is not enough history."""
    if daily is None or daily.empty:
        return None
    done = completed_sessions(daily, session_date)
    if len(done) < lookback + 1:
        return None
    return done.iloc[-1], done.iloc[-1 - lookback : -1]


def v2_open_needed(daily: pd.DataFrame | None, session_date: date, lookback: int = 5) -> date | None:
    """Date of day -1 when it made a new N-day low or high.

    For those symbols the only missing input is day -1's real open (Groww's daily
    candles carry none), so callers fetch it just for them.
    """
    days = _v2_days(daily, session_date, lookback)
    if days is None:
        return None
    y, prior = days
    new_low = float(y["low"]) < float(prior["low"].min())
    new_high = float(y["high"]) > float(prior["high"].max())
    return y["date"] if new_low or new_high else None


def classify_v2(
    symbol: str,
    daily: pd.DataFrame,
    ltp: float | None,
    prev_open: float | None,
    session_date: date,
    lookback: int = 5,
    entry_price: float | None = None,
) -> SignalResult | None:
    """Version 2 classification.

    `prev_open` is day -1's real open (None if unknown -> never a signal).
    `entry_price` is today's open, shown for signals only (None until known).
    """
    base = classify(symbol, daily, ltp, session_date, lookback)  # LTP / change % context
    days = _v2_days(daily, session_date, lookback)
    if base is None or days is None:
        return None

    y, prior = days
    y_low, y_high, y_close = float(y["low"]), float(y["high"]), float(y["close"])
    prior_low_min = float(prior["low"].min())
    prior_high_max = float(prior["high"].max())
    has_open = _valid_price(prev_open)
    green = has_open and y_close > float(prev_open)
    red = has_open and y_close < float(prev_open)

    if y_low < prior_low_min and green:
        signal, strength = Signal.BULLISH, (prior_low_min - y_low) / prior_low_min * 100
    elif y_high > prior_high_max and red:
        signal, strength = Signal.BEARISH, (y_high - prior_high_max) / prior_high_max * 100
    else:
        signal, strength = Signal.NEUTRAL, 0.0

    return base.model_copy(
        update={
            "signal": signal,
            "breakout_pct": round(strength, 2),
            "prev_open": round(float(prev_open), 2) if has_open else None,
            "prev_high": round(y_high, 2),
            "prev_low": round(y_low, 2),
            "prior_high_max": round(prior_high_max, 2),
            "prior_low_min": round(prior_low_min, 2),
            "entry_price": (
                round(float(entry_price), 2)
                if signal is not Signal.NEUTRAL and _valid_price(entry_price)
                else None
            ),
        }
    )
