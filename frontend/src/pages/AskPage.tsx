import { useRef, useState } from 'react'
import { ask } from '../api/client'
import type { Answer } from '../api/types'
import { AnswerView } from '../components/AnswerView'
import { ExampleQuestions } from '../components/ExampleQuestions'
import { QuestionBox } from '../components/QuestionBox'
import { useUser } from '../user'
import './AskPage.css'

type Ask =
  | { userId: string; phase: 'loading' }
  | { userId: string; phase: 'done'; answer: Answer; id: number }
  | { userId: string; phase: 'failed'; error: string }

export function AskPage() {
  const { user } = useUser()
  const [text, setText] = useState('')
  const [state, setState] = useState<Ask | null>(null)
  const latest = useRef(0)

  function submit(question: string) {
    const q = question.trim()
    if (!q) return
    const mine = ++latest.current
    const userId = user.user_id
    setState({ userId, phase: 'loading' })
    ask(userId, q)
      .then((answer) => mine === latest.current && setState({ userId, phase: 'done', answer, id: mine }))
      .catch((e: Error) => mine === latest.current && setState({ userId, phase: 'failed', error: e.message }))
  }

  // An answer belongs to the person who asked: switching the role hides it rather than showing it to someone else.
  const shown = state && state.userId === user.user_id ? state : null
  const busy = shown?.phase === 'loading'

  return (
    <div className="ask">
      <QuestionBox value={text} onChange={setText} onSubmit={() => submit(text)} busy={busy} />
      <ExampleQuestions
        disabled={busy}
        onPick={(t) => {
          setText(t)
          submit(t)
        }}
      />
      <div className="ask-result" aria-live="polite">
        {shown?.phase === 'loading' && <p className="muted ask-loading">Looking this up…</p>}
        {shown?.phase === 'failed' && <p className="ask-error">{shown.error}</p>}
        {shown?.phase === 'done' && <AnswerView key={shown.id} answer={shown.answer} />}
      </div>
    </div>
  )
}
