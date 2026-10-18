import { useRef, useState } from 'react'
import { ask } from '../api/client'
import type { Answer } from '../api/types'
import { AnswerView } from '../components/AnswerView'
import { ErrorCard } from '../components/ErrorCard'
import { ExampleQuestions } from '../components/ExampleQuestions'
import { QuestionBox } from '../components/QuestionBox'
import { useUser } from '../user'
import './AskPage.css'

type Ask =
  | { userId: string; phase: 'loading' }
  | { userId: string; phase: 'done'; answer: Answer; id: number }
  | { userId: string; phase: 'failed'; question: string; error: string }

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
      .catch((e: Error) => mine === latest.current && setState({ userId, phase: 'failed', question: q, error: e.message }))
  }

  // a follow-up (a clarify choice, a suggestion) goes into the box and is asked, so the box always shows what was asked
  function run(question: string) {
    setText(question)
    submit(question)
  }

  // An answer belongs to the person who asked: switching the role hides it rather than showing it to someone else.
  const shown = state && state.userId === user.user_id ? state : null
  const busy = shown?.phase === 'loading'

  return (
    <div className="ask">
      <QuestionBox value={text} onChange={setText} onSubmit={() => submit(text)} busy={busy} />
      <ExampleQuestions
        disabled={busy}
        onPick={run}
      />
      <div className="ask-result" aria-live="polite">
        {shown?.phase === 'loading' && <p className="muted ask-loading">Looking this up…</p>}
        {shown?.phase === 'failed' && <ErrorCard message={shown.error} onRetry={() => run(shown.question)} />}
        {shown?.phase === 'done' && <AnswerView key={shown.id} answer={shown.answer} onAsk={run} />}
      </div>
    </div>
  )
}
