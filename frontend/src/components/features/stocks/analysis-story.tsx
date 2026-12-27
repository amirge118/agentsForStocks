"use client"

import Link from "next/link"
import { useEffect, useRef, useState, type RefObject } from "react"

import { ActionWord } from "@/components/features/stocks/action-word"
import { Disclaimer } from "@/components/features/stocks/disclaimer"
import { Ltr, Original, Term } from "@/components/ui/bidi"
import { Empty, LoadError, Loading } from "@/components/features/common/query-states"
import { ApiError } from "@/lib/api/client"
import { consensus, runningScore, type RunningStep } from "@/lib/charts"
import { formatConfidence, formatDate, formatScore, toneClasses } from "@/lib/format"
import { useAgentResults, useAgents, useRecommendation } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"
import { BaseAgentResultSchema, type AgentResult } from "@/types/api"

import { AgentDetail } from "./agent-panels/variants"
import { CallWithReasoning } from "./call-explanation"
import { ScoreScale } from "./score-scale"

const TONE: Record<string, string> = { bullish: "text-ok", bearish: "text-bad", neutral: "text-ink-2" }
const ACTION_TONE = { BUY: "text-ok", SELL: "text-bad", HOLD: "text-ink" } as const

/**
 * The analysis as a scroll: the question, one analyst per screen, then the verdict.
 * scroll-craft rules: motion is transform / opacity only, content is visible without it
 * (the reveal is a CSS scroll timeline, skipped under reduced motion), every number is real.
 */
