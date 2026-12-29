/** Reading a stored result, which is untrusted, and writing one figure of it. */
import type { ReactNode } from "react"

import { English, Ltr } from "@/components/ui/bidi"
import { formatCurrency, formatDate, formatLarge, formatPercent } from "@/lib/format"
import { WORDS } from "@/lib/i18n/blocks"
import { he } from "@/lib/i18n/he"
import { clean } from "@/lib/text"

export type Result = Record<string, unknown>

export function record(value: unknown): Result {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Result) : {}
}

export function at(result: Result, path: string): unknown {
  return path.split(".").reduce<unknown>((node, key) => record(node)[key], result)
}

export function rowsAt(result: Result, path: string): Result[] {
  const value = at(result, path)
  return Array.isArray(value) ? value.map(record) : []
}

/** Outside words: no direction or other format characters; a provider's "Unknown" is nothing. */
export function words(value: unknown): string | null {
  if (typeof value !== "string") return null
  const text = clean(value).trim()
  return ["", "unknown", "n/a"].includes(text.toLowerCase()) ? null : text
}

/** `zeroUnknown`: the agent stores 0 when there was nothing to measure (docs/DESIGN.md 2.4). */
export function num(value: unknown, zeroUnknown = false): number | null {
  if (typeof value !== "number" || !Number.isFinite(value)) return null
  return zeroUnknown && value === 0 ? null : value
}

const measured = (text: string) => <Ltr className="font-mono whitespace-nowrap">{text}</Ltr>
const plain = (n: number) => n.toLocaleString("en-US", { maximumFractionDigits: 2 })

export function large(n: number, of?: string, sign = ""): ReactNode {
  const { number, unit } = formatLarge(n)
  const words = [unit, of].filter(Boolean).join(" ")
  return (
    <span className="whitespace-nowrap">
      {measured(sign + number)}
      {words && <span className="font-sans"> {words}</span>}
    </span>
  )
}

export const show = {
  number: (v: unknown, zero?: boolean) => orNone(num(v, zero), (n) => measured(plain(n))),
  /** A share held as a fraction: no sign */
  share: (v: unknown, zero?: boolean) => orNone(num(v, zero), (n) => measured(`${(n * 100).toFixed(1)}%`)),
  /** A change held as a fraction */
  change: (v: unknown) => orNone(num(v), (n) => measured(formatPercent(n * 100))),
  /** A change already in percent */
  percent: (v: unknown, zero?: boolean) => orNone(num(v, zero), (n) => measured(formatPercent(n))),
  /** A company's sum of money, in Hebrew units */
  money: (v: unknown, zero?: boolean) => orNone(num(v, zero), (n) => large(n, "דולר")),
  /** A large count, of shares */
  amount: (v: unknown, zero?: boolean) => orNone(num(v, zero), (n) => large(n)),
  /** A net change in a count: a gain says so */
  signed: (v: unknown) => orNone(num(v), (n) => large(n, undefined, Math.round(n) > 0 ? "+" : "")),
  /** A company's own figure per share: no currency is stored, so none is claimed */
  perShare: (v: unknown) =>
    orNone(num(v), (n) =>
      measured((Math.abs(n) < 0.005 ? 0 : n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })),
    ),
  price: (v: unknown) => orNone(num(v), (n) => measured(formatCurrency(n))),
  date: (v: unknown) => {
    const text = words(v)
    if (!text) return none()
    return /^\d{4}-\d\d-\d\d/.test(text) && !Number.isNaN(Date.parse(text.slice(0, 10)))
      ? measured(formatDate(text))
      : show.outside(text)
  },
  /** A model's or a provider's English; the card marks who wrote it */
  outside: (v: unknown) => orNone(words(v), (text) => <English className="wrap-anywhere">{text}</English>),
  /** A closed word of ours; one without a translation stays the backend's English */
  word: (v: unknown, translate: (key: string) => string | undefined) =>
    orNone(words(v), (key) => translate(key) ?? <English className="wrap-anywhere">{key}</English>),
  flag: (v: unknown) => (typeof v === "boolean" ? (v ? WORDS.yes : WORDS.no) : none()),
}

export function none(): ReactNode {
  return <span className="font-sans text-ink-2">{he.common.notAvailable}</span>
}

function orNone<T>(value: T | null, draw: (value: T) => ReactNode): ReactNode {
  return value === null ? none() : draw(value)
}

/** Label and value, one row each. */
export function Figures({ rows }: { rows: [label: ReactNode, value: ReactNode][] }) {
  return (
    <dl className="max-w-xl space-y-1">
      {rows.map(([label, value], i) => (
        <div key={i} className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] items-baseline gap-x-4">
          <dt className="text-sm text-muted">{label}</dt>
          <dd className="min-w-0 text-base wrap-anywhere">{value}</dd>
        </div>
      ))}
    </dl>
  )
}
