import type { Answer } from '../api/types'
import { followUp } from '../format'
import { LockIcon } from './Icons'
import './StateCard.css'

/** The role cannot see this. The reason is the backend's; what the person can ask instead is a list they can click. */
export function DeniedCard({ answer, onAsk }: { answer: Answer; onAsk: (question: string) => void }) {
  return (
    <article className="scard scard-denied">
      <div className="scard-kicker">
        <LockIcon />
        Not available for your role
      </div>
      <p className="scard-text">{answer.sentence}</p>
      {answer.can_ask.length > 0 && (
        <>
          <div className="scard-sub">You can ask about</div>
          <div className="scard-actions">
            {answer.can_ask.map((item) => (
              <button key={item} type="button" className="scard-choice" onClick={() => onAsk(followUp(answer.question, `${item} instead`))}>
                {item}
              </button>
            ))}
          </div>
        </>
      )}
      {answer.request_id && <div className="scard-sub">Recorded as {answer.request_id} so the data team can see which limits people reach.</div>}
    </article>
  )
}
