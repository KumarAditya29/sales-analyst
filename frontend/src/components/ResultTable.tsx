import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { Result } from '../api/types'
import { dimText, labelOf, measureText, readingOrder, tableColumns } from '../columns'
import { count } from '../format'
import { useUser } from '../user'
import './ResultTable.css'

const FIRST_ROWS = 10

/** Every number behind the headline and the chart. Distributor ids open that distributor's page. */
export function ResultTable({ result }: { result: Result }) {
  const { user } = useUser()
  const [allColumns, setAllColumns] = useState(false)
  const [allRows, setAllRows] = useState(false)
  const { dims, measures, hiddenCount } = tableColumns(result, allColumns)
  const ordered = readingOrder(result)
  const rows = allRows ? ordered : ordered.slice(0, FIRST_ROWS)
  const canExpandColumns = hiddenCount > 0 || allColumns

  return (
    <div className="rtable">
      <div className="rtable-wrap">
        <table>
          <thead>
            <tr>
              {dims.map((c) => (
                <th key={c.name} scope="col">{c.label}</th>
              ))}
              {measures.map((c) => (
                <th key={c.name} scope="col" className="num">
                  {labelOf(c)}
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
                    {measureText(c, r[c.name])}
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
