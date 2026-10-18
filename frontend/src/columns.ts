import type { Column, Result, Row } from './api/types'
import { compact, count, fmtDate, fmtMonth, pct } from './format'

/** Readable names for the measure columns (the backend labels are just the field names). */
const LABELS: Record<string, string> = {
  sales_local: 'Sales (local)', sales_usd: 'Sales (USD)', net_sales_usd: 'Net sales (USD)',
  target_local: 'Target (local)', achievement_pct: 'Achievement', later_returns_local: 'Later returns (local)',
  achievement_net_pct: 'Achievement, net of later returns', packs: 'Packs', returned_packs: 'Packs returned',
  returned_usd: 'Credited (USD)', return_lines: 'Return lines', scans: 'Scans', sellin_packs: 'Packs sold in',
  ratio: 'Scans per pack', ratio_prior_year: 'A year earlier', change_vs_prior_year_pct: 'Change vs year earlier',
  peer_ratio: 'Peer territories', peer_ratio_prior_year: 'Peers, a year earlier', peer_change_pct: 'Peers, change',
  peer_territories: 'Peer territories (n)', sub_region_rank: 'Rank', sub_regions_ranked: 'Sub-regions ranked',
  lead_over_next_pts: 'Points worse than next', overdue_usd: 'Overdue (USD)', overdue_90_plus_usd: '90+ days (USD)',
  overdue_1_30_usd: '1–30 days (USD)', overdue_31_60_usd: '31–60 days (USD)', overdue_61_90_usd: '61–90 days (USD)',
  as_at: 'As at', outstanding_usd: 'Outstanding (USD)', not_due_usd: 'Not yet due (USD)', disputed_usd: 'Disputed (USD)',
  disputing_distributors: 'Distributors disputing', pending_credits: 'Credit notes', pending_local: 'Amount (local)',
  pending_usd: 'Amount (USD)', past_policy_credits: 'Past policy', oldest_age_days: 'Oldest (days)',
  return_rate_pct: 'Return rate', ordered_packs: 'Packs ordered in season', outside_season_packs: 'Packs outside any season',
  credits_issued: 'Credits issued', median_days: 'Median days', p90_days: '90th percentile (days)',
  pct_within_30_days: 'Within 30 days', pct_over_120_days: 'Over 120 days', longest_days: 'Longest (days)',
}

/** For metrics with many measures, the columns shown first; the rest are one click away. */
const PRIMARY: Record<string, string[]> = {
  sell_through_ratio: ['ratio', 'ratio_prior_year', 'change_vs_prior_year_pct', 'peer_ratio', 'peer_change_pct'],
  achievement_net_of_later_returns: ['achievement_net_pct', 'achievement_pct', 'sales_local', 'later_returns_local', 'target_local'],
  overdue: ['overdue_usd', 'overdue_90_plus_usd', 'as_at'],
  credits_pending: ['pending_credits', 'pending_local', 'past_policy_credits', 'oldest_age_days'],
  credit_issue_days: ['credits_issued', 'median_days', 'pct_within_30_days'],
}

const DIM_LABELS: Record<string, string> = {
  credit: 'Credit note', sub_region: 'Sub-region', scheme_type: 'Scheme type', territory: 'Territory', distributor: 'Distributor',
}

export const labelOf = (c: Column) => LABELS[c.name] ?? c.label
export const dimLabel = (c: Column) => DIM_LABELS[c.name] ?? c.label

const dataRows = (rows: Row[]) => rows.filter((r) => r.row_type !== 'total')

export interface TableColumns {
  dims: Column[]
  measures: Column[] // the ones shown
  hiddenCount: number // measure columns held back behind "Show all columns"
}

/** Which columns to show. Measure columns with no value in any row are always dropped. */
export function tableColumns(result: Result, showAll: boolean, only?: string[]): TableColumns {
  const hasTotals = result.rows.some((r) => r.row_type === 'total')
  const dims = result.columns.filter((c) => c.kind === 'dim').sort((a, b) => (hasTotals ? Number(a.name === 'currency') - Number(b.name === 'currency') : 0))
  const filled = result.columns.filter((c) => c.kind === 'measure' && result.rows.some((r) => r[c.name] != null))
  if (only) {  // the caller names the columns and their order
    const named = only.map((n) => filled.find((c) => c.name === n)).filter((c): c is Column => !!c)
    return { dims, measures: named, hiddenCount: 0 }
  }
  const primary = PRIMARY[result.metric_id]
  const picked = primary && !showAll ? filled.filter((c) => primary.includes(c.name)) : filled
  const chosen = filled.length - picked.length <= 1 ? filled : picked // one held-back column is not worth a control
  return { dims, measures: chosen, hiddenCount: filled.length - chosen.length }
}

/** Calendar quarter start (the backend's quarter dimension) as a fiscal quarter: 1 Oct 2025 -> "FY2026 Q1". */
export function fiscalQuarter(iso: string): string {
  const [y, m] = iso.slice(0, 7).split('-').map(Number)
  const q = Math.floor(((m + 2) % 12) / 3) + 1
  return `FY${m >= 10 ? y + 1 : y} Q${q}`
}

export function dimText(name: string, v: Row[string]): string {
  if (v == null) return '–'
  if (name === 'month') return fmtMonth(String(v))
  if (name === 'quarter') return fiscalQuarter(String(v))
  return String(v)
}

export function measureText(c: Column, v: Row[string]): string {
  if (v == null || typeof v === 'boolean') return '–'
  if (typeof v === 'string') return c.unit === 'date' ? fmtDate(v) : v
  switch (c.unit) {
    case 'usd':
    case 'local':
      return compact(v)
    case 'pct':
      if (c.name.includes('change')) return `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(1)}%`
      return pct(v, c.name.includes('return_rate') ? 2 : 1)
    case 'ratio':
      return v.toFixed(2)
    default:
      return count(v)
  }
}

/**
 * Rows in reading order. The backend lists currency first and appends the converted TOTAL rows at the end; reading the
 * table by month, each TOTAL belongs under the currency rows it adds up, so rows are grouped by the other dimensions
 * and the total comes last in its group. Without total rows the order is left as it came.
 */
export function readingOrder(result: Result): Row[] {
  if (!result.rows.some((r) => r.row_type === 'total')) return result.rows
  const others = result.columns.filter((c) => c.kind === 'dim' && c.name !== 'currency').map((c) => c.name)
  const key = (r: Row) => others.map((d) => String(r[d])).join('|')
  return result.rows
    .map((r, i) => ({ r, i }))
    .sort((a, b) => (key(a.r) < key(b.r) ? -1 : key(a.r) > key(b.r) ? 1 : Number(a.r.row_type === 'total') - Number(b.r.row_type === 'total') || a.i - b.i))
    .map((x) => x.r)
}

export { dataRows }
