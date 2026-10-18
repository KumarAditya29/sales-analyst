import type { Result } from '../api/types'
import { headlineForResult } from '../headline'
import { MonthChart } from './MonthChart'
import { ResultTable } from './ResultTable'

/** The chart (when there is a month split) and the table behind one result. */
export function ResultView({ result, titled }: { result: Result; titled: boolean }) {
  const data = result.rows.filter((r) => r.row_type !== 'total')
  // one row whose number is already the headline would only repeat it
  const redundant = data.length === 1 && result.rows.length === 1 && headlineForResult(result) != null
  if (!data.length || redundant) return null
  return (
    <section className="result">
      {titled && <h3 className="result-title">{result.name}</h3>}
      <MonthChart result={result} />
      <ResultTable result={result} />
    </section>
  )
}
