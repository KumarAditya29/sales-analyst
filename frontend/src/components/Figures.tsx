import './Figures.css'

export interface Figure {
  label: string
  value: string
  prefix?: string // currency code, shown small
  sub?: string
  alert?: boolean // the figure is something to act on
}

/** A few numbers side by side. Several figures share the row, so none is a hero. */
export function Figures({ items }: { items: Figure[] }) {
  return (
    <dl className="figures">
      {items.map((f) => (
        <div key={f.label} className={f.alert ? 'figure figure-alert' : 'figure'}>
          <dt>{f.label}</dt>
          <dd>
            {f.prefix && <span className="figure-prefix">{f.prefix}</span>}
            {f.value}
          </dd>
          {f.sub && <dd className="figure-sub">{f.sub}</dd>}
        </div>
      ))}
    </dl>
  )
}
