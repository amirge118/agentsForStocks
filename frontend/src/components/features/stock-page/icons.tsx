/** 14px line icons; every one sits beside a word, so all are hidden from readers. */
const PATHS = {
  good: <path d="M2 7.5 5.5 11 12 3.5" />,
  bad: <path d="M3 3l8 8M11 3l-8 8" />,
  neutral: <path d="M2 5h10M2 9h10" />,
  no_data: <circle cx="7" cy="7" r="5" strokeDasharray="2.5 3" />,
  up: <path d="M7 12V2M3 6l4-4 4 4" />,
  down: <path d="M7 2v10M3 8l4 4 4-4" />,
  flat: <path d="M2 7h10" />,
  chevron: <path d="M3 5l4 4 4-4" />,
  notice: <path d="M7 2v6M7 11.5v.1" />,
} as const

export function Icon({ name, size = 14, className }: { name: keyof typeof PATHS; size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 14 14"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      data-icon={name}
      className={className ? `shrink-0 ${className}` : "shrink-0"}
    >
      {PATHS[name]}
    </svg>
  )
}
