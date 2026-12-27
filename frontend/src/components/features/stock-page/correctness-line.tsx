"use client"

import { Ltr } from "@/components/ui/bidi"
import { formatCalls, formatDailyRows, formatHitRate } from "@/lib/format"
import { useSymbolOutcomes } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"

/**
 * How past calls on this symbol turned out at 20 sessions. By T-32 the API sends a hit
 * rate only with enough independent calls; without one there are counts only.
 */
export function CorrectnessLine({ symbol }: { symbol: string }) {
  const { data, isPending, isError } = useSymbolOutcomes(symbol, 20)
  if (isPending) return null
  if (isError) return <p className="text-sm text-muted">{he.common.loadError(he.outcomes.what)}</p>
  if (data.calls.length === 0) {
    return (
      <p className="text-sm text-ink-2">
        {he.stockPage.noSettled} <Ltr className="font-mono">{data.pending}</Ltr>.
      </p>
    )
  }
  const { hits, calls, daily_rows, hit_rate } = data.overall
  return (
    <p className="text-sm text-ink-2">
      {he.outcomes.rightOn}
      <Ltr className="font-mono">{hits}</Ltr> {he.outcomes.outOf} {formatCalls(calls)} ({formatDailyRows(daily_rows)}
      ).{" "}
      {hit_rate === null ? (
        he.stockPage.noPercent
      ) : (
        <Ltr className="font-mono">{formatHitRate(hit_rate)}</Ltr>
      )}
    </p>
  )
}
