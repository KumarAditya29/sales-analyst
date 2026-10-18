import { useMemo, useState } from 'react'
import type { Result } from '../api/types'
import { chartSpec, formatValue, monthName, type ChartUnit, type Series } from '../chartSpec'
import './MonthChart.css'

const W = 760
const H = 300
const TOP = 16
const BOTTOM = 44
const LEFT = 56
const LABEL_ROOM = 132 // right margin when the lines are labelled at their ends
const PLAIN_RIGHT = 24
const MIN_LABEL_GAP = 15

const MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const toneVar = (t: Series['tone']) => (t === 'earlier' ? 'var(--ink-3)' : `var(--series-${t + 1})`)

function niceTicks(min: number, max: number): { ticks: number[]; step: number } {
  const range = max - min || 1
  const raw = range / 4
  const mag = 10 ** Math.floor(Math.log10(raw))
  const norm = raw / mag
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag
  const ticks: number[] = []
  for (let v = Math.floor(min / step) * step; v <= Math.ceil(max / step) * step + step / 1e6; v += step) ticks.push(Math.round(v / step) * step)
  return { ticks, step }
}

function tickText(unit: ChartUnit, v: number, step: number): string {
  if (unit === 'signedPct') return v === 0 ? '0%' : formatValue(unit, v)
  if (unit === 'ratio') return v.toFixed(step >= 1 ? 0 : step * 10 === Math.round(step * 10) ? 1 : 2)
  if (unit === 'pct') return `${Number.isInteger(step) ? v : v.toFixed(1)}%`
  return formatValue(unit, v)
}

const monthLabel = (iso: string) => MONTHS_SHORT[Number(iso.slice(5, 7)) - 1]

