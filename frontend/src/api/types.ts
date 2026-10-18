// Hand-written mirror of the backend models (backend/app/answer.py, freshness.py, access/permissions.py).
// Dates arrive as ISO strings.

export interface User {
  user_id: string
  role: string
  region: string | null
  sub_region: string | null
  territory: string | null
}

export type Status = 'answered' | 'clarify' | 'declined' | 'denied' | 'error'

export interface Column {
  name: string
  label: string
  kind: 'dim' | 'measure'
  unit: string | null // local | usd | pct | packs | count | ratio | rank | pts | date
  converted_for_comparison: boolean
}

export type Row = Record<string, string | number | boolean | null>

export interface Result {
  metric_id: string
  name: string
  columns: Column[]
  rows: Row[]
  truncated: boolean
  sentence: string
}

export interface Definition {
  id: string
  name: string
  owner: string
  source_id: string | null
  official: boolean
  definition: string
  formula: string
  date_basis: string
  currency_rule: string
}

export interface PeriodInfo {
  label: string
  start: string
  end: string
  cut_to: Record<string, string> // region -> date its verified data ends
}

export interface FiltersInfo {
  group_by: string[]
  filters: Record<string, string[]>
  scope: string[]
}

export interface SqlItem {
  metric_id: string
  sql: string
}

export interface Freshness {
  table: string
  region: string
  data_through: string | null
  last_success_at: string | null
  expected_through: string
  days_behind: number | null
  non_success_loads: number
  non_success_since_last_success: number
  latest_failure: string | null
  latest_failure_reason: string | null
  rows_after_verified: string | null
  status: 'ok' | 'stale' | 'unverified'
  affects_answer: boolean
  warning: string | null
}

export interface Answer {
  status: Status
  question: string
  user_id: string
  role: string
  sentence: string
  results: Result[]
  definitions: Definition[]
  period: PeriodInfo | null
  filters: FiltersInfo | null
  freshness: Freshness[]
  warnings: string[]
  notes: string[]
  caveats: string[]
  sql: SqlItem[]
  request_id: string | null
  pair_note: string | null
  options: string[]
  can_ask: string[]
}

export interface Section {
  title: string
  available: boolean
  reason: string | null
  results: Result[]
  definitions: Definition[]
  caveats: string[]
  sql: SqlItem[]
}

export interface NotAvailable {
  item: string
  reason: string
}

export interface DistributorView {
  distributor: Record<string, string | number | null>
  sections: Record<string, Section>
  not_available: NotAvailable[]
  scope: string[]
  freshness: Freshness[]
  warnings: string[]
  notes: string[]
}

export interface RequestRecord {
  id: string
  created_at: string
  user_id: string
  role: string
  question: string
  reason: string
  detail: Record<string, unknown>
  status: string
  escalated: boolean
  escalated_at?: string
}
