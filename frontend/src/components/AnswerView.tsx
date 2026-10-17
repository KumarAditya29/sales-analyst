import type { Answer } from '../api/types'
import { AnswerCard } from './AnswerCard'
import { StatusCard } from './StatusCard'

export function AnswerView({ answer }: { answer: Answer }) {
  return answer.status === 'answered' ? <AnswerCard answer={answer} /> : <StatusCard answer={answer} />
}
