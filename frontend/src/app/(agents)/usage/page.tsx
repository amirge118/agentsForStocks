import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { ProviderQuotas } from "@/components/features/llm/provider-quotas"
import { UsageTable } from "@/components/features/llm/usage-table"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { he } from "@/lib/i18n/he"

export default function UsagePage() {
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>{he.providers.title}</CardTitle>
          <CardDescription>{he.providers.description}</CardDescription>
        </CardHeader>
        <CardContent>
          <AgentErrorBoundary label={he.providers.what}>
            <ProviderQuotas />
          </AgentErrorBoundary>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{he.usage.title}</CardTitle>
          <CardDescription>{he.usage.description}</CardDescription>
        </CardHeader>
        <CardContent className="px-0">
          <AgentErrorBoundary label={he.usage.what}>
            <UsageTable />
          </AgentErrorBoundary>
        </CardContent>
      </Card>
    </div>
  )
}
