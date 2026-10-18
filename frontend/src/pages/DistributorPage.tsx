import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, getDistributor } from '../api/client'
import type { DistributorView } from '../api/types'
import { CreditsSection, GenericSection, OwedSection } from '../components/DistributorSections'
import { ErrorCard } from '../components/ErrorCard'
import { Freshness } from '../components/Freshness'
import { LockIcon } from '../components/Icons'
import { REGION_NAMES } from '../format'
import { useUser } from '../user'
import './DistributorPage.css'

type Loaded =
  | { key: string; phase: 'done'; view: DistributorView }
  | { key: string; phase: 'denied' | 'missing' | 'failed'; message: string }

/** One page per distributor. A section appears only if the signed-in role may see it; the rest are named, with the reason. */
export function DistributorPage() {
  const { id = '' } = useParams()
  const { user } = useUser()
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [attempt, setAttempt] = useState(0)
  const key = `${id}|${user.user_id}|${attempt}`

  useEffect(() => {
    let current = true
    getDistributor(id, user.user_id)
      .then((view) => current && setLoaded({ key, phase: 'done', view }))
      .catch((e: ApiError) => {
        if (!current) return
        const phase = e.status === 403 ? 'denied' : e.status === 404 ? 'missing' : 'failed'
        setLoaded({ key, phase, message: e.message })
      })
    return () => {
      current = false
    }
  }, [id, user.user_id, key])

  const back = <Link to={`/?as=${user.user_id}`} className="dpage-back">← Back to questions</Link>
  if (!loaded) return <div className="dpage">{back}<p className="muted">Loading…</p></div>
  const stale = loaded.key !== key // a different person or distributor is loading: keep the frame, dim it

  if (loaded.phase !== 'done') {
    const { phase, message } = loaded
    return (
      <div className="dpage" aria-busy={stale}>
        {back}
        {phase === 'denied' && (
          <article className="scard scard-denied">
            <div className="scard-kicker"><LockIcon />Not available for your role</div>
            <p className="scard-text">{message}</p>
          </article>
        )}
        {phase === 'missing' && (
          <>
            <h1>No distributor {id}</h1>
            <p className="muted">Check the id, or ask a question and follow a link from the table.</p>
          </>
        )}
        {phase === 'failed' && <ErrorCard message={message} onRetry={() => setAttempt((a) => a + 1)} />}
      </div>
    )
  }

  const { view } = loaded
  const d = view.distributor
  const hidden = Object.values(view.sections).filter((s) => !s.available)
  return (
    <div className={stale ? 'dpage dpage-stale' : 'dpage'} aria-busy={stale}>
      {back}
      <h1>{String(d.name)}</h1>
      <p className="dpage-meta">
        {String(d.id)} · {String(d.tier)} tier · {String(d.territory)}, {String(d.sub_region)} · {REGION_NAMES[String(d.region)] ?? String(d.region)} · {String(d.currency)}
      </p>
      {view.scope.length > 0 && <p className="dpage-meta">Your access: {view.scope.join(' · ')}</p>}
      <Freshness freshness={view.freshness} warnings={view.warnings} notes={view.notes} />
      {Object.entries(view.sections).map(([k, s]) =>
        !s.available ? null : k === 'pending_credits' ? (
          <CreditsSection key={k} section={s} />
        ) : k === 'amounts_owed' ? (
          <OwedSection key={k} section={s} freshness={view.freshness} />
        ) : (
          <GenericSection key={k} section={s} />
        ),
      )}
      {(hidden.length > 0 || view.not_available.length > 0) && (
        <section className="dpage-hidden">
          {hidden.map((s) => (
            <p key={s.title}>
              <strong>{s.title}</strong> is not shown for your role. {s.reason}
            </p>
          ))}
          {view.not_available.map((n) => (
            <p key={n.item}>
              <strong>{n.item}</strong> is not available. {n.reason}
            </p>
          ))}
        </section>
      )}
    </div>
  )
}
