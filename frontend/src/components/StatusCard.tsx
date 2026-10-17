import type { Answer } from '../api/types'
import './Card.css'

const KICKER: Record<string, string> = {
  clarify: 'One more detail, please',
  denied: 'Not available for your role',
  declined: "I don't know",
  error: 'Something went wrong',
}

/** Plain version of the clarify / denied / don't-know / error cards; each gets its own design in step 5. */
export function StatusCard({ answer }: { answer: Answer }) {
  return (
    <article className="card">
      <div className="card-kicker">{KICKER[answer.status] ?? answer.status}</div>
      <p className="sentence">{answer.sentence}</p>
    </article>
  )
}
