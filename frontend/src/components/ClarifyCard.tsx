import { useState } from 'react'
import type { Answer } from '../api/types'
import { REGION_NAMES, followUp } from '../format'
import { QuestionIcon } from './Icons'
import './StateCard.css'

const SHOWN = 12

const optionLabel = (o: string) => (REGION_NAMES[o] ? `${REGION_NAMES[o]} (${o})` : o)

/** The analyst needs one more detail. The choices it can accept are buttons; anything else can be typed. */
export function ClarifyCard({ answer, onAsk }: { answer: Answer; onAsk: (question: string) => void }) {
  const [reply, setReply] = useState('')
  const [all, setAll] = useState(false)
  const options = all ? answer.options : answer.options.slice(0, SHOWN)
  return (
    <article className="scard scard-clarify">
      <div className="scard-kicker">
        <QuestionIcon />
        One more detail, please
      </div>
      <p className="scard-text">{answer.sentence}</p>
      {answer.options.length > 0 && (
        <div className="scard-actions">
          {options.map((o) => (
            <button key={o} type="button" className="scard-choice" onClick={() => onAsk(followUp(answer.question, o))}>
              {optionLabel(o)}
            </button>
          ))}
          {answer.options.length > SHOWN && (
            <button type="button" className="scard-link" onClick={() => setAll(!all)}>
              {all ? 'Show fewer' : `Show all ${answer.options.length}`}
            </button>
          )}
        </div>
      )}
      <form
        className="scard-reply"
        onSubmit={(e) => {
          e.preventDefault()
          if (reply.trim()) onAsk(followUp(answer.question, reply.trim()))
        }}
      >
        <input value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Or type your answer" aria-label="Your answer" />
        <button type="submit" disabled={!reply.trim()}>
          Reply
        </button>
      </form>
    </article>
  )
}
