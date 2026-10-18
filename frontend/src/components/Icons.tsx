const base = { width: 16, height: 16, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, 'aria-hidden': true } as const

export const QuestionIcon = () => (
  <svg {...base}>
    <circle cx="8" cy="8" r="6.5" />
    <path d="M6.2 6.2a1.9 1.9 0 1 1 2.7 1.7c-.6.3-.9.7-.9 1.4M8 11.6v.1" strokeLinecap="round" />
  </svg>
)

export const LockIcon = () => (
  <svg {...base}>
    <rect x="3" y="7" width="10" height="7" rx="1.5" />
    <path d="M5 7V5a3 3 0 0 1 6 0v2" />
  </svg>
)

export const GapIcon = () => (
  <svg {...base}>
    <circle cx="8" cy="8" r="6.5" strokeDasharray="2.5 2.5" />
    <path d="M5.5 8h5" strokeLinecap="round" />
  </svg>
)

export const AlertIcon = () => (
  <svg {...base}>
    <circle cx="8" cy="8" r="6.5" />
    <path d="M8 4.5V9M8 11.4v.1" strokeLinecap="round" />
  </svg>
)
