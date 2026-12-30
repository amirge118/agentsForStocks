"use client"

/**
 * Lists and tables of stored evidence. Every name and headline here is outside text: it is
 * written as a text node, isolated, and a link opens only through webLink().
 */
import { useId, type ReactNode } from "react"

import { English, Ltr } from "@/components/ui/bidi"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { EVIDENCE, FIELDS, WORDS } from "@/lib/i18n/blocks"
import { webLink } from "@/lib/links"

import { none, num, show, words, type Result } from "../values"
import { Absent, More, newestFirst, storedRows, type Stored } from "./stored"

/** What the agents store of a list, at most. */
const KEPT = 10
/** Rows on screen before the reader asks for the rest. */
const FIRST = 3

/**
 * The stored rows that hold something, as a short list and the rest on demand.
 * `empty` is what an empty list means: a finding for some, nothing to say for others.
 */
function Rows({
  rows,
  fields,
  empty,
  note,
  draw,
}: {
  rows: Stored
  fields: string[]
  empty?: string
  note?: string
  draw: (row: Result) => ReactNode
}) {
  if (!Array.isArray(rows)) return <Absent rows={rows} />
  const held = rows.filter((row) => fields.some((f) => num(row[f]) !== null || words(row[f]) !== null)).slice(0, KEPT)
  if (held.length === 0) return empty ? <p className="text-sm text-ink-2">{empty}</p> : none()
  const list = (part: Result[]) => (
    <ul className="divide-y divide-rule">
      {part.map((row, i) => (
        <li key={i} className="space-y-1 py-2">
          {draw(row)}
        </li>
      ))}
    </ul>
  )
  return (
    <div className="space-y-1">
      {list(held.slice(0, FIRST))}
      {held.length > FIRST && <More label={EVIDENCE.more(held.length - FIRST)}>{list(held.slice(FIRST))}</More>}
      {note && <p className="text-xs text-muted">{note}</p>}
    </div>
  )
}

/** "Label: value" pairs on one wrapping line. */
function Pairs({ pairs }: { pairs: [string, ReactNode][] }) {
  return (
    <p className="flex flex-wrap gap-x-3 text-sm">
      {pairs.map(([label, value]) => (
        <span key={label}>
          <span className="text-muted">{label}:</span> {value}
        </span>
      ))}
    </p>
  )
}

function Headline({ row }: { row: Result }) {
  const id = useId()
  const link = webLink(row.link)
  const written = words(row.link)
  return (
    <>
      {/* A block of English reads and aligns left to right (DESIGN 4) */}
      <p id={id} lang="en" dir="ltr" className="w-fit max-w-[70ch] text-sm wrap-anywhere">
        <bdi>{words(row.title)}</bdi>
      </p>
      <Pairs
        pairs={[
          [FIELDS.publisher, show.outside(row.publisher)],
          [FIELDS.date, show.date(row.date)],
        ]}
      />
      {link ? (
        <a
          href={link.href}
          target="_blank"
          rel="noopener noreferrer"
          aria-describedby={id}
          className="inline-flex min-h-11 items-center text-sm underline decoration-control underline-offset-4 hover:text-accent"
        >
          <Ltr className="wrap-anywhere">{link.host}</Ltr>
          <span className="sr-only">, {EVIDENCE.newTab}</span>
        </a>
      ) : (
        written && (
          <p className="text-xs text-muted">
            <English className="wrap-anywhere">{written}</English>
          </p>
        )
      )}
    </>
  )
}

export function Headlines({ result }: { result: Result }) {
  const rows = storedRows(result, "headlines")
  return (
    <Rows
      rows={newestFirst(rows)}
      fields={["title"]}
      note={EVIDENCE.kept}
      draw={(row) => <Headline row={row} />}
    />
  )
}

export function InsiderTrades({ result }: { result: Result }) {
  const rows = storedRows(result, "insider_trades")
  return (
    <Rows
      rows={newestFirst(rows)}
      fields={["name", "side", "shares", "value"]}
      empty={WORDS.noneFound}
      note={EVIDENCE.kept}
      draw={(row) => (
        <>
          <p className="text-sm">{show.outside(row.name)}</p>
          <Pairs
            pairs={[
              [FIELDS.role, show.outside(row.role)],
              [FIELDS.date, show.date(row.date)],
              [FIELDS.side, show.word(row.side, (side) => (Object.hasOwn(WORDS.sides, side) ? WORDS.sides[side as "buy"] : undefined))],
              [FIELDS.shares, show.amount(row.shares)],
              [FIELDS.value, show.amount(row.value)],
            ]}
          />
        </>
      )}
    />
  )
}

