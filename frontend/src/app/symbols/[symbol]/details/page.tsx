import Link from "next/link"
import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { AgentRunsTable } from "@/components/features/agents/agent-runs-table"
import { RunPipelineButton } from "@/components/features/dashboard/run-pipeline-button"
import { AgentPanels } from "@/components/features/stocks/agent-panels"
import { RecommendationCard } from "@/components/features/stocks/recommendation-card"
import { ScoreHistoryChart } from "@/components/features/stocks/score-history-chart"
import { TrackRecordCard } from "@/components/features/stocks/track-record-card"
import { Ltr } from "@/components/ui/bidi"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { he } from "@/lib/i18n/he"

/** Everything the agents stored for a symbol, in detail. T-41 will replace this page. */
export default async function SymbolDetailsPage({ params }: { params: Promise<{ symbol: string }> }) {
  const symbol = decodeURIComponent((await params).symbol).toUpperCase()
  return (
    <>
      <div className="flex flex-wrap items-center justify-end gap-2">
        <h1 className="me-auto text-xl">
          {he.stockPage.details}: <Ltr>{symbol}</Ltr>
        </h1>
        <Link
          href={`/symbols/${encodeURIComponent(symbol)}`}
          className="inline-flex min-h-9 items-center text-sm underline decoration-control underline-offset-4 hover:text-accent"
        >
          {he.stockPage.backToStock}
        </Link>
        <Link
          href={`/symbols/${encodeURIComponent(symbol)}/story`}
          className="inline-flex h-9 items-center rounded-control border border-control bg-paper-2 px-4 text-sm hover:bg-paper-3"
        >
          {he.symbol.story}
        </Link>
        <RunPipelineButton symbols={[symbol]} />
      </div>
      <AgentErrorBoundary label={he.symbol.recommendation}>
        <RecommendationCard symbol={symbol} />
      </AgentErrorBoundary>
      <AgentErrorBoundary label={he.symbol.agentPanels}>
        <AgentPanels symbol={symbol} />
      </AgentErrorBoundary>
      <Card>
        <CardContent className="p-6">
          <AgentErrorBoundary label={he.symbol.scoreHistory}>
            <ScoreHistoryChart symbol={symbol} />
          </AgentErrorBoundary>
        </CardContent>
      </Card>
      <AgentErrorBoundary label={he.symbol.trackRecord}>
        <TrackRecordCard symbol={symbol} />
      </AgentErrorBoundary>
      <Card>
        <CardHeader>
          <CardTitle>{he.symbol.recentRuns}</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <AgentErrorBoundary label={he.symbol.runs}>
            <AgentRunsTable filters={{ symbol, limit: 50 }} />
          </AgentErrorBoundary>
        </CardContent>
      </Card>
    </>
  )
}
