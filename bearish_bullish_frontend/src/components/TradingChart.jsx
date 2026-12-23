import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  LineStyle,
  createChart,
} from 'lightweight-charts'
import { useEffect, useRef, useState } from 'react'
import { fetchCandles, isAbortError } from '../services/api'
import { formatDate, formatPct, formatPrice } from '../format'
import { useScreenerStore } from '../store'

const COLORS = {
  bg: '#020617',
  grid: '#1e293b',
  text: '#94a3b8',
  up: '#10b981',
  down: '#f43f5e',
  ltp: '#e2e8f0',
  entry: '#38bdf8',
}

const SIGNAL_BADGE = {
  BULLISH: 'bg-emerald-500/20 text-emerald-300',
  BEARISH: 'bg-rose-500/20 text-rose-300',
  NEUTRAL: 'bg-slate-700 text-slate-300',
}

/** @typedef {{ key: string, version?: string, data?: import('../types').CandleResponse, error?: string }} FetchState */

export function TradingChart() {
  const symbol = useScreenerStore((s) => s.selectedSymbol)
  const lastScanAt = useScreenerStore((s) => s.lastScanAt)
  const strategy = useScreenerStore((s) => s.strategy)

  /** @type {import('react').RefObject<HTMLDivElement | null>} */
  const containerRef = useRef(null)
  /** @type {import('react').RefObject<import('lightweight-charts').IChartApi | null>} */
  const chartRef = useRef(null)
  /** @type {import('react').RefObject<import('lightweight-charts').ISeriesApi<'Candlestick'> | null>} */
  const seriesRef = useRef(null)
  /** @type {import('react').RefObject<import('lightweight-charts').IPriceLine[]>} */
  const priceLinesRef = useRef([])
  /** @type {import('react').RefObject<string | null>} */
  const fittedSymbolRef = useRef(null)

  const [retry, setRetry] = useState(0)
  const [state, setState] = useState(/** @type {FetchState} */ ({ key: '' }))

  // Re-fetch on symbol/version change, on every new scan (keeps today's candle live) and on retry.
  const requestKey = symbol ? `${symbol}|${strategy}|${lastScanAt ?? ''}|${retry}` : ''
  const loading = !!symbol && state.key !== requestKey
  const data =
    state.data && state.data.symbol === symbol && state.version === strategy ? state.data : undefined
  const isV2 = strategy === 'v2'

  // ---- create the chart once
  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const chart = createChart(el, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: COLORS.bg }, textColor: COLORS.text },
      grid: { vertLines: { color: COLORS.grid }, horzLines: { color: COLORS.grid } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: COLORS.grid },
      timeScale: { borderColor: COLORS.grid, rightOffset: 4, barSpacing: 10 },
    })
    seriesRef.current = chart.addSeries(CandlestickSeries, {
      upColor: COLORS.up,
      downColor: COLORS.down,
      wickUpColor: COLORS.up,
      wickDownColor: COLORS.down,
      borderVisible: false,
    })
    chartRef.current = chart
    return () => {
      chart.remove()
      chartRef.current = null
      seriesRef.current = null
      priceLinesRef.current = []
      fittedSymbolRef.current = null
    }
  }, [])

  // ---- fetch candles (aborts the in-flight request when the symbol changes)
  useEffect(() => {
    if (!symbol) return
    const key = `${symbol}|${strategy}|${lastScanAt ?? ''}|${retry}`
    const controller = new AbortController()
    fetchCandles(symbol, strategy, controller.signal)
      .then((res) => setState({ key, version: strategy, data: res }))
      .catch((err) => {
        if (isAbortError(err)) return
        setState({ key, error: err instanceof Error ? err.message : 'Failed to load candles' })
      })
    return () => controller.abort()
  }, [symbol, strategy, lastScanAt, retry])

  // ---- push data + breakout levels into the chart
  useEffect(() => {
    const series = seriesRef.current
    const chart = chartRef.current
    if (!series || !chart) return

    for (const line of priceLinesRef.current) series.removePriceLine(line)
    priceLinesRef.current = []

    if (!data) {
      if (!symbol) series.setData([])
      return
    }

    series.setData(
      data.candles.map((c) => ({ time: c.time, open: c.open, high: c.high, low: c.low, close: c.close })),
    )

    const sig = data.signal
    const n = data.lookback_days
    if (sig && isV2 && sig.prior_low_min != null && sig.prior_high_max != null) {
      // Yesterday's own candle is on the chart; the lines are the levels it is compared with.
      priceLinesRef.current = [
        series.createPriceLine({
          price: sig.prior_low_min, color: COLORS.up, lineWidth: 1, lineStyle: LineStyle.Dashed,
          axisLabelVisible: true, title: `Low −2…−${n + 1}`,
        }),
        series.createPriceLine({
          price: sig.prior_high_max, color: COLORS.down, lineWidth: 1, lineStyle: LineStyle.Dashed,
          axisLabelVisible: true, title: `High −2…−${n + 1}`,
        }),
        series.createPriceLine({
          price: sig.ltp, color: COLORS.ltp, lineWidth: 1, lineStyle: LineStyle.Dotted,
          axisLabelVisible: true, title: 'LTP',
        }),
      ]
      if (sig.entry_price != null) {
        priceLinesRef.current.push(
          series.createPriceLine({
            price: sig.entry_price, color: COLORS.entry, lineWidth: 1, lineStyle: LineStyle.Solid,
            axisLabelVisible: true, title: 'Entry',
          }),
        )
      }
    } else if (sig) {
      priceLinesRef.current = [
        series.createPriceLine({
          price: sig.high_5d, color: COLORS.up, lineWidth: 1, lineStyle: LineStyle.Dashed,
          axisLabelVisible: true, title: `${data.lookback_days}D High`,
        }),
        series.createPriceLine({
          price: sig.low_5d, color: COLORS.down, lineWidth: 1, lineStyle: LineStyle.Dashed,
          axisLabelVisible: true, title: `${data.lookback_days}D Low`,
        }),
        series.createPriceLine({
          price: sig.ltp, color: COLORS.ltp, lineWidth: 1, lineStyle: LineStyle.Dotted,
          axisLabelVisible: true, title: 'LTP',
        }),
      ]
    }

    // Only reset the viewport when switching symbols, not on periodic refreshes.
    if (fittedSymbolRef.current !== data.symbol) {
      chart.timeScale().fitContent()
      fittedSymbolRef.current = data.symbol
    }
  }, [data, symbol, isV2])

  const sig = data?.signal ?? null
  const error = state.key === requestKey ? state.error : undefined

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-slate-950">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-b border-slate-800 px-4 py-2">
        <h2 className="text-lg font-semibold text-slate-100">{symbol ?? 'Select a symbol'}</h2>
        {sig && (
          <>
            <span className={`rounded px-2 py-0.5 text-xs font-semibold ${SIGNAL_BADGE[sig.signal]}`}>
              {sig.signal}
            </span>
            <span className="text-sm tabular-nums text-slate-200">
              LTP {formatPrice(sig.ltp)}{' '}
              <span className={sig.change_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                {formatPct(sig.change_pct)}
              </span>
            </span>
            {isV2 && sig.prev_low != null && sig.prev_high != null ? (
              <span className="text-xs tabular-nums text-slate-400">
                Yesterday O {sig.prev_open != null ? formatPrice(sig.prev_open) : '—'} · H{' '}
                {formatPrice(sig.prev_high)} · L {formatPrice(sig.prev_low)} · C {formatPrice(sig.prev_close)}
                {' '}| days −2…−{(data?.lookback_days ?? 5) + 1}{' '}
                <span className="text-emerald-300">{formatPrice(sig.prior_low_min ?? 0)}</span> –{' '}
                <span className="text-rose-300">{formatPrice(sig.prior_high_max ?? 0)}</span>
                {sig.entry_price != null && (
                  <> · Entry <span className="text-sky-300">{formatPrice(sig.entry_price)}</span></>
                )}
              </span>
            ) : (
              <span className="text-xs tabular-nums text-slate-400">
                {data?.lookback_days}D range{' '}
                <span className="text-rose-300">{formatPrice(sig.low_5d)}</span> –{' '}
                <span className="text-emerald-300">{formatPrice(sig.high_5d)}</span>
              </span>
            )}
            {sig.signal !== 'NEUTRAL' && (
              <span className="text-xs text-slate-400">
                {isV2 ? (sig.signal === 'BULLISH' ? 'new low by' : 'new high by') : 'breakout'}{' '}
                {formatPct(sig.breakout_pct, false)}
              </span>
            )}
          </>
        )}
        <span className="ml-auto text-xs text-slate-500">
          Daily · session {formatDate(data?.session_date ?? null)}
        </span>
      </div>

      <div className="relative min-h-0 flex-1">
        <div ref={containerRef} className="absolute inset-0" />

        {!symbol && (
          <Overlay>Pick a stock from the screener to plot its daily chart.</Overlay>
        )}
        {symbol && loading && !data && <Overlay><Spinner /> Loading {symbol}…</Overlay>}
        {symbol && error && (
          <Overlay>
            <div className="flex max-w-md flex-col items-center gap-3 text-center">
              <p className="text-rose-300">Couldn’t load {symbol}</p>
              <p className="text-xs text-slate-400">{error}</p>
              <button
                type="button"
                onClick={() => setRetry((n) => n + 1)}
                className="rounded-md bg-slate-800 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-700"
              >
                Retry
              </button>
            </div>
          </Overlay>
        )}

        {data && (
          <div className="pointer-events-none absolute left-3 top-3 z-10 flex gap-3 rounded bg-slate-900/80 px-2 py-1 text-[11px] text-slate-300">
            {isV2 ? (
              <>
                <Legend color={COLORS.up} label={`Low −2…−${data.lookback_days + 1}`} lineStyle="dashed" />
                <Legend color={COLORS.down} label={`High −2…−${data.lookback_days + 1}`} lineStyle="dashed" />
                <Legend color={COLORS.entry} label="Entry" lineStyle="solid" />
              </>
            ) : (
              <>
                <Legend color={COLORS.up} label={`${data.lookback_days}D High`} lineStyle="dashed" />
                <Legend color={COLORS.down} label={`${data.lookback_days}D Low`} lineStyle="dashed" />
              </>
            )}
            <Legend color={COLORS.ltp} label="LTP" lineStyle="dotted" />
          </div>
        )}
      </div>
    </section>
  )
}

/** @param {{ children: import('react').ReactNode }} props */
function Overlay({ children }) {
  return (
    <div className="absolute inset-0 z-20 flex items-center justify-center gap-2 bg-slate-950/70 text-sm text-slate-400">
      {children}
    </div>
  )
}

function Spinner() {
  return <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-slate-200" aria-hidden />
}

/** @param {{ color: string, label: string, lineStyle: 'solid' | 'dashed' | 'dotted' }} props */
function Legend({ color, label, lineStyle }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className="inline-block w-4 border-t-2" style={{ borderColor: color, borderStyle: lineStyle }} />
      {label}
    </span>
  )
}
