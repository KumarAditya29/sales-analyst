import type { Answer, Result, Row } from './api/types'
import { compact, count, fmtDate, money, pct, signedPct } from './format'

export interface Headline {
  prefix?: string // currency code, shown small before the number
  value: string
  label: string
  detail?: string
  note?: string // a limit on how to read the number
}

const num = (r: Row, k: string) => r[k] as number | null

/**
 * The one big number of an answer, chosen per metric. Rules:
 * - a paired answer (two owners' definitions) has none: neither owner's figure is crowned;
 * - a split answer (by territory, month, ...) has none: the table and chart carry it;
 * - a result across currencies has one only when the backend supplies a converted total, and says so.
 */
export function headlineFor(answer: Answer): Headline | null {
  return answer.results.length === 1 ? headlineForResult(answer.results[0]) : null
}

/** The same choice for one result, so each column of a paired answer can show its own figure. */
export function headlineForResult(result: Result): Headline | null {
  if (result.columns.some((c) => c.kind === 'dim' && c.name !== 'currency')) return null
  const data = result.rows.filter((r) => r.row_type !== 'total')
  const total = result.rows.find((r) => r.row_type === 'total')
  if (!data.length) return null
  return pick(result, data, total)
}

function pick(result: Result, data: Row[], total: Row | undefined): Headline | null {
  const one = data.length === 1 ? data[0] : null
  const ccy = (r: Row) => String(r.currency)
  switch (result.metric_id) {
    case 'sales_gross':
      if (total && num(total, 'sales_usd') != null)
        return { prefix: 'USD', value: compact(num(total, 'sales_usd')!), label: 'Sales, all currencies',
          note: 'Converted to USD for comparison. Not the official definition.' }
      return one && { prefix: ccy(one), value: compact(num(one, 'sales_local')!), label: 'Sales (gross)' }
    case 'net_sales':
      return one && { prefix: 'USD', value: compact(num(one, 'net_sales_usd')!), label: 'Net sales' }
    case 'target_achievement':
      return one && num(one, 'achievement_pct') != null ? {
        value: pct(num(one, 'achievement_pct')!), label: 'Target achievement',
        detail: `Sales ${money(num(one, 'sales_local')!, ccy(one))} against a target of ${money(num(one, 'target_local')!, ccy(one))}` } : null
    case 'achievement_net_of_later_returns':
      return one && num(one, 'achievement_net_pct') != null ? {
        value: pct(num(one, 'achievement_net_pct')!), label: 'Target achievement, net of later returns',
        detail: `${pct(num(one, 'achievement_pct')!)} on gross sales, before ${money(num(one, 'later_returns_local')!, ccy(one))} of later returns` } : null
    case 'sales_packs':
      return one && { value: count(num(one, 'packs')!), label: 'Packs sold in' }
    case 'returns':
      return one && { prefix: 'USD', value: compact(num(one, 'returned_usd')!), label: 'Credited for returns',
        detail: `${count(num(one, 'returned_packs')!)} packs on ${count(num(one, 'return_lines')!)} return lines` }
    case 'sell_through_ratio': {
      if (!one || num(one, 'ratio') == null) return null
      const parts: string[] = []
      if (num(one, 'ratio_prior_year') != null)
        parts.push(`${num(one, 'ratio_prior_year')!.toFixed(2)} a year earlier (${signedPct(num(one, 'change_vs_prior_year_pct')!)})`)
      if (num(one, 'peer_ratio') != null)
        parts.push(`peer territories ${num(one, 'peer_ratio')!.toFixed(2)} (${signedPct(num(one, 'peer_change_pct')!)})`)
      return { value: num(one, 'ratio')!.toFixed(2), label: 'Scans per pack sold in', detail: parts.join(' · ') || undefined }
    }
    case 'overdue':
      return one && { prefix: 'USD', value: compact(num(one, 'overdue_usd')!), label: 'Overdue receivables',
        detail: `${money(num(one, 'overdue_90_plus_usd')!, 'USD')} is 90+ days past due`,
        note: one.as_at ? `Balance at ${fmtDate(String(one.as_at))}` : undefined }
    case 'receivables_outstanding':
      return one && { prefix: 'USD', value: compact(num(one, 'outstanding_usd')!), label: 'Receivables outstanding',
        detail: `${money(num(one, 'not_due_usd')!, 'USD')} is not yet due`, note: one.as_at ? `Balance at ${fmtDate(String(one.as_at))}` : undefined }
    case 'disputed':
      return one && { prefix: 'USD', value: compact(num(one, 'disputed_usd')!), label: 'Withheld by distributors',
        detail: `${count(num(one, 'disputing_distributors')!)} distributors disputing`, note: one.as_at ? `Balance at ${fmtDate(String(one.as_at))}` : undefined }
    case 'credits_pending': {
      const n = data.reduce((s, r) => s + (num(r, 'pending_credits') ?? 0), 0)
      const late = data.reduce((s, r) => s + (num(r, 'past_policy_credits') ?? 0), 0)
      return { value: count(n), label: 'Credit notes pending', detail: `${count(late)} past the 30-day issue policy` }
    }
    case 'credit_issue_days':
      return one && num(one, 'median_days') != null ? { value: `${count(num(one, 'median_days')!)} days`, label: 'Median time to issue a credit note',
        detail: `${pct(num(one, 'pct_within_30_days')!)} within the 30-day policy` } : null
    case 'return_rate_period':
      return one && num(one, 'return_rate_pct') != null ? { value: pct(num(one, 'return_rate_pct')!, 2), label: 'Return rate (Finance)' } : null
    case 'return_rate_season':
      return one && num(one, 'return_rate_pct') != null ? { value: pct(num(one, 'return_rate_pct')!, 2), label: 'Return rate (Sales Ops, by season)' } : null
    default:
      return null
  }
}
