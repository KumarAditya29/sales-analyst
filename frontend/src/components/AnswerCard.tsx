import type { Answer } from '../api/types'
import { headlineFor } from '../headline'
import { Caveats } from './Caveats'
import { ContextRow } from './ContextRow'
import { DefinitionsSideBySide, SingleDefinition } from './Definitions'
import { Freshness } from './Freshness'
import { Headline } from './Headline'
import { ResultView } from './ResultView'
import { SqlDisclosure } from './SqlDisclosure'
import './Card.css'

export function AnswerCard({ answer }: { answer: Answer }) {
  const paired = answer.definitions.length > 1
  const h = headlineFor(answer)
  return (
    <article className="card">
      {paired ? (
        <DefinitionsSideBySide answer={answer} />
      ) : (
        <>
          {h && <Headline h={h} />}
          <p className={h ? 'sentence sentence-after' : 'sentence'}>{answer.sentence}</p>
        </>
      )}
      {answer.results.map((r) => (
        <ResultView key={r.metric_id} result={r} titled={answer.results.length > 1} />
      ))}
      <ContextRow answer={answer} />
      <Freshness answer={answer} />
      {!paired && answer.definitions[0] && <SingleDefinition d={answer.definitions[0]} />}
      <Caveats items={answer.caveats} />
      <SqlDisclosure answer={answer} />
    </article>
  )
}
