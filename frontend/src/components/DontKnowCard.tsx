import { useState } from 'react'
import { escalate } from '../api/client'
import type { Answer } from '../api/types'
import { useUser } from '../user'
import { GapIcon } from './Icons'
import './StateCard.css'

type Escalation = 'idle' | 'sending' | 'done' | 'failed'

/**
 * No governed answer. When the question was logged for the data team, the card shows its request id, and one click
 * says it matters: that flags the existing record, it does not create a new one.
 */
export function DontKnowCard({ answer }: { answer: Answer }) {
  const { user } = useUser()
  const [state, setState] = useState<Escalation>('idle')
  const rid = answer.request_id

  function send() {
    if (!rid) return
    setState('sending')
    escalate(rid, user.user_id)
      .then(() => setState('done'))
      .catch(() => setState('failed'))
  }

  return (
    <article className="scard scard-unknown">
      <div className="scard-kicker">
        <GapIcon />
        {rid ? 'No governed answer yet' : 'Not answered'}
      </div>
      {rid && <h2 className="scard-title">I don&apos;t know</h2>}
      <p className="scard-text">{answer.sentence}</p>
      {rid && (
        <>
          <p className="scard-sub">
            Logged for the data team as <strong>{rid}</strong>.
          </p>
          <div className="scard-actions">
            <button type="button" className="scard-primary" disabled={state === 'sending' || state === 'done'} onClick={send}>
              {state === 'done' ? 'Escalated' : state === 'sending' ? 'Sending…' : 'Tell the data team this matters'}
            </button>
            {state === 'done' && <span className="scard-note">The data team will see {rid} flagged.</span>}
            {state === 'failed' && <span className="scard-note" role="alert">That did not go through. Try again.</span>}
          </div>
        </>
      )}
    </article>
  )
}
