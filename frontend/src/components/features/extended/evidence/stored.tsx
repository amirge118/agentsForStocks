/** What every table and list of stored evidence shares. */
import type { ReactNode } from "react"

import { Icon } from "@/components/features/stock-page/icons"
import { EVIDENCE } from "@/lib/i18n/blocks"

import { record, type Result } from "../values"

/** The rows stored under `evidence`, or null for a result stored before they were kept. */
export function storedRows(result: Result, key: string): Result[] | null {
  const list = record(result.evidence)[key]
  return Array.isArray(list) ? list.map(record) : null
}

/** Not stored is not the same as none: the next run brings it. */
export function Later() {
  return <p className="text-sm text-ink-2">{EVIDENCE.later}</p>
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
export function newestFirst(rows: Result[]): Result[] {
  const day = (row: Result) => (typeof row.date === "string" ? row.date : "")
  return [...rows].sort((a, b) => day(b).localeCompare(day(a)))
}
