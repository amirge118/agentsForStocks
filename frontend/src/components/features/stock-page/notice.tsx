import type { ReactNode } from "react"

import { Icon } from "./icons"

/** Something to know before reading on. No alert role: it was there when the page loaded. */
export function Notice({ children }: { children: ReactNode }) {
  return (
    <div role="note" className="flex gap-2.5 rounded-control border border-rule-2 bg-paper-3 px-4 py-3 text-sm">
      <Icon name="notice" className="mt-1.5 text-accent" />
      <div className="min-w-0 space-y-1 break-words">{children}</div>
    </div>
  )
}
