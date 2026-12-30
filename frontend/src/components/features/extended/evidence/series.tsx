"use client"

/**
 * Figures by year: a small chart for each measure, then the table on demand. Time runs left
 * to right in both, and a year without a figure stays a gap (docs/DESIGN.md 3.1, 4).
 */
import type { ReactNode } from "react"

import { Ltr, Term } from "@/components/ui/bidi"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { formatLarge } from "@/lib/format"
import { EVIDENCE } from "@/lib/i18n/blocks"
import { he } from "@/lib/i18n/he"
import type { Term as TermKey } from "@/lib/i18n/glossary"
import { cn } from "@/lib/utils"

import { large, none, num, show, words, type Result } from "../values"
import { Absent, More, storedRows } from "./stored"

const YEARS = 5
/** The names stay in view while the years scroll under them (`left` inside a left-to-right table) */
const STICKY = "sticky left-0 z-10 w-24 min-w-24"

export interface Measure {
  key: string
  name: string
  /** A professional measure: drawn with its English beside the Hebrew (DESIGN 3.1) */
  term?: TermKey
  kind: "money" | "share"
  /** Measures with the same scale are drawn to the same height, so they can be compared */
  scale: string
}

const label = (measure: Measure) => (measure.term ? <Term name={measure.term} /> : measure.name)

type Years = { year: string; row: Result | undefined }[]

/** The last five fiscal years, oldest first; a year no statement covers is still a column. */
export function lastYears(rows: Result[]): Years {
  const byYear = new Map(
    rows.flatMap((row) => {
      const year = words(row.year)
      return year && /^\d{4}$/.test(year) ? [[Number(year), row] as const] : []
    }),
  )
  if (byYear.size === 0) return []
  const last = Math.max(...byYear.keys())
  const first = Math.max(Math.min(...byYear.keys()), last - YEARS + 1)
  return Array.from({ length: last - first + 1 }, (_, i) => ({ year: String(first + i), row: byYear.get(first + i) }))
}

const asText = (kind: Measure["kind"], n: number) => {
  if (kind === "share") return `${(n * 100).toFixed(1)}%`
  const { number, unit } = formatLarge(n)
  return unit ? `${number} ${unit}` : number
}

const figure = (kind: Measure["kind"], value: unknown): ReactNode => {
  const n = num(value)
  if (n === null) return none()
  return kind === "share" ? show.share(n) : large(n)
}

function Chart({ measure, years, domain }: { measure: Measure; years: Years; domain: [number, number] }) {
  const [low, high] = domain
  const span = high - low || 1
  const zero = (-low / span) * 100
  const latest = years.at(-1)!
  return (
    <figure className="min-w-0 space-y-1">
      <figcaption className="text-sm">
        <span className="block text-ink-2">{label(measure)}</span>
        <span className="text-xs text-muted">
          <Ltr className="font-mono">{latest.year}</Ltr>: {figure(measure.kind, latest.row?.[measure.key])}
        </span>
      </figcaption>
      <div
        role="img"
        aria-label={EVIDENCE.chart(measure.name, years[0]!.year, latest.year)}
        dir="ltr"
        className="relative flex h-16 gap-0.5"
      >
        {years.map(({ year, row }) => {
          const value = num(row?.[measure.key])
          const height = value === null ? 0 : (Math.abs(value) / span) * 100
          return (
            <div
              key={year}
              data-year={year}
              title={`${year}: ${value === null ? he.common.notAvailable : asText(measure.kind, value)}`}
              className="relative h-full flex-1"
            >
              {/* A zero is a mark on the line; a year without a figure leaves it bare */}
              {value === 0 && (
                <span
                  data-bar="zero"
                  className="absolute inset-x-0 z-10 h-1 translate-y-1/2 bg-cool"
                  style={{ bottom: `${zero}%` }}
                />
              )}
              {value !== null && value !== 0 && (
                <span
                  data-bar={value < 0 ? "below" : "above"}
                  className={cn("absolute inset-x-0 bg-cool", value < 0 ? "rounded-b-chip" : "rounded-t-chip")}
                  style={
                    value < 0
                      ? { top: `${100 - zero}%`, height: `${height}%` }
                      : { bottom: `${zero}%`, height: `${height}%` }
                  }
                />
              )}
            </div>
          )
        })}
        <span className="absolute inset-x-0 h-px bg-rule-2" style={{ bottom: `${zero}%` }} />
      </div>
      <div dir="ltr" className="flex justify-between font-mono text-xs text-muted">
        <span>{years[0]!.year}</span>
        {years.length > 1 && <span>{latest.year}</span>}
      </div>
    </figure>
  )
}

export function YearSeries({ result, title, measures }: { result: Result; title: string; measures: Measure[] }) {
  const rows = storedRows(result, "years")
  if (!Array.isArray(rows)) return <Absent rows={rows} />
  const years = lastYears(rows)
  if (!years.some(({ row }) => measures.some((m) => num(row?.[m.key]) !== null))) return none()
  const domain = (scale: string): [number, number] => {
    const values = measures
      .filter((m) => m.scale === scale)
      .flatMap((m) => years.flatMap(({ row }) => num(row?.[m.key]) ?? []))
    return [Math.min(0, ...values), Math.max(0, ...values)]
  }
  const money = measures.some((m) => m.kind === "money")
  return (
    <div className="space-y-3">
      <div className={cn("grid grid-cols-2 gap-4", measures.length > 3 ? "sm:grid-cols-4" : "sm:grid-cols-3")}>
        {measures.map((measure) => (
          <Chart key={measure.key} measure={measure} years={years} domain={domain(measure.scale)} />
        ))}
      </div>
      <p className="text-xs text-muted">{money ? EVIDENCE.moneyScale : EVIDENCE.shareScale}</p>
      <More label={EVIDENCE.table}>
        <Table dir="ltr" aria-label={title}>
          <TableHeader>
            <TableRow>
              <TableHead dir="rtl" className={cn(STICKY, "bg-paper-3 px-2")}>
                <span className="sr-only">{EVIDENCE.measure}</span>
              </TableHead>
              {years.map(({ year }) => (
                <TableHead key={year} scope="col" className="px-2 text-end font-mono">
                  {year}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {measures.map((measure) => (
              <TableRow key={measure.key}>
                <th scope="row" dir="rtl" className={cn(STICKY, "bg-paper-2 p-2 text-start text-xs font-medium text-muted")}>
                  {label(measure)}
                </th>
                {years.map(({ year, row }) => (
                  // Each cell reads right to left, so its start is the end its year's head is on
                  <TableCell key={year} dir="rtl" className="p-2 text-start whitespace-nowrap">
                    {figure(measure.kind, row?.[measure.key])}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </More>
    </div>
  )
}
