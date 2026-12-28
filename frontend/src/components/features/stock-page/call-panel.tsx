"use client"

import { FindingLabel } from "@/components/features/stocks/compliance-marker"
import { ScoreScale } from "@/components/features/stocks/score-scale"
import { English, Ltr, Original } from "@/components/ui/bidi"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api/client"
import { isStale, marketDaysBetween } from "@/lib/charts"
import { formatConfidence, formatDate, formatScore } from "@/lib/format"
import { useRecommendation } from "@/lib/hooks/queries"
import { GLOSSARY } from "@/lib/i18n/glossary"
import { he } from "@/lib/i18n/he"
import type { Explanations, Recommendation } from "@/types/api"

import { CorrectnessLine } from "./correctness-line"
import { Icon } from "./icons"
import { Notice } from "./notice"
import { SentenceText } from "./tone-sentence"

export const PANEL = "min-w-0 rounded-card border border-rule bg-paper-2 p-5"

export function StaleNotice({ runDate }: { runDate: string }) {
  if (!isStale(runDate)) return null
  return (
    <Notice>
      <p>
        {he.stockPage.stale.from}
        <Ltr className="font-mono">{formatDate(runDate)}</Ltr>, {he.stockPage.stale.ago}{" "}
        <Ltr className="font-mono">{marketDaysBetween(runDate, new Date().toISOString())}</Ltr>{" "}
        {he.stockPage.stale.days}
      </p>
    </Notice>
  )
}

const ARROWS = { BUY: "up", HOLD: "flat", SELL: "down" } as const

/** The call as a word and an arrow, in ink: a BUY is not a gain. */
function Call({ rec }: { rec: Recommendation }) {
  if (!rec.action) return <p className="text-xl">{he.recommendation.noCall}</p>
  return (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-2 text-call font-semibold">
      <Icon name={ARROWS[rec.action]} size={28} />
      <span>{he.names.action(rec.action)}</span>{" "}
      <English className="text-xl font-normal text-muted">{rec.action}</English>
    </p>
  )
}

function Facts({ rec, sent }: { rec: Recommendation; sent?: string }) {
  const { confidence } = GLOSSARY
  // The reason below names the score as the API wrote it (+15.04 past a limit of +15): say the same
  const score = sent ?? (rec.weighted_score === null ? null : formatScore(rec.weighted_score))
  return (
    <>
      <dl className="flex flex-wrap gap-x-8 gap-y-3">
        <div>
          <dt className="text-xs text-muted">{he.common.score}</dt>
          <dd className="font-mono text-xl">
            {score === null ? he.common.notAvailable : <Ltr>{score}</Ltr>}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted">
            {confidence.he} <English>{confidence.en}</English>
          </dt>
          <dd className="font-mono text-xl">
            <Ltr>{formatConfidence(rec.confidence)}</Ltr>
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted">{he.stockPage.dataDate}</dt>
          <dd className="font-mono text-xl">
            <Ltr>{formatDate(rec.run_date)}</Ltr>
          </dd>
        </div>
      </dl>
      {rec.weighted_score !== null && <ScoreScale score={rec.weighted_score} display={score ?? undefined} />}
    </>
  )
}

function ReviewNotices({ rec }: { rec: Recommendation }) {
  return (
    <>
      {(rec.needs_review?.length ?? 0) > 0 && (
        <Notice>
          <p>{he.recommendation.needsReview}</p>
          <Original>
            <ul>
              {rec.needs_review!.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          </Original>
        </Notice>
      )}
      {rec.compliance.status !== "pass" && (
        <Notice>
          <p>{rec.compliance.status === "fail" ? he.compliance.replacedLong : he.compliance.flaggedLong}</p>
          {rec.compliance.findings.map((finding, i) => (
            <p key={`${finding.rule}-${i}`}>
              <FindingLabel finding={finding} />
            </p>
          ))}
        </Notice>
      )}
    </>
  )
}

/** The call, the score with its limits, and the one sentence that says why. */
export function CallPanel({ symbol, explanations }: { symbol: string; explanations: Explanations }) {
  const { data: rec, isPending, isError, error, refetch } = useRecommendation(symbol)
  const { call, disclaimer, run_date } = explanations
  // 404: agents ran but there is no recommendation yet; the API's sentence says so
  const failed = isError && !(error instanceof ApiError && error.status === 404)

  if (isPending) {
    return <Skeleton className="h-96 w-full rounded-card" aria-label={he.recommendation.loading} />
  }
  return (
    <section aria-label={he.stockPage.call} className={`${PANEL} space-y-4`}>
      <StaleNotice runDate={run_date} />
      {failed && (
        <div role="alert" className="flex flex-wrap items-center gap-3 text-sm">
          <span className="text-bad">
            {he.common.loadError(he.recommendation.what)}: <English>{error.message}</English>
          </span>
          <button type="button" onClick={() => void refetch()} className="min-h-11 rounded-control border border-control px-4">
            {he.common.retry}
          </button>
        </div>
      )}
      {rec && (
        <>
          <ReviewNotices rec={rec} />
          <Call rec={rec} />
          <Facts rec={rec} sent={call.figures.find((f) => f.key === "score")?.display} />
        </>
      )}
      <div className="space-y-2">
        <h2 className="text-sm">{he.stockPage.why}</h2>
        <p className="max-w-[60ch] text-[1.0625rem]">
          <SentenceText sentence={call} />
        </p>
        {call.id === "call.model" && rec && (
          <Original by="model">
            {rec.reasoning}
          </Original>
        )}
      </div>
      <CorrectnessLine symbol={symbol} />
      <p className="text-xs text-muted">{disclaimer}</p>
    </section>
  )
}
