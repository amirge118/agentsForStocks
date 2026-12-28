import { he } from "@/lib/i18n/he"
import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { AnalysisStory } from "@/components/features/stocks/analysis-story"

export default async function StoryPage({ params }: { params: Promise<{ symbol: string }> }) {
  const symbol = decodeURIComponent((await params).symbol).toUpperCase()
  return (
    <AgentErrorBoundary label={he.symbol.analysisStory}>
      <AnalysisStory symbol={symbol} />
    </AgentErrorBoundary>
  )
}