export function AnalysisStory({ symbol }: { symbol: string }) {
  const rec = useRecommendation(symbol)
  const results = useAgentResults(symbol)
  const agents = useAgents()
  const articleRef = useRef<HTMLElement>(null)
  const actCount = results.data ? results.data.size : 0
  const active = useActiveAct(articleRef, actCount)

  if (rec.isPending || results.isPending) return <Loading label={he.story.loading} className="h-[60vh]" />
  if (rec.isError) {
    return rec.error instanceof ApiError && rec.error.status === 404 ? (
      <Empty>
        {he.story.noStory(symbol)}{" "}
        <Link href={`/symbols/${symbol}`} className="text-ink underline decoration-control hover:text-accent">
          {he.story.back} <Ltr>{symbol}</Ltr>
        </Link>
      </Empty>
    ) : (
      <LoadError what={he.recommendation.what} error={rec.error} />
    )
  }
  if (results.isError) return <LoadError what={he.panels.what} error={results.error} />

  const order = agents.data?.map((a) => a.name) ?? []
  const rank = (agent: string) => (order.indexOf(agent) === -1 ? order.length : order.indexOf(agent))
  const rows = [...results.data.values()]
    .filter((r) => r.agent_type !== "recommendation")
    .sort((a, b) => rank(a.agent_type) - rank(b.agent_type))
  const counts = consensus(rec.data.agent_breakdown)
  const v = rec.data
  const steps = runningScore(
    rows.map((r) => r.agent_type),
    v.agent_breakdown,
  )

  return (
    <article ref={articleRef} aria-label={he.story.label(symbol)} className="story">
      <div className="story-progress" aria-hidden />
      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_16rem] lg:gap-12">
        <div>
          <section data-act={-1} className="story-act flex min-h-[70vh] flex-col justify-center gap-6">
            <p className="text-sm text-muted">
              {he.common.asOf}
              <Ltr>{formatDate(v.run_date)}</Ltr>
            </p>
            <h1 className="max-w-[18ch] text-4xl leading-tight sm:text-6xl">
              {he.story.question} <Ltr className="font-mono">{symbol}</Ltr>?
            </h1>
            <p className="max-w-prose text-lg text-ink-2">
              {he.story.intro(rows.length)}
            </p>
            <p className="text-sm text-muted">{he.story.scroll}</p>
          </section>

          {rows.map((row, i) => (
            <AnalystAct
              key={row.agent_type}
              row={row}
              index={i + 1}
              total={rows.length}
              step={steps[i]!}
              showTotal={v.weighted_score !== null}
            />
          ))}

          {counts.bullish > 0 && counts.bearish > 0 && (
            <section className="story-act flex min-h-[60vh] flex-col justify-center gap-4">
              <h2 className="text-3xl">{he.story.disagree}</h2>
              <p className="max-w-prose text-lg text-ink-2">
                {he.names.signal("bullish")}: <span className="font-mono text-ok">{counts.bullish}</span>,{" "}
                {he.names.signal("bearish")}: <span className="font-mono text-bad">{counts.bearish}</span>,{" "}
                {he.names.signal("neutral")}: <span className="font-mono">{counts.neutral}</span>. {he.story.disagreeNote}
              </p>
            </section>
          )}

          <section data-act={rows.length} aria-label={he.story.verdict} className="story-act story-peak flex min-h-[90vh] flex-col justify-center gap-8">
            <p className="text-sm text-muted">{he.story.verdict}</p>
            <p className={cn("text-7xl leading-none font-medium sm:text-9xl", ACTION_TONE[v.action ?? "HOLD"])}>
              {v.action ? <ActionWord action={v.action} englishClassName="font-mono text-2xl opacity-80 sm:text-4xl" /> : he.common.notAvailable}
            </p>
            <div className="grid max-w-xl gap-6 sm:grid-cols-[auto_1fr] sm:items-end">
              <dl className="flex gap-8">
                <div>
                  <dt className="text-xs text-muted">{he.common.score}</dt>
                  <dd className="font-mono text-2xl">
                    {v.weighted_score === null ? he.common.notAvailable : <Ltr>{formatScore(v.weighted_score)}</Ltr>}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted">
                    <Term name="confidence" />
                  </dt>
                  <dd className="font-mono text-2xl">
                    <Ltr>{formatConfidence(v.confidence)}</Ltr>
                  </dd>
                </div>
              </dl>
              {v.weighted_score !== null && <ScoreScale score={v.weighted_score} />}
            </div>
            <CallWithReasoning explanation={v.explanation} reasoning={v.reasoning} className="text-base" />
            {v.risk_override_applied && v.explanation?.code !== "risk_cap" && (
              <p className="max-w-prose text-sm text-bad">{he.recommendation.riskOverride}</p>
            )}
          </section>
        </div>

        {/* Without a stored score there is no total to show: a recomputed one would stand in for it */}
        {v.weighted_score !== null && <RunningScoreAside steps={steps} active={active ?? rows.length} />}
      </div>

      <footer className="space-y-4 border-t border-rule py-10">
        <div className="max-w-prose text-xs text-muted">
          <Disclaimer text={v.disclaimer} />
        </div>
        <Link
          href={`/symbols/${symbol}`}
          className="inline-flex gap-1 rounded-control border border-control bg-paper-2 px-4 py-2 text-sm hover:bg-paper-3"
        >
          {he.story.seeAll} <Ltr>{symbol}</Ltr>
        </Link>
      </footer>
    </article>
  )
}

type AnalystActProps = { row: AgentResult; index: number; total: number; step: RunningStep; showTotal: boolean }

