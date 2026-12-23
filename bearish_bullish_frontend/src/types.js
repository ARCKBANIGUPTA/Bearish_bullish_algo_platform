// Mirrors bearish_bullish_backend/models.py – keep in sync.
// JSDoc typedefs only (no runtime code); editors use them for autocomplete.

/** @typedef {'BULLISH' | 'BEARISH' | 'NEUTRAL'} Signal */
/** @typedef {'groww' | 'mock'} DataSource */
/** @typedef {'v1' | 'v2'} StrategyVersion */

/**
 * @typedef {Object} SignalResult
 * @property {string} symbol
 * @property {Signal} signal
 * @property {number} ltp
 * @property {number} high_5d       Highest high of the previous N completed sessions
 * @property {number} low_5d        Lowest low of the previous N completed sessions
 * @property {number} prev_close
 * @property {number} change_pct    LTP vs previous session close, %
 * @property {number} breakout_pct  Distance beyond the broken level, % (0 when NEUTRAL)
 * @property {string} session_date
 * @property {number | null} [prev_open]       Version 2: day -1 open
 * @property {number | null} [prev_high]       Version 2: day -1 high
 * @property {number | null} [prev_low]        Version 2: day -1 low
 * @property {number | null} [prior_high_max]  Version 2: highest high of days -2..-6
 * @property {number | null} [prior_low_min]   Version 2: lowest low of days -2..-6
 * @property {number | null} [entry_price]     Version 2: today's open (entry), signals only
 */

/**
 * @typedef {Object} StrategyLists
 * @property {SignalResult[]} bullish
 * @property {SignalResult[]} bearish
 * @property {number} neutral_count
 * @property {string[]} failed
 */

/**
 * @typedef {Object} ScreenerSnapshot
 * @property {SignalResult[]} bullish
 * @property {SignalResult[]} bearish
 * @property {number} neutral_count
 * @property {string[]} failed
 * @property {number} universe_size
 * @property {number} lookback_days
 * @property {string} session_date
 * @property {string} scanned_at
 * @property {string | null} next_scan_at
 * @property {number} duration_ms
 * @property {DataSource} data_source
 * @property {StrategyLists} v2  Version 2 lists (the top-level lists are version 1)
 */

/**
 * @typedef {Object} DailyCandle
 * @property {string} time  Session date, YYYY-MM-DD
 * @property {number} open
 * @property {number} high
 * @property {number} low
 * @property {number} close
 * @property {number | null} volume
 */

/**
 * @typedef {Object} CandleResponse
 * @property {string} symbol
 * @property {'1d'} interval
 * @property {DailyCandle[]} candles
 * @property {number} lookback_days
 * @property {string} session_date
 * @property {SignalResult | null} signal
 */

/**
 * @typedef {{ type: 'screener_update', data: ScreenerSnapshot }
 *   | { type: 'scan_error', message: string, at: string }} WsMessage
 */

/** @typedef {'connecting' | 'open' | 'closed'} WsStatus */

export {}
