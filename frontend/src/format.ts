import type { User } from './api/types'

/** The place a user's role is limited to, as the people in the company would say it. */
export function scopeOf(u: User): string {
  return u.territory ?? u.sub_region ?? u.region ?? 'All regions'
}

export function userLabel(u: User): string {
  return `${u.user_id} · ${scopeOf(u)}`
}

export const REGION_NAMES: Record<string, string> = { NA: 'North America', BR: 'Brazil', EU: 'Europe', IN: 'India' }

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "2026-09-21" -> "21 Sep 2026" (same style as the backend). */
export function fmtDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return `${d} ${MONTHS[m - 1]} ${y}`
}

/** "2025-09-01" -> "Sep 2025" */
export function fmtMonth(iso: string): string {
  const [y, m] = iso.slice(0, 7).split('-').map(Number)
  return `${MONTHS[m - 1]} ${y}`
}

/** 560_300_000 -> "560.3M". Same steps as the backend's money(). */
export function compact(v: number): string {
  const a = Math.abs(v)
  if (a >= 1e9) return `${(v / 1e9).toFixed(2)}B`
  if (a >= 1e6) return `${(v / 1e6).toFixed(1)}M`
  if (a >= 1e3) return `${(v / 1e3).toFixed(1)}K`
  return v.toLocaleString('en-US', { maximumFractionDigits: 0 })
}

export const money = (v: number, ccy: string) => `${ccy} ${compact(v)}`
export const pct = (v: number, digits = 1) => `${v.toFixed(digits)}%`
export const signedPct = (v: number) => `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(0)}%`
export const count = (v: number) => v.toLocaleString('en-US', { maximumFractionDigits: 0 })

/** The question with the person's choice added, in words the mapper can read: the box shows exactly what was asked. */
export const followUp = (question: string, choice: string) => `${question.trim().replace(/[?.\s]+$/, '')} — ${choice}`
