import { useState } from 'react'
import type { SqlItem } from '../api/types'
import './SqlDisclosure.css'

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  return (
    <button
      type="button"
      className="sql-copy"
      onClick={() => {
        navigator.clipboard
          ?.writeText(text)
          .then(() => {
            setDone(true)
            setTimeout(() => setDone(false), 1500)
          })
          .catch(() => {})
      }}
    >
      {done ? 'Copied' : 'Copy'}
    </button>
  )
}

/** The SQL that produced every number, exactly as it ran. */
export function SqlDisclosure({ sql, names = {} }: { sql: SqlItem[]; names?: Record<string, string> }) {
  if (!sql.length) return null
  // a section can run one metric twice (the credits and their total): number those so the titles are not identical
  const seen = sql.reduce<Record<string, number>>((n, s) => ({ ...n, [s.metric_id]: (n[s.metric_id] ?? 0) + 1 }), {})
  const title = (id: string, i: number) => {
    const same = sql.slice(0, i + 1).filter((s) => s.metric_id === id).length
    return `${names[id] ?? id}${seen[id] > 1 ? ` (${same} of ${seen[id]})` : ''}`
  }
  return (
    <details className="sql">
      <summary>Show SQL ({sql.length})</summary>
      {sql.map((s, i) => (
        <div key={`${s.metric_id}-${i}`} className="sql-item">
          <div className="sql-head">
            <span>{title(s.metric_id, i)}</span>
            <CopyButton text={s.sql} />
          </div>
          <pre>
            <code>{s.sql}</code>
          </pre>
        </div>
      ))}
    </details>
  )
}
