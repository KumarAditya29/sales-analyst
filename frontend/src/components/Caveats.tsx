import { useState } from 'react'
import './Caveats.css'

const VISIBLE = 3

/** The first three caveats are always shown; any more are one click away, never dropped. */
export function Caveats({ items }: { items: string[] }) {
  const [all, setAll] = useState(false)
  if (!items.length) return null
  const shown = all ? items : items.slice(0, VISIBLE)
  const hidden = items.length - VISIBLE
  return (
    <section className="caveats">
      <h3>Caveats</h3>
      <ul>
        {shown.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
      {hidden > 0 && (
        <button type="button" className="caveats-toggle" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? 'Show fewer' : `Show ${hidden} more caveat${hidden > 1 ? 's' : ''}`}
        </button>
      )}
    </section>
  )
}