/** A holder's row: the name, then the shares and how they moved. */
function holding(row: Result, name: unknown, date?: unknown) {
  return (
    <>
      <p className="text-sm">{show.outside(name)}</p>
      <Pairs
        pairs={[
          ...(date === undefined ? [] : [[FIELDS.date, show.date(date)] as [string, ReactNode]]),
          [FIELDS.shares, show.amount(row.shares)],
          [FIELDS.moved, show.signed(row.change)],
        ]}
      />
    </>
  )
}

export function Holders({ result }: { result: Result }) {
  return (
    <Rows
      rows={storedRows(result, "holders")}
      fields={["name", "shares"]}
      note={EVIDENCE.kept}
      draw={(row) => holding(row, row.name)}
    />
  )
}

export function OwnershipTrend({ result }: { result: Result }) {
  const rows = storedRows(result, "ownership_trend")
  return (
    <Rows
      rows={newestFirst(rows)}
      fields={["investor", "shares", "change"]}
      note={EVIDENCE.kept}
      draw={(row) => holding(row, row.investor, row.date ?? null)}
    />
  )
}

export function Documents({ result }: { result: Result }) {
  return (
    <Rows
      rows={storedRows(result, "documents")}
      fields={["source", "date"]}
      draw={(row) => (
        <>
          <p className="text-sm">{show.outside(row.source)}</p>
          <Pairs pairs={[[FIELDS.date, show.date(row.date)]]} />
        </>
      )}
    />
  )
}

interface Column {
  name: string
  /** A figure column aligns to the end */
  figure?: boolean
  cell: (row: Result) => ReactNode
}

function Grid({ rows, fields, title, columns }: { rows: Stored; fields: string[]; title: string; columns: Column[] }) {
  if (!Array.isArray(rows)) return <Absent rows={rows} />
  const held = rows.filter((row) => fields.some((f) => num(row[f]) !== null)).slice(0, KEPT)
  if (held.length === 0) return none()
  return (
    <div className="space-y-1">
      <Table aria-label={title}>
        <caption className="sr-only">{title}</caption>
        <TableHeader>
          <TableRow>
            {columns.map((column) => (
              <TableHead key={column.name} scope="col" className={column.figure ? "px-2 text-end" : "px-2"}>
                {column.name}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {held.map((row, i) => (
            <TableRow key={i}>
              {columns.map((column, at) =>
                // The first column names the row
                at === 0 ? (
                  <th key={column.name} scope="row" className="p-2 text-start font-normal">
                    {column.cell(row)}
                  </th>
                ) : (
                  <TableCell key={column.name} className={column.figure ? "p-2 text-end" : "p-2"}>
                    {column.cell(row)}
                  </TableCell>
                ),
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="text-xs text-muted">{EVIDENCE.fromProvider}</p>
    </div>
  )
}

export function Estimates({ result, title }: { result: Result; title: string }) {
  const rows = storedRows(result, "estimates")
  const period = (row: Result) => words(row.period) ?? ""
  return (
    <Grid
      // Years oldest first; "current fiscal year" sorts ahead of them
      rows={Array.isArray(rows) ? [...rows].sort((a, b) => period(a).localeCompare(period(b))) : rows}
      fields={["revenue_avg", "eps_avg", "analysts"]}
      title={title}
      columns={[
        {
          name: FIELDS.period,
          cell: (row) =>
            show.word(row.period, (key) =>
              Object.hasOwn(WORDS.periods, key) ? WORDS.periods[key as keyof typeof WORDS.periods] : undefined,
            ),
        },
        { name: FIELDS.revenueAvg, figure: true, cell: (row) => show.amount(row.revenue_avg) },
        { name: FIELDS.epsAvg, figure: true, cell: (row) => show.perShare(row.eps_avg) },
        { name: FIELDS.analystCount, figure: true, cell: (row) => show.number(row.analysts) },
      ]}
    />
  )
}

export function Quarters({ result, title }: { result: Result; title: string }) {
  const rows = storedRows(result, "quarters")
  return (
    <Grid
      rows={newestFirst(rows)}
      fields={["eps_actual", "eps_estimated", "surprise_pct"]}
      title={title}
      columns={[
        { name: FIELDS.date, cell: (row) => show.date(row.date) },
        { name: FIELDS.actual, figure: true, cell: (row) => show.perShare(row.eps_actual) },
        { name: FIELDS.estimated, figure: true, cell: (row) => show.perShare(row.eps_estimated) },
        { name: FIELDS.gap, figure: true, cell: (row) => show.percent(row.surprise_pct) },
      ]}
    />
  )
}
