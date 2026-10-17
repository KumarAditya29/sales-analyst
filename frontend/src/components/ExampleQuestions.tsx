import { EXAMPLE_QUESTIONS } from '../config'
import './ExampleQuestions.css'

export function ExampleQuestions({ onPick, disabled }: { onPick: (text: string) => void; disabled: boolean }) {
  return (
    <div className="examples">
      <span className="examples-label">Try</span>
      {EXAMPLE_QUESTIONS.map((q) => (
        <button key={q.text} type="button" title={q.text} disabled={disabled} onClick={() => onPick(q.text)}>
          {q.label}
        </button>
      ))}
    </div>
  )
}
