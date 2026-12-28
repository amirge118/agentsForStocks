import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { AgentsTable } from "@/components/features/agents/agents-table"
import { English } from "@/components/ui/bidi"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { he } from "@/lib/i18n/he"

export default function AgentsPage() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{he.agents.title}</CardTitle>
        <CardDescription>
          {he.agents.descriptionStart}
          <English>AGENT_PROFILES</English>
          {he.agents.descriptionMiddle}
          <English>AGENT_REFRESH</English>
          {he.agents.descriptionEnd}
        </CardDescription>
      </CardHeader>
      <CardContent className="p-0">
        <AgentErrorBoundary label={he.agents.what}>
          <AgentsTable />
        </AgentErrorBoundary>
      </CardContent>
    </Card>
  )
}
