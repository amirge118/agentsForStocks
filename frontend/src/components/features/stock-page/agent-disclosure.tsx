import { ReviewMarker } from "@/components/features/stocks/review-marker"
import { Ltr, Original } from "@/components/ui/bidi"
import { formatConfidence, formatDate } from "@/lib/format"
import { he } from "@/lib/i18n/he"
import { BaseAgentResultSchema, type AgentInfo, type AgentResult, type Question } from "@/types/api"

import { Icon } from "./icons"

/** The agent that makes the call: weight 0, yet not without a say (docs/DESIGN.md 2.3). */
const CALLER = "recommendation"

/** Who feeds each question (docs/DESIGN.md 2.3). */
export const QUESTION_AGENTS: Record<Question["id"], readonly string[]> = {
  company: ["broad_analysis"],
  business: ["financial_history", "moat", "fundamentals"],
  growth: ["financial_history", "growth", "earnings"],
  price: ["valuation", "fundamentals"],
  risk: ["risk"],
  now: ["earnings", "institutional", "sentiment", "technicals", "market_scanner"],
  change_mind: ["recommendation", "outcome_review"],
}

/** The agents that also run on a fund; the others analyse a company (the backend's company_only). */
export const FUND_AGENTS: ReadonlySet<string> = new Set(["sentiment", "technicals", "market_scanner"])

export function weightOf(agents: AgentInfo[] | undefined, name: string): number | undefined {
  return agents?.find((a) => a.name === name)?.recommendation_weight
}

/** Highest weight first; an unknown weight goes last. */
export function byWeight(agents: AgentInfo[] | undefined) {
  return (a: string, b: string) => (weightOf(agents, b) ?? -1) - (weightOf(agents, a) ?? -1)
}

export function WeightText({ name, weight }: { name: string; weight: number | undefined }) {
  if (name === CALLER) return <span>{he.stockPage.decides}</span>
  if (weight === undefined) return <span>{he.stockPage.weightUnknown}</span>
  if (weight === 0) return <span>{he.stockPage.noVote}</span>
  return (
    <span>
      {he.common.weight} <Ltr className="font-mono">{weight}</Ltr>
    </span>
  )
}

export const META = "flex flex-wrap items-baseline gap-x-4 gap-y-0.5 text-xs text-muted"

function AgentRow({ name, row, weight }: { name: string; row?: AgentResult; weight: number | undefined }) {
  const parsed = row ? BaseAgentResultSchema.safeParse(row.result) : null
  return (
    <li className="space-y-3 border-t border-rule py-3">
      <p className={META}>
        <strong className="text-sm font-medium text-ink">{he.names.agent(name)}</strong>
        {parsed?.success && (
          <>
            <span>{he.names.signal(parsed.data.signal)}</span>
            <span>
              {he.stockPage.confidence} <Ltr className="font-mono">{formatConfidence(parsed.data.confidence)}</Ltr>
            </span>
          </>
        )}
        <WeightText name={name} weight={weight} />
        {row && (
          <span className="whitespace-nowrap">
            {he.stockPage.computed}
            <Ltr className="font-mono">{formatDate(parsed?.data?.reused_from ?? row.run_date)}</Ltr>
          </span>
        )}
        {parsed?.success && <ReviewMarker reasons={parsed.data.needs_review} />}
      </p>
      {!row ? (
        <p className="text-sm text-ink-2">{he.stockPage.notRun}</p>
      ) : parsed?.success ? (
        <Original by="model">
          {parsed.data.reasoning}
        </Original>
      ) : (
        <p className="text-sm text-ink-2">{he.story.badShape}</p>
      )}
    </li>
  )
}

/** "Who said this": a native disclosure, so Enter and Space work as they are. */
export function AgentDisclosure({
  names,
  results,
  agents,
}: {
  names: readonly string[]
  results: Map<string, AgentResult>
  agents: AgentInfo[] | undefined
}) {
  if (names.length === 0) return null
  return (
    <details className="group lg:col-start-1">
      <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-2 text-sm text-ink-2 underline decoration-control underline-offset-4 hover:text-ink [&::-webkit-details-marker]:hidden">
        {he.stockPage.who}
        <Icon name="chevron" className="group-open:rotate-180" />
      </summary>
      <ul>
        {[...names].sort(byWeight(agents)).map((name) => (
          <AgentRow key={name} name={name} row={results.get(name)} weight={weightOf(agents, name)} />
        ))}
      </ul>
    </details>
  )
}
