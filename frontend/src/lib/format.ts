/** Finance formatting rules from CLAUDE.md — keep every number on screen consistent. */

export function formatCurrency(n: number): string {
  return n.toLocaleString("en-US", { style: "currency", currency: "USD" })
}

/** Money with an explicit sign: 12.3 → "+$12.30", -5 → "-$5.00", 0 → "$0.00". */
export function formatSignedCurrency(n: number): string {
  const sign = n > 0 ? "+" : n < 0 ? "-" : ""
  return `${sign}${formatCurrency(Math.abs(n))}`
}

/** A share of a whole, no sign: 21.64 → "21.6%". */
export function formatShare(n: number): string {
  return `${n.toFixed(1)}%`
}

/** Percentage with an explicit sign: 12.3 → "+12.30%". */
export function formatPercent(n: number): string {
  return `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`
}

/** Signed score without a unit: 42 → "+42.0". */
export function formatScore(n: number): string {
  return `${n >= 0 ? "+" : ""}${n.toFixed(1)}`
}

/** 0-100 confidence → "72%". */
export function formatConfidence(n: number): string {
  return `${Math.round(n)}%`
}

export function formatDate(iso: string): string {
  // Market dates are plain YYYY-MM-DD — format in UTC so the day never shifts
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    month: "short",
    day: "numeric",
    year: "numeric",
  })
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  })
}

/** Text + background classes for a gain / loss / flat value. */
export function toneClasses(n: number): string {
  if (n > 0) return "text-ok bg-ok-soft"
  if (n < 0) return "text-bad bg-bad-soft"
  return "text-muted bg-paper-3"
}

/** LLM cost: dollars with up to 4 decimals (calls cost fractions of a cent). */
export function formatCost(n: number | null): string {
  if (n === null) return "—"
  return n.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  })
}

/** Token counts with thousands separators: 12345 → "12,345". */
export function formatTokens(n: number): string {
  return n.toLocaleString("en-US")
}

/** A return given as a fraction, as a signed percentage: 0.0123 → "+1.23%"; null → "—". */
export function formatReturn(fraction: number | null): string {
  return fraction === null ? "—" : formatPercent(fraction * 100)
}

function count(n: number, one: string): string {
  return `${n} ${one}${n === 1 ? "" : "s"}`
}

/** A track record's sample: "9 independent calls", "48 daily rows". */
export function formatCalls(calls: number): string {
  return count(calls, "independent call")
}

export function formatDailyRows(rows: number): string {
  return count(rows, "daily row")
}

/** What is shown instead of a percentage when the sample is too small for one. */
export function formatTooFew(stats: { hits: number; calls: number; daily_rows: number }): string {
  return `${stats.hits} right of ${formatCalls(stats.calls)} (${formatDailyRows(stats.daily_rows)}). Too few for a percentage.`
}

/** Share of calls that were right: 0.667 → "67%"; null (too few calls) → "—". */
export function formatHitRate(rate: number | null): string {
  return rate === null ? "—" : `${Math.round(rate * 100)}%`
}
