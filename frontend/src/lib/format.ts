/** Finance formatting rules from CLAUDE.md — keep every number on screen consistent. */

export function formatCurrency(n: number): string {
  return n.toLocaleString("en-US", { style: "currency", currency: "USD" })
}

/** Percentage with an explicit sign: 12.3 → "+12.30%". */
export function formatPercent(n: number): string {
  return `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`
}

/** Signed score without a unit: 42 → "+42.0"; a score that rounds to zero is "0.0". */
export function formatScore(n: number): string {
  if (Number(n.toFixed(1)) === 0) return "0.0"
  return `${n >= 0 ? "+" : ""}${n.toFixed(1)}`
}

/** A score that shows as 0.0 is zero: no colour, and no "-0.0" read out. */
export function shownScore(n: number): number {
  return Number(n.toFixed(1)) === 0 ? 0 : n
}

/** 0-100 confidence → "72%". */
export function formatConfidence(n: number): string {
  return `${Math.round(n)}%`
}

/** Day.month.year, as Hebrew readers write a date: "2026-10-23" → "23.10.2026". */
export function formatDate(iso: string): string {
  // Market dates are plain YYYY-MM-DD — format in UTC so the day never shifts
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("he-IL", {
    timeZone: "UTC",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  })
}

/** A chart tick: the day and month only. */
export function formatDayMonth(iso: string): string {
  return formatDate(iso).slice(0, 5)
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString("he-IL", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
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

/** A track record's sample: "9 קריאות בלתי תלויות", "48 שורות יומיות". */
export function formatCalls(calls: number): string {
  return calls === 1 ? "קריאה בלתי תלויה אחת" : `${calls} קריאות בלתי תלויות`
}

export function formatDailyRows(rows: number): string {
  return rows === 1 ? "שורה יומית אחת" : `${rows} שורות יומיות`
}

/** What is shown instead of a percentage when the sample is too small for one. */
export function formatTooFew(stats: { hits: number; calls: number; daily_rows: number }): string {
  return `צדקנו ב-${stats.hits} מתוך ${formatCalls(stats.calls)} (${formatDailyRows(stats.daily_rows)}). מעט מדי לאחוז.`
}

/** Share of calls that were right: 0.667 → "67%"; null (too few calls) → "—". */
export function formatHitRate(rate: number | null): string {
  return rate === null ? "—" : `${Math.round(rate * 100)}%`
}

/**
 * A large figure in Hebrew units, rounded as the backend's sentences round it. The unit is
 * returned apart: Hebrew inside a figure that is set left to right would break.
 */
export function formatLarge(n: number): { number: string; unit: string | null } {
  const size = Math.abs(n)
  const fixed = (value: number, digits: number) =>
    value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })
  if (size >= 999.95e9) return { number: fixed(n / 1e12, 2), unit: "טריליון" }
  if (size >= 999.5e6) return { number: fixed(n / 1e9, 1), unit: "מיליארד" }
  if (size >= 999_999.5) return { number: fixed(n / 1e6, size < 9.95e6 ? 1 : 0), unit: "מיליון" }
  const whole = n.toLocaleString("en-US", { maximumFractionDigits: 0 })
  // A small negative rounds to "-0", which is just zero
  return { number: whole === "-0" ? "0" : whole, unit: null }
}
