import { create } from 'zustand'

/** @typedef {import('./types').ScreenerSnapshot} ScreenerSnapshot */
/** @typedef {import('./types').StrategyVersion} StrategyVersion */

/**
 * @typedef {Object} VersionLists
 * @property {import('./types').SignalResult[]} bullish
 * @property {import('./types').SignalResult[]} bearish
 * @property {number} neutralCount
 * @property {number} failedCount
 */

const STRATEGY_KEY = 'screener.strategy'

/** @type {VersionLists} */
const EMPTY_LISTS = { bullish: [], bearish: [], neutralCount: 0, failedCount: 0 }

/** @returns {StrategyVersion} */
function loadStrategy() {
  try {
    return localStorage.getItem(STRATEGY_KEY) === 'v2' ? 'v2' : 'v1'
  } catch {
    return 'v1'
  }
}

/** @param {VersionLists} lists */
const firstSymbol = (lists) => lists.bullish[0]?.symbol ?? lists.bearish[0]?.symbol ?? null

export const useScreenerStore = create((set, get) => ({
  /** @type {import('./types').WsStatus} */
  wsStatus: 'connecting',
  /** @type {StrategyVersion} */
  strategy: loadStrategy(),
  /** Version 1: 5-day high/low breakout. */
  v1: EMPTY_LISTS,
  /** Version 2: day -1 higher low + green candle (bullish); bearish as version 1. */
  v2: EMPTY_LISTS,
  universeSize: 0,
  lookbackDays: 5,
  /** @type {string | null} */
  sessionDate: null,
  /** @type {string | null} */
  lastScanAt: null,
  /** @type {string | null} */
  nextScanAt: null,
  /** @type {import('./types').DataSource | null} */
  dataSource: null,
  /** @type {string | null} */
  scanError: null,
  /** @type {string | null} */
  selectedSymbol: null,

  setWsStatus: (wsStatus) => set({ wsStatus }),

  /** @param {StrategyVersion} strategy */
  setStrategy: (strategy) => {
    try {
      localStorage.setItem(STRATEGY_KEY, strategy)
    } catch {
      /* storage unavailable – keep the choice for this visit only */
    }
    set({ strategy })
  },

  /** @param {ScreenerSnapshot} s */
  setSnapshot: (s) => {
    // Ignore stale snapshots (e.g. REST response arriving after a newer WS push).
    const current = get().lastScanAt
    if (current && Date.parse(s.scanned_at) < Date.parse(current)) return
    /** @type {VersionLists} */
    const v1 = { bullish: s.bullish, bearish: s.bearish, neutralCount: s.neutral_count, failedCount: s.failed.length }
    /** @type {VersionLists} */
    const v2 = s.v2
      ? { bullish: s.v2.bullish, bearish: s.v2.bearish, neutralCount: s.v2.neutral_count, failedCount: s.v2.failed.length }
      : EMPTY_LISTS
    set({
      v1,
      v2,
      universeSize: s.universe_size,
      lookbackDays: s.lookback_days,
      sessionDate: s.session_date,
      lastScanAt: s.scanned_at,
      nextScanAt: s.next_scan_at,
      dataSource: s.data_source,
      scanError: null,
      // Auto-select the strongest signal of the chosen version on first load.
      selectedSymbol: get().selectedSymbol ?? firstSymbol(get().strategy === 'v2' ? v2 : v1),
    })
  },

  /** @param {string | null} scanError */
  setScanError: (scanError) => set({ scanError }),

  /** @param {string} selectedSymbol */
  selectSymbol: (selectedSymbol) => set({ selectedSymbol }),
}))
