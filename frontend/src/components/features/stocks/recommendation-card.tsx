"use client"

import { ActionBadge } from "@/components/features/stocks/action-badge"
import { ActionWord } from "@/components/features/stocks/action-word"
import { SignalText } from "@/components/features/stocks/signal-text"
import { English, Ltr, OriginalMark, Term } from "@/components/ui/bidi"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api/client"
import { isStale } from "@/lib/charts"
import { formatConfidence, formatDate, formatScore, shownScore, toneClasses } from "@/lib/format"
import { useRecommendation } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import { clean } from "@/lib/text"
import { cn } from "@/lib/utils"
import type { Contribution } from "@/types/api"

import { AgentBreakdownTable } from "./agent-breakdown-table"
import { CallWithReasoning } from "./call-explanation"
import { ComplianceNotice } from "./compliance-notice"
import { ConsensusBar } from "./consensus-bar"
import { ContributionWaterfall } from "./contribution-waterfall"
import { ScoreScale } from "./score-scale"

/** What moved the score, agent by agent; the extended page shows it as its own block. */
export function Breakdown({
  agent_breakdown,
  agents_missing,
  weighted_score,
}: {
  agent_breakdown: Contribution[]
  agents_missing: string[]
  weighted_score: number | null
}) {
  return (
    <>
      <ConsensusBar breakdown={agent_breakdown} />
      {weighted_score !== null && <ContributionWaterfall breakdown={agent_breakdown} score={weighted_score} />}
      {agents_missing.length > 0 && (
        <p className="text-sm text-muted">
          {he.recommendation.missingAnalysts} {agents_missing.map(he.names.agent).join(", ")}
        </p>
      )}
      <AgentBreakdownTable breakdown={agent_breakdown} />
    </>
  )
}

const ACTION_TONE = { BUY: "text-ok", SELL: "text-bad", HOLD: "text-ink" } as const

export function RecommendationCard({ symbol, breakdown = true }: { symbol: string; breakdown?: boolean }) {
  const { data: rec, isPending, isError, error } = useRecommendation(symbol)

  if (isPending) {
    return <Skeleton className="h-64 w-full rounded-card" aria-label={he.recommendation.loading} />
  }

  if (isError) {
    const notYet = error instanceof ApiError && error.status === 404
    return (
      <Card role={notYet ? "status" : "alert"}>
        <CardContent className="p-6 text-sm">
          {notYet ? (
            <span className="text-muted">{he.recommendation.notYet(symbol)}</span>
          ) : (
            <span className="text-bad">
              {he.common.loadError(he.recommendation.what)}: <English>{error.message}</English>
            </span>
          )}
        </CardContent>
      </Card>
    )
  }

  const stale = isStale(rec.run_date)
  return (
    <Card>
      <CardHeader className="gap-6 space-y-0 md:flex-row md:items-start md:justify-between">
        <div className="space-y-2">
          <CardTitle className="flex items-center gap-3 text-xl">
            <Ltr className="font-mono">{rec.symbol}</Ltr>
            <ActionBadge action={rec.action} />
          </CardTitle>
          {/* role="img" lets the label replace the two words with one reading */}
          <p
            role="img"
            className={cn("text-5xl leading-none font-medium", ACTION_TONE[rec.action ?? "HOLD"])}
            aria-label={rec.action ? he.recommendation.label(rec.action) : he.recommendation.noCall}
          >
            {rec.action ? <ActionWord action={rec.action} englishClassName="font-mono text-xl" /> : he.common.notAvailable}
          </p>
          <CardDescription className="flex items-center gap-2">
            <span>
              {he.common.asOf}
              <Ltr>{formatDate(rec.run_date)}</Ltr>
            </span>
            {stale && (
              <span className="rounded-chip border border-accent/40 bg-accent-soft px-1.5 py-0.5 text-xs text-accent">
                {he.recommendation.stale}
              </span>
            )}
          </CardDescription>
        </div>
        <div className="w-full space-y-4 md:max-w-sm">
          <dl className="grid grid-cols-3 gap-6 text-end text-sm">
            <div>
              <dt className="text-muted">{he.common.score}</dt>
              <dd className={cn("font-mono text-lg", toneClasses(shownScore(rec.weighted_score ?? 0)).split(" ")[0])}>
                {rec.weighted_score === null ? he.common.notAvailable : <Ltr>{formatScore(rec.weighted_score)}</Ltr>}
              </dd>
            </div>
            <div>
              <dt className="text-muted">
                <Term name="confidence" />
              </dt>
              <dd className="font-mono text-lg">
                <Ltr>{formatConfidence(rec.confidence)}</Ltr>
              </dd>
            </div>
            <div>
              <dt className="text-muted">{he.common.signal}</dt>
              <dd className="text-lg">
                <SignalText signal={rec.signal} />
              </dd>
            </div>
          </dl>
          {rec.weighted_score !== null && <ScoreScale score={rec.weighted_score} />}
        </div>
      </CardHeader>
      <CardContent className="space-y-6">
        <CallWithReasoning explanation={rec.explanation} reasoning={rec.reasoning} />
        {rec.risk_override_applied && rec.explanation?.code !== "risk_cap" && (
          <p className="rounded-control border border-bad/30 bg-bad-soft px-3 py-2 text-sm text-bad">
            {he.recommendation.riskOverride}
          </p>
        )}
        {(rec.needs_review?.length ?? 0) > 0 && (
          <div className="rounded-control border border-rule-2 bg-paper-3 px-3 py-2 text-sm text-ink-2">
            <p className="text-ink">
              {he.recommendation.needsReview} <OriginalMark />
            </p>
            <ul lang="en" dir="ltr" className="mt-1 w-fit max-w-full list-disc ps-5">
              {rec.needs_review!.map((reason) => (
                <li key={reason}>{clean(reason)}</li>
              ))}
            </ul>
          </div>
        )}
        {breakdown && <Breakdown {...rec} />}
        <ComplianceNotice compliance={rec.compliance} disclaimer={rec.disclaimer} />
      </CardContent>
    </Card>
  )
}
