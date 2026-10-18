import { AlertIcon } from './Icons'
import './StateCard.css'

/** Something failed on the way (the service, the network, the language model). Nothing was guessed. */
export function ErrorCard({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <article className="scard scard-error" role="alert">
      <div className="scard-kicker">
        <AlertIcon />
        That did not work
      </div>
      <p className="scard-text">{message}</p>
      {onRetry && (
        <div className="scard-actions">
          <button type="button" className="scard-primary" onClick={onRetry}>
            Try again
          </button>
        </div>
      )}
    </article>
  )
}
