import type { Freshness, Result, Row, Section } from '../api/types'
import { compact, count, fmtDate, money } from '../format'
import { Caveats } from './Caveats'
import { DefinitionList } from './Definitions'
import { Figures, type Figure } from './Figures'
import { ResultTable } from './ResultTable'
import { SqlDisclosure } from './SqlDisclosure'
import { ResultView } from './ResultView'
import './DistributorSections.css'

const num = (r: Row | undefined, k: string) => (r && typeof r[k] === 'number' ? (r[k] as number) : null)
const firstRow = (results: Result[], metric: string) => results.find((x) => x.metric_id === metric)?.rows[0]
const hasDim = (r: Result, d: string) => r.columns.some((c) => c.kind === 'dim' && c.name === d)

function Frame({ section, subtitle, children }: { section: Section; subtitle?: React.ReactNode; children: React.ReactNode }) {
  const names = Object.fromEntries(section.results.map((r) => [r.metric_id, r.name]))
  return (
    <section className="dsec">
      <header>
        <h2>{section.title}</h2>
        {subtitle && <span className="dsec-sub">{subtitle}</span>}
      </header>
      {children}
      <DefinitionList items={section.definitions} />
      <Caveats items={section.caveats} />
      <SqlDisclosure sql={section.sql} names={names} />
    </section>
  )
}

/** What this distributor is waiting for from us: credit notes accrued and not yet issued, listed one by one. */
export function CreditsSection({ section }: { section: Section }) {
  const listed = section.results.find((r) => hasDim(r, 'credit'))
  const total = section.results.find((r) => !hasDim(r, 'credit'))?.rows[0]
  const n = num(total, 'pending_credits') ?? 0
  const ccy = String(total?.currency ?? '')
  const late = num(total, 'past_policy_credits') ?? 0
  return (
    <Frame section={section} subtitle="As at the latest data. The policy is to issue within 30 days of accrual.">
      {n === 0 || !listed ? (
        <p className="dsec-empty">No credit notes are pending for this distributor.</p>
      ) : (
        <>
          <Figures
            items={[
              { label: 'Credit notes pending', value: count(n) },
              { label: 'Past the 30-day policy', value: count(late), sub: late === n ? 'All of them' : `of ${count(n)}`, alert: late > 0 },
              { label: 'Amount pending', prefix: ccy, value: compact(num(total, 'pending_local') ?? 0), sub: `About ${money(num(total, 'pending_usd') ?? 0, 'USD')}` },
              { label: 'Oldest waiting', value: `${count(num(total, 'oldest_age_days') ?? 0)} days` },
            ]}
          />
          <ResultTable result={listed} columns={['pending_local', 'pending_usd', 'oldest_age_days', 'past_policy_credits']} />
        </>
      )}
    </Frame>
  )
}

/** What the distributor owes us, at the latest month end, and how much of it is overdue or withheld. */
export function OwedSection({ section, freshness }: { section: Section; freshness: Freshness[] }) {
  const outstanding = firstRow(section.results, 'receivables_outstanding')
  const overdue = firstRow(section.results, 'overdue')
  const disputed = firstRow(section.results, 'disputed')
  const overdueResult = section.results.find((r) => r.metric_id === 'overdue')
  const asAt = outstanding?.as_at ? fmtDate(String(outstanding.as_at)) : null
  const unverified = freshness.some((f) => f.table === 'receivables_aging' && f.status !== 'ok')
  const items: Figure[] = []
  if (outstanding)
    items.push({ label: 'Outstanding', prefix: 'USD', value: compact(num(outstanding, 'outstanding_usd') ?? 0), sub: `${money(num(outstanding, 'not_due_usd') ?? 0, 'USD')} not yet due` })
  if (overdue)
    items.push({ label: 'Overdue', prefix: 'USD', value: compact(num(overdue, 'overdue_usd') ?? 0), sub: `${money(num(overdue, 'overdue_90_plus_usd') ?? 0, 'USD')} is 90+ days past due`, alert: (num(overdue, 'overdue_90_plus_usd') ?? 0) > 0 })
  if (disputed) {
    const d = num(disputed, 'disputed_usd') ?? 0
    items.push({ label: 'Withheld by the distributor', prefix: 'USD', value: compact(d), sub: d > 0 ? 'Disputed against a pending credit note' : 'Nothing disputed' })
  }
  return (
    <Frame
      section={section}
      subtitle={
        <>
          {asAt ? `Balance at ${asAt}` : 'No month-end balance in the data'}
          {unverified && <span className="dsec-flag"> · Unverified, see the data warning above</span>}
        </>
      }
    >
      {items.length ? <Figures items={items} /> : <p className="dsec-empty">No balance is recorded for this distributor.</p>}
      {overdueResult && overdue && (
        <>
          <h3 className="dsec-h3">Overdue by age</h3>
          <ResultTable result={overdueResult} columns={['overdue_1_30_usd', 'overdue_31_60_usd', 'overdue_61_90_usd', 'overdue_90_plus_usd']} />
        </>
      )}
    </Frame>
  )
}

/** A section this page does not know how to lay out still shows its results, definitions, caveats and SQL. */
export function GenericSection({ section }: { section: Section }) {
  return (
    <Frame section={section}>
      {section.results.map((r, i) => (
        <ResultView key={i} result={r} titled={section.results.length > 1} />
      ))}
    </Frame>
  )
}
