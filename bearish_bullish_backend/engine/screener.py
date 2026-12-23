"""Background screener: daily-candle cache + 5-minute LTP scans + WebSocket broadcast."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, datetime

import pandas as pd

from config import Settings
from engine.groww_client import (
    AccessForbiddenError,
    MarketDataClient,
    MarketDataError,
    NotAuthenticatedError,
)
from engine.market_time import IST, MARKET_OPEN, is_market_open, next_scan_time, now_ist
from engine.strategy import classify, classify_v2, completed_sessions, v2_open_needed
from models import (
    ScanErrorMessage,
    ScreenerSnapshot,
    ScreenerUpdateMessage,
    Signal,
    SignalResult,
    StrategyLists,
)
from ws import ConnectionManager

logger = logging.getLogger(__name__)

CHART_CACHE_TTL_SEC = 300
MAX_SLEEP_CHUNK_SEC = 30  # re-check the clock regularly (laptop sleep, clock changes)


def _chunks(items: list[str], size: int) -> list[list[str]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _split(results: dict[str, SignalResult]) -> tuple[list[SignalResult], list[SignalResult]]:
    """Bullish and bearish results, strongest breakout first."""
    def pick(signal: Signal) -> list[SignalResult]:
        return sorted(
            (r for r in results.values() if r.signal == signal),
            key=lambda r: r.breakout_pct, reverse=True,
        )
    return pick(Signal.BULLISH), pick(Signal.BEARISH)


class Screener:
    def __init__(self, client: MarketDataClient, ws: ConnectionManager, settings: Settings) -> None:
        self.client = client
        self.ws = ws
        self.settings = settings
        self.universe: list[str] = []
        self.latest: ScreenerSnapshot | None = None
        self.results: dict[str, SignalResult] = {}
        self.results_v2: dict[str, SignalResult] = {}
        # (symbol, session date) -> real open (None = Groww had none). Version 2 needs day -1's
        # open for the green/red check and today's open as the entry price.
        self._opens: dict[tuple[str, date], float | None] = {}
        self.session_date: date | None = None
        self.last_error: str | None = None
        self._daily: dict[str, tuple[float, pd.DataFrame]] = {}  # symbol -> (fetched_at, df)
        self._daily_session: date | None = None
        self._scan_lock = asyncio.Lock()
        self._universe_loaded_on: date | None = None

    # ------------------------------------------------------------------ universe
    async def ensure_universe(self) -> None:
        today = now_ist().date()
        if self.universe and self._universe_loaded_on == today:
            return
        self.universe = await self.client.load_universe()
        self._universe_loaded_on = today

    # -------------------------------------------------------------- daily candles
    async def _fetch_one(self, symbol: str) -> pd.DataFrame:
        df = await self.client.fetch_daily_candles(symbol, self.settings.history_calendar_days)
        self._daily[symbol] = (time.monotonic(), df)
        return df

    async def refresh_daily_candles(self, symbols: list[str]) -> list[str]:
        """Fetch daily candles in batches of `batch_size` per `batch_window_sec` (10/sec).

        Returns the symbols that failed. Aborts early on HTTP 403 (no data entitlement)
        instead of burning ~200 doomed requests.
        """
        failed: list[str] = []
        batches = _chunks(symbols, self.settings.batch_size)
        started = time.monotonic()
        for i, batch in enumerate(batches, start=1):
            batch_start = time.monotonic()
            results = await asyncio.gather(*(self._fetch_one(s) for s in batch), return_exceptions=True)
            for symbol, res in zip(batch, results):
                if isinstance(res, AccessForbiddenError):
                    raise res
                if isinstance(res, NotAuthenticatedError):
                    raise res
                if isinstance(res, BaseException):
                    failed.append(symbol)
                    msg = res.message if isinstance(res, MarketDataError) else repr(res)
                    logger.warning("Daily candles failed for %s: %s", symbol, msg)
            elapsed = time.monotonic() - batch_start
            # Explicit throttle: one batch of 10 symbols per second.
            if i < len(batches):
                await asyncio.sleep(max(0.0, self.settings.batch_window_sec - elapsed))
        logger.info(
            "Daily candles refreshed: %d symbols, %d failed, %.1fs",
            len(symbols), len(failed), time.monotonic() - started,
        )
        return failed

    async def _fetch_opens(self, wanted: dict[str, date], label: str, cache_missing: bool) -> None:
        """Fetch real session opens (hourly candles) in throttled batches.

        `cache_missing=False` leaves "no candle yet" un-cached so it is retried next scan.
        """
        if not wanted:
            return
        started = time.monotonic()
        symbols = list(wanted)
        for batch in _chunks(symbols, self.settings.batch_size):
            results = await asyncio.gather(
                *(self.client.fetch_session_open(s, wanted[s]) for s in batch), return_exceptions=True
            )
            for symbol, res in zip(batch, results):
                if isinstance(res, (AccessForbiddenError, NotAuthenticatedError)):
                    raise res
                if isinstance(res, BaseException):
                    msg = res.message if isinstance(res, MarketDataError) else repr(res)
                    logger.warning("Session open failed for %s: %s", symbol, msg)
                    continue  # not cached -> retried next scan
                if res is not None or cache_missing:
                    self._opens[(symbol, wanted[symbol])] = res
        logger.info("V2 %s fetched: %d symbols in %.1fs", label, len(symbols), time.monotonic() - started)

    async def refresh_prev_opens(self, session_date: date) -> None:
        """Day -1's real open, only for symbols whose day -1 made a new N-day low or high
        (the only ones where the candle colour can decide a V2 signal)."""
        wanted: dict[str, date] = {}
        for symbol in self.universe:
            d = v2_open_needed(self.daily_frame(symbol), session_date, self.settings.lookback_days)
            if d is not None and (symbol, d) not in self._opens:
                wanted[symbol] = d
        await self._fetch_opens(wanted, "day -1 opens", cache_missing=True)

    async def refresh_entry_opens(self, symbols: list[str], session_date: date) -> bool:
        """Today's open (the V2 entry price) for signal symbols, once the session has opened.
        Returns True if anything new was fetched."""
        if now_ist() < datetime.combine(session_date, MARKET_OPEN, tzinfo=IST):
            return False
        wanted = {s: session_date for s in symbols if self._opens.get((s, session_date)) is None}
        await self._fetch_opens(wanted, "entry opens", cache_missing=False)
        return any(self._opens.get((s, session_date)) is not None for s in wanted)

    def prev_open_for(self, symbol: str, daily: pd.DataFrame, session_date: date) -> float | None:
        """Cached open of the frame's actual day -1."""
        done = completed_sessions(daily, session_date)
        if done.empty:
            return None
        return self._opens.get((symbol, done["date"].iloc[-1]))

    def entry_open_for(self, symbol: str, session_date: date) -> float | None:
        return self._opens.get((symbol, session_date))

    def _classify_all_v2(
        self, ltps: dict[str, float], session_date: date
    ) -> tuple[dict[str, SignalResult], set[str]]:
        results: dict[str, SignalResult] = {}
        failed: set[str] = set()
        lookback = self.settings.lookback_days
        for symbol in self.universe:
            df = self.daily_frame(symbol)
            res = None
            if df is not None:
                prev_open = self.prev_open_for(symbol, df, session_date)
                res = classify_v2(
                    symbol, df, ltps.get(symbol), prev_open, session_date, lookback,
                    entry_price=self.entry_open_for(symbol, session_date),
                )
                if res is not None and prev_open is None and v2_open_needed(df, session_date, lookback):
                    res = None  # candle colour decides the signal but the open is unknown
            if res is None:
                failed.add(symbol)
            else:
                results[symbol] = res
        return results, failed

    def daily_frame(self, symbol: str) -> pd.DataFrame | None:
        entry = self._daily.get(symbol)
        return entry[1] if entry else None

    async def chart_frame(self, symbol: str) -> pd.DataFrame:
        """Daily candles for charting; re-fetched if older than 5 minutes (today's candle moves)."""
        entry = self._daily.get(symbol)
        if entry and time.monotonic() - entry[0] < CHART_CACHE_TTL_SEC:
            return entry[1]
        return await self._fetch_one(symbol)

    # ---------------------------------------------------------------------- scan
    async def run_scan(self) -> ScreenerSnapshot:
        async with self._scan_lock:
            started = time.monotonic()
            await self.client.authenticate()
            await self.ensure_universe()

            session_date = await self.client.get_session_date()
            failed: set[str] = set()

            if self._daily_session != session_date or not self._daily:
                logger.info("New session %s – refreshing daily candles", session_date)
                failed.update(await self.refresh_daily_candles(self.universe))
                self._daily_session = session_date
                self._opens = {}
            else:
                missing = [s for s in self.universe if s not in self._daily]
                if missing:
                    failed.update(await self.refresh_daily_candles(missing))
            await self.refresh_prev_opens(session_date)

            ltps: dict[str, float] = {}
            for batch in _chunks(self.universe, self.settings.ltp_batch_size):
                try:
                    ltps.update(await self.client.fetch_ltp(batch))
                except (AccessForbiddenError, NotAuthenticatedError):
                    raise
                except MarketDataError as exc:
                    logger.warning("LTP batch failed (%d symbols): %s", len(batch), exc.message)

            results: dict[str, SignalResult] = {}
            for symbol in self.universe:
                df = self.daily_frame(symbol)
                res = classify(symbol, df, ltps.get(symbol), session_date, self.settings.lookback_days) if df is not None else None
                if res is None:
                    failed.add(symbol)
                else:
                    results[symbol] = res

            bullish, bearish = _split(results)

            # Version 2: same LTPs and daily candles, plus real session opens.
            results_v2, failed_v2 = self._classify_all_v2(ltps, session_date)
            signal_symbols = [s for s, r in results_v2.items() if r.signal is not Signal.NEUTRAL]
            if await self.refresh_entry_opens(signal_symbols, session_date):
                results_v2, failed_v2 = self._classify_all_v2(ltps, session_date)
            bullish_v2, bearish_v2 = _split(results_v2)
            v2 = StrategyLists(
                bullish=bullish_v2,
                bearish=bearish_v2,
                neutral_count=sum(1 for r in results_v2.values() if r.signal == Signal.NEUTRAL),
                failed=sorted(failed_v2),
            )

            now = now_ist()
            snapshot = ScreenerSnapshot(
                bullish=bullish,
                bearish=bearish,
                neutral_count=sum(1 for r in results.values() if r.signal == Signal.NEUTRAL),
                failed=sorted(failed),
                universe_size=len(self.universe),
                lookback_days=self.settings.lookback_days,
                session_date=session_date,
                scanned_at=now,
                next_scan_at=next_scan_time(now, self.settings.scan_interval_sec, self.settings.only_market_hours),
                duration_ms=int((time.monotonic() - started) * 1000),
                data_source=self.client.data_source,  # type: ignore[arg-type]
                v2=v2,
            )
            self.results = results
            self.results_v2 = results_v2
            self.session_date = session_date
            self.latest = snapshot
            self.last_error = None
            logger.info(
                "Scan done: %d bullish, %d bearish, %d neutral, %d failed in %dms",
                len(bullish), len(bearish), snapshot.neutral_count, len(failed), snapshot.duration_ms,
            )
            logger.info(
                "V2: %d bullish, %d bearish, %d neutral, %d failed",
                len(bullish_v2), len(bearish_v2), v2.neutral_count, len(failed_v2),
            )
            await self.ws.broadcast(self.update_message())
            return snapshot

    def update_message(self) -> dict | None:
        if self.latest is None:
            return None
        return ScreenerUpdateMessage(data=self.latest).model_dump(mode="json")

    async def _report_error(self, message: str) -> None:
        self.last_error = message
        await self.ws.broadcast(ScanErrorMessage(message=message, at=now_ist()).model_dump(mode="json"))

    # ---------------------------------------------------------------------- loop
    async def loop(self) -> None:
        """Scan at startup (retrying until one succeeds, even off-hours), then on every
        5-minute boundary – during market hours only, unless only_market_hours=False."""
        error_backoff = 30
        while True:
            try:
                needs_initial = self.latest is None
                if needs_initial or not self.settings.only_market_hours or is_market_open(now_ist()):
                    await self.run_scan()
                error_backoff = 30
                target = next_scan_time(now_ist(), self.settings.scan_interval_sec, self.settings.only_market_hours)
            except asyncio.CancelledError:
                raise
            except MarketDataError as exc:
                logger.error("Scan failed: %s", exc.message)
                await self._report_error(exc.message)
                target = datetime.fromtimestamp(time.time() + error_backoff, tz=IST)
                error_backoff = min(error_backoff * 2, self.settings.scan_interval_sec)
            except Exception as exc:
                logger.exception("Unexpected scan failure")
                await self._report_error(f"Unexpected scan failure: {type(exc).__name__}")
                target = datetime.fromtimestamp(time.time() + error_backoff, tz=IST)
                error_backoff = min(error_backoff * 2, self.settings.scan_interval_sec)
            if self.latest is not None and self.last_error is None:
                self.latest.next_scan_at = target
            logger.info("Next scan at %s", target.strftime("%Y-%m-%d %H:%M:%S %Z"))
            while (remaining := (target - now_ist()).total_seconds()) > 0:
                await asyncio.sleep(min(remaining, MAX_SLEEP_CHUNK_SEC))
