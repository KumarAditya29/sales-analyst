import type { Answer } from '../api/types'
import { AnswerCard } from './AnswerCard'
import { ClarifyCard } from './ClarifyCard'
import { DeniedCard } from './DeniedCard'
import { DontKnowCard } from './DontKnowCard'
import { ErrorCard } from './ErrorCard'

/** One card per outcome: the answer, a question back, a refusal with what is allowed, "I don't know", or an error. */
export function AnswerView({ answer, onAsk }: { answer: Answer; onAsk: (question: string) => void }) {
  switch (answer.status) {
    case 'answered':
      return <AnswerCard answer={answer} />
    case 'clarify':
      return <ClarifyCard answer={answer} onAsk={onAsk} />
    case 'denied':
      return <DeniedCard answer={answer} onAsk={onAsk} />
    case 'declined':
      return <DontKnowCard answer={answer} />
    default:
      return <ErrorCard message={answer.sentence} onRetry={() => onAsk(answer.question)} />
  }
}
