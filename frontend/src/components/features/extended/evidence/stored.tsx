/** What every table and list of stored evidence shares. */
import type { ReactNode } from "react"

import { Icon } from "@/components/features/stock-page/icons"
import { EVIDENCE } from "@/lib/i18n/blocks"
import { he } from "@/lib/i18n/he"

import { record, type Result } from "../values"

/** Null: stored before the rows were kept. "unreadable": something else is where they go. */
export type Stored = Result[] | null | "unreadable"

const isRecord = (value: unknown) => typeof value === "object" && value !== null && !Array.isArray(value)

export function storedRows(result: Result, key: string): Stored {
  const { evidence } = result
  if (evidence === null || evidence === undefined) return null
  if (!isRecord(evidence)) return "unreadable"
  const list = record(evidence)[key]
  if (list === null || list === undefined) return null
  return Array.isArray(list) ? list.map(record) : "unreadable"
}

/** Not stored is not the same as none: the agent's next analysis brings it. */
export function Later() {
  return <p className="text-sm text-ink-2">{EVIDENCE.later}</p>
}

/** Why there are no rows to draw. */
export function Absent({ rows }: { rows: null | "unreadable" }) {
  return rows === null ? <Later /> : <p className="text-sm text-ink-2">{he.extended.badShape}</p>
}

export function More({ label, children }: { label: string; children: ReactNode }) {
  return (
    <details className="group/more">
      <summary className="flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 text-sm text-ink-2 underline decoration-control underline-offset-4 hover:text-ink [&::-webkit-details-marker]:hidden">
        {label}
        <Icon name="chevron" className="group-open/more:rotate-180" />
      </summary>
      <div className="pt-2">{children}</div>
    </details>
  )
}

/** Newest first; a row without a date goes last. */
export function newestFirst(rows: Stored): Stored {
  if (!Array.isArray(rows)) return rows
  const day = (row: Result) => (typeof row.date === "string" ? row.date : "")
  return [...rows].sort((a, b) => day(b).localeCompare(day(a)))
}
