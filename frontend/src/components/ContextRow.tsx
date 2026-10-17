import type { Answer } from '../api/types'
import { REGION_NAMES, fmtDate } from '../format'
import './ContextRow.css'

const dimName = (d: string) => d.replace(/_/g, ' ')

/** Period, split, filters and the scope the role limited the answer to. Freshness joins this row in step 3. */
export function ContextRow({ answer }: { answer: Answer }) {
  const { period, filters } = answer
  const items: { label: string; value: string; sub?: string }[] = []
  if (period) {
    const cut = Object.entries(period.cut_to).map(([r, d]) => `${REGION_NAMES[r] ?? r} data to ${fmtDate(d)}`)
    items.push({ label: 'Period', value: period.label, sub: cut.join(' · ') || undefined })
  }
  if (filters?.group_by.length) items.push({ label: 'Split by', value: filters.group_by.map(dimName).join(', ') })
  const applied = Object.entries(filters?.filters ?? {}).map(([d, v]) => `${dimName(d)}: ${v.join(', ')}`)
  if (applied.length) items.push({ label: 'Filters', value: applied.join(' · ') })
  if (filters?.scope.length) items.push({ label: 'Your access', value: filters.scope.join(' · ') })
  if (!items.length) return null
  return (
    <dl className="context">
      {items.map((i) => (
        <div key={i.label}>
          <dt>{i.label}</dt>
          <dd>{i.value}</dd>
          {i.sub && <dd className="context-sub">{i.sub}</dd>}
        </div>
      ))}
    </dl>
  )
}
