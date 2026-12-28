import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { LLMCallsList } from "@/components/features/llm/llm-calls-list"
import { Ltr } from "@/components/ui/bidi"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { he } from "@/lib/i18n/he"

export default async function RunPage({ params }: { params: Promise<{ runId: string }> }) {
  const runId = decodeURIComponent((await params).runId)
  return (
    <Card>
      <CardHeader>
        <CardTitle>{he.runs.detailTitle}</CardTitle>
        <CardDescription>
          {he.runs.run} <Ltr className="font-mono">{runId}</Ltr>
        </CardDescription>
      </CardHeader>
      <CardContent>
        <AgentErrorBoundary label={he.runs.calls}>
          <LLMCallsList runId={runId} />
        </AgentErrorBoundary>
      </CardContent>
    </Card>
  )
}
