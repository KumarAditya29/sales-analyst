import { useId } from 'react'
import './QuestionBox.css'

interface Props {
  value: string
  onChange: (v: string) => void
  onSubmit: () => void
  busy: boolean
}

export function QuestionBox({ value, onChange, onSubmit, busy }: Props) {
  const id = useId()
  return (
    <form
      className="qbox"
      onSubmit={(e) => {
        e.preventDefault()
        if (!busy) onSubmit()
      }}
    >
      <label htmlFor={id} className="sr-only">
        Your question
      </label>
      <textarea
        id={id}
        rows={2}
        value={value}
        placeholder="Ask about sales, returns, credit notes or sell-through…"
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault()
            if (!busy) onSubmit()
          }
        }}
      />
      <button type="submit" disabled={busy || !value.trim()}>
        {busy ? 'Asking…' : 'Ask'}
      </button>
    </form>
  )
}
