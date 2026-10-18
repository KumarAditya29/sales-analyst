import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { Result } from '../api/types'
import { dimLabel, dimText, labelOf, measureText, readingOrder, tableColumns } from '../columns'
import { count } from '../format'
import { useUser } from '../user'
import './ResultTable.css'

const FIRST_ROWS = 10

/** Every number behind the headline and the chart. Distributor ids open that distributor's page. */
export function ResultTable({ result, columns }: { result: Result; columns?: string[] }) {
  const { user } = useUser()
  const [allColumns, setAllColumns] = useState(false)
  const [allRows, setAllRows] = useState(false)
  const { dims, measures, hiddenCount } = tableColumns(result, allColumns, columns)
  const ordered = readingOrder(result)
  const rows = allRows ? ordered : ordered.slice(0, FIRST_ROWS)
  const canExpandColumns = !columns && (hiddenCount > 0 || allColumns)
  // listed credit by credit, "past the 30-day policy" is a yes or no, not a count of one
  const perCredit = dims.some((d) => d.name === 'credit')

  return (
    <div className="rtable">
      <div className="rtable-wrap">
        <table>
          <thead>
            <tr>
              {dims.map((c) => (
                <th key={c.name} scope="col">{dimLabel(c)}</th>
              ))}
              {measures.map((c) => (
                <th key={c.name} scope="col" className="num">
                  {perCredit && c.name === 'past_policy_credits' ? 'Past 30-day policy' : labelOf(c)}
                  {c.converted_for_comparison && <span className="rtable-tag">converted</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className={r.row_type === 'total' ? 'rtable-total' : undefined}>
                {dims.map((c) => (
                  <td key={c.name}>
                    {c.name === 'distributor' && r[c.name] ? (
                      <Link to={`/distributors/${r[c.name]}?as=${user.user_id}`}>{String(r[c.name])}</Link>
                    ) : (
                      dimText(c.name, r[c.name])
                    )}
                  </td>
                ))}
                {measures.map((c) => (
                  <td key={c.name} className="num" title={typeof r[c.name] === 'number' ? String(r[c.name]) : undefined}>
                    {perCredit && c.name === 'past_policy_credits' ? (r[c.name] ? 'Yes' : 'No') : measureText(c, r[c.name])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="rtable-foot">
        {ordered.length > FIRST_ROWS && (
          <button type="button" onClick={() => setAllRows(!allRows)}>
            {allRows ? `Show the first ${FIRST_ROWS} rows` : `Show all ${count(ordered.length)} rows`}
          </button>
        )}
        {canExpandColumns && (
          <button type="button" onClick={() => setAllColumns(!allColumns)}>
            {allColumns ? 'Show fewer columns' : `Show ${hiddenCount} more column${hiddenCount > 1 ? 's' : ''}`}
          </button>
        )}
        {result.truncated && <span className="rtable-trunc">The row limit was reached, so there may be more rows.</span>}
      </div>
    </div>
  )
}
