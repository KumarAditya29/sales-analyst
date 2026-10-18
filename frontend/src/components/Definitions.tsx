import type { Answer, Definition } from '../api/types'
import { headlineForResult } from '../headline'
import { Headline } from './Headline'
import './Definitions.css'

/** The first sentence of a definition, so the card says what the number means without the whole paragraph. */
const firstSentence = (text: string) => text.split(/(?<=\.)\s+(?=[A-Z])/)[0]

export function Badge({ official }: { official: boolean }) {
  return <span className={official ? 'badge badge-official' : 'badge'}>{official ? 'Official' : 'Proposed'}</span>
}

export function DefinitionBody({ d }: { d: Definition }) {
  return (
    <>
      <p className="def-text">{firstSentence(d.definition)}</p>
      <details className="def-more">
        <summary>Full definition</summary>
        <p>{d.definition}</p>
        <dl>
          <dt>Formula</dt>
          <dd>{d.formula}</dd>
          <dt>Date basis</dt>
          <dd>{d.date_basis}</dd>
          <dt>Currency</dt>
          <dd>{d.currency_rule}</dd>
        </dl>
      </details>
    </>
  )
}

/** One definition under the answer. */
export function SingleDefinition({ d }: { d: Definition }) {
  return (
    <section className="def">
      <div className="def-head">
        <span className="def-kicker">Definition</span>
        <strong>{d.name}</strong>
        <span className="def-owner">{d.owner}</span>
        <Badge official={d.official} />
      </div>
      <DefinitionBody d={d} />
    </section>
  )
}

/** Two owners define the term: both figures, labelled by owner, with the reason they differ. Neither is crowned. */
export function DefinitionsSideBySide({ answer }: { answer: Answer }) {
  return (
    <div>
      <div className="pair">
        {answer.definitions.map((d) => {
          const result = answer.results.find((r) => r.metric_id === d.id)
          const h = result && headlineForResult(result)
          return (
            <section key={d.id} className="pair-col">
              <div className="pair-head">
                <span className="pair-owner">{d.owner}</span>
                <Badge official={d.official} />
              </div>
              {h ? <Headline h={h} size="md" /> : <strong>{d.name}</strong>}
              {result?.sentence && <p className="pair-sentence">{result.sentence}</p>}
              <DefinitionBody d={d} />
            </section>
          )
        })}
      </div>
      {answer.pair_note && <p className="pair-note">{answer.pair_note}</p>}
    </div>
  )
}

/** Several definitions behind one control, for a section that ran more than one metric. */
export function DefinitionList({ items }: { items: Definition[] }) {
  if (!items.length) return null
  return (
    <details className="deflist">
      <summary>Definitions ({items.length})</summary>
      {items.map((d) => (
        <section key={d.id} className="def">
          <div className="def-head">
            <strong>{d.name}</strong>
            <span className="def-owner">{d.owner}</span>
            <Badge official={d.official} />
          </div>
          <DefinitionBody d={d} />
        </section>
      ))}
    </details>
  )
}
