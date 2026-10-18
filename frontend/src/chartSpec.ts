import type { Result, Row } from './api/types'
import { compact, count, fmtMonth, pct, signedPct } from './format'

export type ChartUnit = 'pct' | 'signedPct' | 'ratio' | 'money' | 'number'

export interface Series {
  key: string
  label: string
  values: (number | null)[] // one per month, null where there is no value
  tips: (string | null)[] // the extra words shown after the value in the tooltip
  tone: 0 | 1 | 2 | 3 | 'earlier' // palette slot in fixed order; 'earlier' is the dashed, muted year-earlier line
}

export interface ChartView {
  id: string
  label: string // the toggle button
  title: string
  unit: ChartUnit
  series: Series[]
}

export interface ChartSpec {
  months: string[] // ISO dates, oldest first
  views: ChartView[]
}

const MAX_GROUPS = 4

/** The one measure charted for each metric that can be split by month, with its unit. */
const SINGLE: Record<string, { measure: string; unit: ChartUnit; title: string }> = {
  sales_gross: { measure: 'sales_local', unit: 'money', title: 'Sales by month' },
  net_sales: { measure: 'net_sales_usd', unit: 'money', title: 'Net sales (USD) by month' },
  sales_packs: { measure: 'packs', unit: 'number', title: 'Packs sold in, by month' },
  returns: { measure: 'returned_usd', unit: 'money', title: 'Credited for returns (USD), by month' },
  return_rate_period: { measure: 'return_rate_pct', unit: 'pct', title: 'Return rate (Finance), by month' },
  credit_issue_days: { measure: 'median_days', unit: 'number', title: 'Median days to issue a credit note, by month' },
}

const n = (r: Row | undefined, k: string) => (r && typeof r[k] === 'number' ? (r[k] as number) : null)

/**
 * A small line chart, when the result has a month dimension and at least three months. Returns null when a chart
 * would mislead: fewer than three months, several currencies with no converted total, or more than four lines.
 */
export function chartSpec(result: Result): ChartSpec | null {
  const dims = result.columns.filter((c) => c.kind === 'dim').map((c) => c.name)
  if (!dims.includes('month')) return null
  const totals = result.rows.filter((r) => r.row_type === 'total')
  // several currencies are charted through the backend's converted USD total, never side by side
  const rows = totals.length ? totals : result.rows.filter((r) => r.row_type !== 'total')
  const groupDims = dims.filter((d) => d !== 'month' && !(totals.length && d === 'currency'))
  const months = [...new Set(rows.map((r) => String(r.month)))].sort()
  if (months.length < 3) return null

  const groups = new Map<string, Row[]>()
  for (const r of rows) {
    const key = groupDims.map((d) => String(r[d])).join(' · ')
    groups.set(key, [...(groups.get(key) ?? []), r])
  }
  if (groups.size > MAX_GROUPS) return null
  if (!totals.length && groupDims.includes('currency') && new Set(rows.map((r) => r.currency)).size > 1) return null

  const at = (g: Row[], month: string) => g.find((r) => String(r.month) === month)

  if (result.metric_id === 'sell_through_ratio') {
    if (groups.size !== 1) return null
    const g = [...groups.values()][0]
    const col = (k: string) => months.map((m) => n(at(g, m), k))
    const hasPeers = col('peer_ratio').some((v) => v != null)
    const ratio = (k: string, m: string) => n(at(g, m), k)?.toFixed(2)
    const yoy: ChartView = {
      id: 'yoy', label: 'Change vs year earlier', unit: 'signedPct',
      title: 'Scans per pack sold in: change against the same month a year earlier',
      series: [
        { key: 'own', label: 'This selection', tone: 0, values: col('change_vs_prior_year_pct'),
          tips: months.map((m) => `${ratio('ratio', m)} against ${ratio('ratio_prior_year', m)} a year earlier`) },
        ...(hasPeers ? [{ key: 'peer', label: 'Peer territories', tone: 1 as const, values: col('peer_change_pct'),
          tips: months.map((m) => `${ratio('peer_ratio', m)} against ${ratio('peer_ratio_prior_year', m)} a year earlier`) }] : []),
      ],
    }
    const levels: ChartView = {
      id: 'levels', label: 'Ratio levels', unit: 'ratio', title: 'Scans per pack sold in, by month',
      series: [
        { key: 'own', label: 'This selection', tone: 0, values: col('ratio'), tips: months.map(() => null) },
        { key: 'earlier', label: 'Same month a year earlier', tone: 'earlier', values: col('ratio_prior_year'), tips: months.map(() => null) },
        ...(hasPeers ? [{ key: 'peer', label: 'Peer territories', tone: 1 as const, values: col('peer_ratio'), tips: months.map(() => null) }] : []),
      ],
    }
    return { months, views: [yoy, levels] }
  }

  const spec = SINGLE[result.metric_id]
  if (!spec) return null
  const measure = totals.length && result.metric_id === 'sales_gross' ? 'sales_usd' : spec.measure
  const title = totals.length ? 'Sales by month, all currencies (USD, converted for comparison)' : spec.title
  const series: Series[] = [...groups.entries()].map(([key, g], i) => ({
    key, label: key || spec.title, tone: i as 0 | 1 | 2 | 3, values: months.map((m) => n(at(g, m), measure)), tips: months.map(() => null),
  }))
  return { months, views: [{ id: 'main', label: spec.title, title, unit: spec.unit, series }] }
}

export function formatValue(unit: ChartUnit, v: number): string {
  switch (unit) {
    case 'signedPct': return signedPct(v)
    case 'pct': return pct(v, 2)
    case 'ratio': return v.toFixed(2)
    case 'money': return compact(v)
    default: return count(v)
  }
}

export const monthName = fmtMonth
