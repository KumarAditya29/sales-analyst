import { useState } from 'react'
import type { Freshness as F } from '../api/types'
import { REGION_NAMES, fmtDate } from '../format'
import './Freshness.css'

const TABLE_NAMES: Record<string, string> = {
  sell_in_orders: 'Sales orders',
  returns: 'Returns',
  schemes_and_credits: 'Scheme credits',
  dealer_scans: 'Dealer scans',
  receivables_aging: 'Receivables',
  fx_rates: 'Exchange rates',
  weather_daily: 'Weather',
}
const STATUS_TEXT: Record<F['status'], string> = { ok: 'Current', stale: 'Stale', unverified: 'Unverified' }

interface Props {
  freshness: F[]
  warnings: string[]
  notes: string[]
  periodEnd?: string // the end of the period asked; without it the chip says how far the data is loaded
}

function chipLabel({ freshness, warnings, notes, periodEnd }: Props): { text: string; amber: boolean } {
  const hit = freshness.filter((f) => f.affects_answer)
  if (hit.length || warnings.length) {
    const stale = hit.some((f) => f.status === 'stale')
    const unverified = hit.some((f) => f.status === 'unverified')
    return { amber: true, text: stale && unverified ? 'Stale and unverified data' : unverified ? 'Unverified data' : 'Data stale' }
  }
  // nothing affects this answer, so the loaded data covers the whole period asked
  const through = freshness.map((f) => f.data_through).filter((d): d is string => !!d).sort()
  const tail = notes.length ? ` · ${notes.length} note${notes.length > 1 ? 's' : ''}` : ''
  const head = periodEnd ? `Data complete to ${fmtDate(periodEnd)}` : through.length ? `Data to ${fmtDate(through[0])}` : 'Data checked'
  return { amber: false, text: head + tail }
}

/** The freshness chip. It turns amber, with the backend's warning text open under it, when the asked period reaches past verified data. */
export function Freshness(props: Props) {
  const { freshness, warnings, notes } = props
  const { text, amber } = chipLabel(props)
  const [open, setOpen] = useState(amber)
  const [showAll, setShowAll] = useState(false)
  if (!freshness.length) return null
  // lead with the loads that are a problem; the healthy ones are one click away
  const problems = freshness.filter((f) => f.status !== 'ok')
  const rows = showAll || !problems.length ? freshness : problems
  return (
    <div className="fresh">
      <button type="button" className={amber ? 'chip chip-amber' : 'chip'} aria-expanded={open} onClick={() => setOpen(!open)}>
        <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
          {amber ? <path d="M8 1.5 15 14H1L8 1.5Zm-.75 5v3.5h1.5V6.5h-1.5Zm0 4.5v1.5h1.5V11h-1.5Z" fill="currentColor" /> : <circle cx="8" cy="8" r="4" fill="currentColor" />}
        </svg>
        <span>{text}</span>
        <svg className={open ? 'chev chev-open' : 'chev'} width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
          <path d="M2 3.5 5 6.5 8 3.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
        </svg>
      </button>
      {open && (
        <div className={amber ? 'fresh-panel fresh-panel-amber' : 'fresh-panel'}>
          {warnings.map((w) => (
            <p key={w} className="fresh-warning">{w}</p>
          ))}
          {notes.map((n) => (
            <p key={n} className="fresh-note">{n}</p>
          ))}
          <table>
            <thead>
              <tr><th>Data</th><th>Region</th><th>Loaded through</th><th>Status</th></tr>
            </thead>
            <tbody>
              {rows.map((f) => (
                <tr key={`${f.table}-${f.region}`}>
                  <td>{TABLE_NAMES[f.table] ?? f.table}</td>
                  <td>{REGION_NAMES[f.region] ?? f.region}</td>
                  <td>{f.data_through ? fmtDate(f.data_through) : 'No successful load'}</td>
                  <td>{STATUS_TEXT[f.status]}{f.status !== 'ok' && f.days_behind ? ` · ${f.days_behind} day${f.days_behind > 1 ? 's' : ''} behind` : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {problems.length > 0 && (
            <button type="button" className="fresh-toggle" onClick={() => setShowAll(!showAll)}>
              {showAll ? 'Show only the problems' : `Show all ${freshness.length} loads`}
            </button>
          )}
        </div>
      )}
    </div>
  )
}