function AnalystAct({ row, index, total, step, showTotal }: AnalystActProps) {
  const base = BaseAgentResultSchema.safeParse(row.result)
  const name = he.names.agent(row.agent_type)
  return (
    <section data-act={index - 1} aria-label={`${name}, ${he.story.analystOf(index, total)}`} className="story-act flex min-h-[80vh] flex-col justify-center gap-6">
      <p className="text-sm text-muted">
        {he.story.analystOf(index, total)}
      </p>
      <h2 className="text-3xl sm:text-4xl">{name}</h2>
      {base.success ? (
        <>
          <p className={cn("text-2xl", TONE[base.data.signal] ?? "text-muted")}>
            <span>{he.names.signal(base.data.signal)}</span>{" "}
            <span className="text-base text-muted">
              {he.panels.sure} <Ltr className="font-mono">{formatConfidence(base.data.confidence)}</Ltr>
            </span>
          </p>
          <ScoreLine step={step} showTotal={showTotal} />
          <div className="flex max-w-xl flex-col gap-4 rounded-card border border-rule bg-paper-2 p-5 empty:hidden">
            <AgentDetail agent={row.agent_type} result={row.result} />
          </div>
          {base.data.reasoning && <Original by="model" className="text-base">{base.data.reasoning}</Original>}
          {(base.data.data_gaps?.length ?? 0) > 0 && (
            <p className="text-sm text-muted">
              {he.story.without} {base.data.data_gaps!.map(he.names.dataGap).join(", ")}.
            </p>
          )}
        </>
      ) : (
        <p className="text-muted">{he.story.badShape}</p>
      )}
    </section>
  )
}

/** What this analyst did to the score, and where it stands after them. */
function ScoreLine({ step, showTotal }: { step: RunningStep; showTotal: boolean }) {
  if (step.contribution === null) return <p className="text-sm text-muted">{he.story.notCounted}</p>
  return (
    <p className="text-sm text-ink-2">
      {he.story.counts}{" "}
      <Ltr className={cn("rounded-chip px-1 font-mono", toneClasses(step.contribution))}>
        {formatScore(step.contribution)}
      </Ltr>
      {showTotal && (
        <>
          , {he.story.scoreNow} <Ltr className="font-mono text-ink">{formatScore(step.total)}</Ltr>
        </>
      )}
      .
    </p>
  )
}

/**
 * On wide screens: the score as it builds, beside the act being read. Only the number
 * and the marker change (no animation). Before the first act it is 0; at the verdict
 * and without JS, the full total.
 */
function RunningScoreAside({ steps, active }: { steps: RunningStep[]; active: number }) {
  const shown = Math.min(active, steps.length - 1)
  const total = shown < 0 ? 0 : steps[shown]!.total
  return (
    <aside aria-label={he.story.running} className="hidden lg:block">
      <div className="sticky top-20 mt-[15vh] space-y-4 rounded-card border border-rule bg-paper-2 p-4">
        <p className="text-sm text-muted">{he.story.running}</p>
        <p aria-live="polite" className="font-mono text-3xl">
          <Ltr>{formatScore(total)}</Ltr>
        </p>
        <ScoreScale score={total} label={he.story.running} />
        <ol className="space-y-1 text-sm">
          {steps.map((s, i) => (
            <li key={s.agent} className={cn("flex justify-between gap-2", i > shown ? "text-muted" : "text-ink-2")}>
              <span>{he.names.agent(s.agent)}</span>
              {i <= shown && (
                s.contribution === null ? (
                  <span className="text-muted">{he.story.notCountedShort}</span>
                ) : (
                  <span className={cn("rounded-chip px-1 font-mono", toneClasses(s.contribution))}>
                    <Ltr>{formatScore(s.contribution)}</Ltr>
                  </span>
                )
              )}
            </li>
          ))}
        </ol>
      </div>
    </aside>
  )
}

/**
 * Which act is in the middle of the screen: -1 the opening, 0..n-1 the analysts,
 * n the verdict. null until the observer reports (and without IntersectionObserver).
 */
function useActiveAct(ref: RefObject<HTMLElement | null>, count: number): number | null {
  const [active, setActive] = useState<number | null>(null)
  useEffect(() => {
    const root = ref.current
    if (!root || typeof IntersectionObserver === "undefined") return
    const observer = new IntersectionObserver(
      (entries) => {
        const hit = entries.find((e) => e.isIntersecting)
        if (hit) setActive(Number((hit.target as HTMLElement).dataset.act))
      },
      { rootMargin: "-45% 0px -45% 0px" },
    )
    root.querySelectorAll("[data-act]").forEach((el) => observer.observe(el))
    return () => observer.disconnect()
  }, [ref, count])
  return active
}
