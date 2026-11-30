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
# BULLISH : yesterday (day -1) made a higher low than every one of days -2..-(N+1)
#           AND yesterday was a green candle (close > open)
# BEARISH : identical to version 1 (LTP < lowest low of the previous N sessions)
# Days are completed daily candles strictly before the current session.


def completed_sessions(daily: pd.DataFrame, session_date: date) -> pd.DataFrame:
    return daily[daily["date"] < session_date]


def v2_open_needed(daily: pd.DataFrame | None, session_date: date, lookback: int = 5) -> date | None:
    """Date of day -1 when its low beats every low of the N days before it.

    For those symbols the only missing input for V2 bullish is yesterday's real open
    (Groww's daily candles carry none), so callers fetch it just for them.
    """
    if daily is None or daily.empty:
        return None
    done = completed_sessions(daily, session_date)
    if len(done) < lookback + 1:
        return None
    y = done.iloc[-1]
    prior = done.iloc[-1 - lookback : -1]
    return y["date"] if float(y["low"]) > float(prior["low"].max()) else None


def classify_v2(
    symbol: str,
    daily: pd.DataFrame,
    ltp: float | None,
    prev_open: float | None,
    session_date: date,
    lookback: int = 5,
) -> SignalResult | None:
    """Version 2 classification. `prev_open` is day -1's real open (None if unknown)."""
    base = classify(symbol, daily, ltp, session_date, lookback)
    if base is None:
        return None
    done = completed_sessions(daily, session_date)
    if len(done) < lookback + 1:
        return None

    y = done.iloc[-1]
    prior = done.iloc[-1 - lookback : -1]
    y_low, y_close = float(y["low"]), float(y["close"])
    prior_low_max = float(prior["low"].max())
    has_open = _valid_price(prev_open)
    fields = {
        "prev_open": round(float(prev_open), 2) if has_open else None,
        "prev_low": round(y_low, 2),
        "prior_low_max": round(prior_low_max, 2),
    }

    # Bearish rule is shared with version 1 and takes priority.
    if base.signal is Signal.BEARISH:
        return base.model_copy(update=fields)
    if has_open and y_low > prior_low_max and y_close > float(prev_open):
        cushion = (y_low - prior_low_max) / prior_low_max * 100
        return base.model_copy(
            update={**fields, "signal": Signal.BULLISH, "breakout_pct": round(cushion, 2)}
        )
    return base.model_copy(update={**fields, "signal": Signal.NEUTRAL, "breakout_pct": 0.0})