export function MonthChart({ result }: { result: Result }) {
  const spec = useMemo(() => chartSpec(result), [result])
  const [viewId, setViewId] = useState<string | null>(null)
  const [active, setActive] = useState<number | null>(null)
  if (!spec) return null

  const view = spec.views.find((v) => v.id === viewId) ?? spec.views[0]
  const nMonths = spec.months.length
  const all = view.series.flatMap((s) => s.values).filter((v): v is number => v != null)
  const { ticks, step } = niceTicks(Math.min(0, ...all), Math.max(0, ...all))
  const lo = ticks[0]
  const hi = ticks[ticks.length - 1]

  // a line labelled at its end only when the labels do not collide; otherwise the legend and tooltip carry identity
  const ends = view.series.map((s) => {
    const i = s.values.reduce<number>((last, v, k) => (v != null ? k : last), -1)
    return { s, i, v: i >= 0 ? (s.values[i] as number) : null }
  })
  const yOf = (v: number) => TOP + ((hi - v) / (hi - lo)) * (H - TOP - BOTTOM)
  const ys = ends.filter((e) => e.v != null).map((e) => yOf(e.v as number)).sort((a, b) => a - b)
  const directLabels = view.series.length >= 2 && view.series.length <= 4 && ys.every((y, k) => k === 0 || y - ys[k - 1] >= MIN_LABEL_GAP)
  const right = directLabels ? LABEL_ROOM : PLAIN_RIGHT
  const plotW = W - LEFT - right
  const xOf = (i: number) => LEFT + (nMonths === 1 ? 0 : (i * plotW) / (nMonths - 1))

  function pathFor(s: Series): string {
    let d = ''
    let pen = false
    s.values.forEach((v, i) => {
      if (v == null) {
        pen = false
        return
      }
      d += `${pen ? 'L' : 'M'}${xOf(i).toFixed(1)} ${yOf(v).toFixed(1)}`
      pen = true
    })
    return d
  }

  function onPointerMove(e: React.PointerEvent<SVGSVGElement>) {
    const r = e.currentTarget.getBoundingClientRect()
    const px = ((e.clientX - r.left) / r.width) * W
    setActive(Math.max(0, Math.min(nMonths - 1, Math.round(((px - LEFT) / plotW) * (nMonths - 1)))))
  }

  const tipOnLeft = active != null && active > (nMonths - 1) / 2

  return (
    <figure className="mchart">
      <figcaption>
        <span className="mchart-title">{view.title}</span>
        {spec.views.length > 1 && (
          <span className="mchart-toggle" role="group" aria-label="Chart view">
            {spec.views.map((v) => (
              <button key={v.id} type="button" aria-pressed={v.id === view.id} onClick={() => setViewId(v.id)}>
                {v.label}
              </button>
            ))}
          </span>
        )}
      </figcaption>
      {view.series.length > 1 && (
        <ul className="mchart-legend">
          {view.series.map((s) => (
            <li key={s.key}>
              <span className={s.tone === 'earlier' ? 'key key-dashed' : 'key'} style={{ color: toneVar(s.tone) }} aria-hidden="true" />
              {s.label}
            </li>
          ))}
        </ul>
      )}
      <div
        className="mchart-plot"
        tabIndex={0}
        role="group"
        aria-label={`${view.title}. Use the left and right arrow keys to read each month; the same numbers are in the table below.`}
        onFocus={() => setActive((a) => a ?? nMonths - 1)}
        onBlur={() => setActive(null)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowRight') setActive((a) => Math.min(nMonths - 1, (a ?? -1) + 1))
          else if (e.key === 'ArrowLeft') setActive((a) => Math.max(0, (a ?? nMonths) - 1))
          else if (e.key === 'Escape') setActive(null)
          else return
          e.preventDefault()
        }}
      >
        <div className="mchart-canvas">
        <svg viewBox={`0 0 ${W} ${H}`} onPointerMove={onPointerMove} onPointerLeave={() => setActive(null)} aria-hidden="true">
          {ticks.map((t) => (
            <g key={t}>
              <line x1={LEFT} x2={W - right} y1={yOf(t)} y2={yOf(t)} className={t === 0 ? 'axis' : 'grid'} />
              <text x={LEFT - 10} y={yOf(t)} className="tick" textAnchor="end" dominantBaseline="middle">
                {tickText(view.unit, t, step)}
              </text>
            </g>
          ))}
          {spec.months.map((m, i) => (
            <text key={m} x={xOf(i)} y={H - BOTTOM + 18} className="tick" textAnchor="middle">
              <tspan>{monthLabel(m)}</tspan>
              {(i === 0 || m.slice(5, 7) === '01') && (
                <tspan x={xOf(i)} dy="14">
                  {m.slice(0, 4)}
                </tspan>
              )}
            </text>
          ))}
          {active != null && <line x1={xOf(active)} x2={xOf(active)} y1={TOP} y2={H - BOTTOM} className="crosshair" />}
          {view.series.map((s) => (
            <g key={s.key} style={{ color: toneVar(s.tone) }}>
              <path d={pathFor(s)} className={s.tone === 'earlier' ? 'line line-dashed' : 'line'} />
              {s.values.map((v, i) =>
                v == null ? null : <circle key={i} cx={xOf(i)} cy={yOf(v)} r={active === i ? 5.5 : 4} className="dot" />,
              )}
            </g>
          ))}
          {directLabels &&
            ends.map(({ s, i, v }) =>
              v == null ? null : (
                <text key={s.key} x={xOf(i) + 12} y={yOf(v)} className="endlabel" dominantBaseline="middle">
                  {s.label}
                </text>
              ),
            )}
        </svg>
        {active != null && (
          <div className={tipOnLeft ? 'mchart-tip tip-left' : 'mchart-tip'} style={{ left: `${(xOf(active) / W) * 100}%` }} role="status">
            <div className="tip-month">{monthName(spec.months[active])}</div>
            {view.series.map((s) => {
              const v = s.values[active]
              return (
                <div key={s.key} className="tip-row">
                  <span className={s.tone === 'earlier' ? 'key key-dashed' : 'key'} style={{ color: toneVar(s.tone) }} aria-hidden="true" />
                  <strong>{v == null ? '–' : formatValue(view.unit, v)}</strong>
                  <span className="tip-label">{s.label}</span>
                  {s.tips[active] && v != null && <span className="tip-extra">{s.tips[active]}</span>}
                </div>
              )
            })}
          </div>
        )}
        </div>
      </div>
      <p className="mchart-hint">Swipe sideways to see every month.</p>
    </figure>
  )
}
