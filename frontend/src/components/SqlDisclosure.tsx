import { useState } from 'react'
import type { Answer } from '../api/types'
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
export function SqlDisclosure({ answer }: { answer: Answer }) {
  if (!answer.sql.length) return null
  const name = (id: string) => answer.results.find((r) => r.metric_id === id)?.name ?? id
  return (
    <details className="sql">
      <summary>Show SQL ({answer.sql.length})</summary>
      {answer.sql.map((s) => (
        <div key={s.metric_id} className="sql-item">
          <div className="sql-head">
            <span>{name(s.metric_id)}</span>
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
