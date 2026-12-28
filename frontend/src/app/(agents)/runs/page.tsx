import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { AgentRunsTable } from "@/components/features/agents/agent-runs-table"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { he } from "@/lib/i18n/he"

export default function RunsPage() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{he.runs.title}</CardTitle>
        <CardDescription>{he.runs.description}</CardDescription>
      </CardHeader>
      <CardContent className="p-0">
        <AgentErrorBoundary label={he.runs.what}>
          <AgentRunsTable filters={{ limit: 200 }} />
        </AgentErrorBoundary>
      </CardContent>
    </Card>
  )
}
