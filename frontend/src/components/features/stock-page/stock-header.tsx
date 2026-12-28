import { Ltr } from "@/components/ui/bidi"
import { formatCurrency, formatDate, formatPercent } from "@/lib/format"
import { he } from "@/lib/i18n/he"
import type { AgentResult } from "@/types/api"

/** Format characters go: a direction control in a provider's name would reorder the title. */
const text = (value: unknown) => (typeof value === "string" ? value.replace(/\p{Cf}/gu, "").trim() : "")
const figure = (value: unknown) => (typeof value === "number" && Number.isFinite(value) ? value : null)

/** Only what the stored scan says; anything else is unknown. */
function whyNoPrice(scan: AgentResult | undefined): string {
  if (!scan) return he.stockPage.noPriceWhy.notRun
  const gaps = scan.result.data_gaps
  const silent = Array.isArray(gaps) && gaps.some((g) => g === "history" || g === "info")
  return silent ? he.stockPage.noPriceWhy.provider : he.stockPage.noPriceWhy.unknown
}

/**
 * Name, symbol, and the price the market scan stored: only the chart asks the provider.
 * The name is the provider's; without one the symbol is the title.
 */
export function StockHeader({
  symbol,
  results,
  analysed,
}: {
  symbol: string
  results?: Map<string, AgentResult>
  /** false while that isn't known, and for a stock with no analysis: then no price is missed */
  analysed: boolean
}) {
  const stored = text(results?.get("broad_analysis")?.result.company_name)
  const name = stored.toUpperCase() === symbol.toUpperCase() ? "" : stored
  const scan = results?.get("market_scanner")
  // A result carried over from an earlier day keeps that day's price
  const priceDate = scan && (text(scan.result.reused_from) || scan.run_date)
  const metrics = scan?.result.metrics
  const values = (metrics && typeof metrics === "object" ? metrics : {}) as Record<string, unknown>
  const price = figure(values.price)
  const change = figure(values.change_pct)
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
      <h1 className="min-w-0 text-3xl break-words">
        {name ? (
          <>
            <Ltr>{name}</Ltr> <Ltr className="text-[0.88em] font-normal text-muted">{symbol}</Ltr>
          </>
        ) : (
          <Ltr>{symbol}</Ltr>
        )}
      </h1>
      {analysed && results && price === null && (
        <p className="text-sm text-muted">
          <span className="block">{he.stockPage.noPrice}</span>
          <span className="block">{whyNoPrice(scan)}</span>
        </p>
      )}
      {price !== null && priceDate && (
        <p>
          <Ltr className="font-mono text-3xl">{formatCurrency(price)}</Ltr>{" "}
          {change !== null && (
            <span className="text-sm text-ink-2">
              <Ltr className="font-mono">{formatPercent(change)}</Ltr> {he.stockPage.lastDay}
            </span>
          )}
          <span className="block text-sm text-muted">
            {he.common.asOf}
            <Ltr className="font-mono">{formatDate(priceDate)}</Ltr>
          </span>
        </p>
      )}
    </div>
  )
}
