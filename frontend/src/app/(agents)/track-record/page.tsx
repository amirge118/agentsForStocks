import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { TrackRecordTable } from "@/components/features/outcomes/track-record-table"
import { Term } from "@/components/ui/bidi"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { he } from "@/lib/i18n/he"

export default function TrackRecordPage() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{he.outcomes.title}</CardTitle>
        <CardDescription>
          {he.outcomes.pageStart} <Term name="benchmark" />
          {he.outcomes.pageEnd}
        </CardDescription>
      </CardHeader>
      <CardContent className="px-0">
        <AgentErrorBoundary label={he.outcomes.what}>
          <TrackRecordTable />
        </AgentErrorBoundary>
      </CardContent>
    </Card>
  )
}
