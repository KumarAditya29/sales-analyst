import type { Headline as H } from '../headline'
import './Headline.css'

export function Headline({ h, size = 'lg' }: { h: H; size?: 'lg' | 'md' }) {
  return (
    <div className={`headline headline-${size}`}>
      <div className="headline-label">{h.label}</div>
      <div className="headline-figure">
        {h.prefix && <span className="headline-prefix">{h.prefix}</span>}
        {h.value}
      </div>
      {h.detail && <div className="headline-detail">{h.detail}</div>}
      {h.note && <div className="headline-note">{h.note}</div>}
    </div>
  )
}
