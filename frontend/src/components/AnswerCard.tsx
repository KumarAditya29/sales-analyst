import type { Answer } from '../api/types'
import { headlineFor } from '../headline'
import { ContextRow } from './ContextRow'
import { Headline } from './Headline'
import './Card.css'

export function AnswerCard({ answer }: { answer: Answer }) {
  const h = headlineFor(answer)
  return (
    <article className="card">
      {h && <Headline h={h} />}
      <p className={h ? 'sentence sentence-after' : 'sentence'}>{answer.sentence}</p>
      <ContextRow answer={answer} />
    </article>
  )
}
