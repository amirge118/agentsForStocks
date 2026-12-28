import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { AddSymbolForm } from "@/components/features/dashboard/add-symbol-form"
import { RunPipelineButton } from "@/components/features/dashboard/run-pipeline-button"
import { WatchlistTable } from "@/components/features/dashboard/watchlist-table"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { he } from "@/lib/i18n/he"

export default function HomePage() {
  return (
    <>
      <h1 className="sr-only">{he.nav.myStocks}</h1>
      <Card>
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-4 space-y-0">
          <div className="space-y-1.5">
            <CardTitle>{he.watchlist.title}</CardTitle>
            <CardDescription>{he.watchlist.description}</CardDescription>
          </div>
          <div className="flex flex-wrap items-start gap-2">
            <AddSymbolForm />
            <RunPipelineButton />
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <AgentErrorBoundary label={he.watchlist.what}>
            <WatchlistTable />
          </AgentErrorBoundary>
        </CardContent>
      </Card>
    </>
  )
}
