"use client"

import Link from "next/link"
import { Suspense, type ReactNode } from "react"

import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { RunPipelineButton } from "@/components/features/dashboard/run-pipeline-button"
import { FilingNewsCard } from "@/components/features/stocks/filing-news-card"
import { PriceChart } from "@/components/features/stocks/price-chart"
import { English } from "@/components/ui/bidi"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api/client"
import { useAgentResults, useAgents, useExplanations, useLatestLesson } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"

import { CallPanel, PANEL, StaleNotice } from "./call-panel"
import { QuestionSection } from "./question-section"
import { StockHeader } from "./stock-header"
import { SentenceText } from "./tone-sentence"

const TWO_COLUMNS = "grid items-start gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]"
const LINK = "inline-flex min-h-11 items-center text-sm underline decoration-control underline-offset-4 hover:text-accent"

function Chart({ symbol }: { symbol: string }) {
  return (
    <div className={PANEL}>
      <AgentErrorBoundary label={he.symbol.priceChart}>
        <Suspense>
          <PriceChart symbol={symbol} />
        </Suspense>
      </AgentErrorBoundary>
    </div>
  )
}

/** The regular stock page (docs/DESIGN.md section 2): the call, the chart, seven questions. */
export function StockPage({ symbol }: { symbol: string }) {
  const explanations = useExplanations(symbol)
  const results = useAgentResults(symbol)
  const agents = useAgents()
  const lesson = useLatestLesson(symbol)
  const { data, error, isPending } = explanations

  const path = `/symbols/${encodeURIComponent(symbol)}`
  const details = (
    <Link href={`${path}/details`} className={LINK}>
      {he.stockPage.details}
    </Link>
  )
  const actions = (story: boolean) => (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <RunPipelineButton symbols={[symbol]} variant="outline" size="lg" />
      {story && (
        <Link href={`${path}/story`} className={LINK}>
          {he.symbol.story}
        </Link>
      )}
      {details}
    </div>
  )
  const frame = (children: ReactNode) => (
    <div className="space-y-4 md:px-2">
      <StockHeader
        symbol={symbol}
        results={results.data}
        analysed={!isPending && !(error instanceof ApiError && error.status === 404)}
      />
      {children}
    </div>
  )

  if (isPending) {
    return frame(
      <div role="status" aria-label={he.stockPage.loading} aria-busy="true" className="space-y-6">
        <div className={TWO_COLUMNS}>
          <Skeleton className="h-96 rounded-card" />
          <Skeleton className="h-96 rounded-card" />
        </div>
        {Array.from({ length: 3 }, (_, i) => (
          <Skeleton key={i} className="h-28 w-full" />
        ))}
      </div>,
    )
  }

  // A refetch that fails keeps what is on screen
  if (!data) {
    if (error instanceof ApiError && error.status === 404) {
      return frame(
        <div className={TWO_COLUMNS}>
          <section className={`${PANEL} space-y-3`}>
            <h2 className="text-xl">{he.stockPage.noAnalysis}</h2>
            <p className="text-ink-2">{he.stockPage.noAnalysisDetail}</p>
            <div className="flex flex-wrap items-center gap-4">
              <RunPipelineButton symbols={[symbol]} size="lg" />
              {details}
            </div>
          </section>
          <Chart symbol={symbol} />
        </div>,
      )
    }
    return frame(
      <>
        <div role="alert" className={`${PANEL} space-y-3`}>
          <h2 className="text-xl">{he.stockPage.loadFailed}</h2>
          <p className="text-sm text-ink-2">
            {he.common.loadError(he.stockPage.what)}: <English>{error?.message}</English>
          </p>
          <Button variant="outline" size="lg" onClick={() => void explanations.refetch()}>
            {he.common.retry}
          </Button>
        </div>
        {details}
      </>,
    )
  }

  const fund = data.call.id === "call.fund"
  const rows = results.data ?? new Map()
  // A fund has no business of its own: the other six don't apply
  const questions = fund ? data.questions.filter((q) => q.id === "now") : data.questions

  return frame(
    <>
      {actions(!fund)}
      {results.isError && (
        <div role="alert" className="flex flex-wrap items-center gap-3 text-sm">
          <span className="text-bad">
            {he.common.loadError(he.panels.what)}: <English>{results.error.message}</English>
          </span>
          <Button variant="outline" size="lg" onClick={() => void results.refetch()}>
            {he.common.retry}
          </Button>
        </div>
      )}
      <div className={TWO_COLUMNS}>
        {fund ? (
          <section aria-label={he.stockPage.fundCall} className={`${PANEL} space-y-4`}>
            <StaleNotice runDate={data.run_date} />
            <p className="text-ink-2">
              <SentenceText sentence={data.call} />
            </p>
            <p className="text-xs text-muted">{data.disclaimer}</p>
          </section>
        ) : (
          <AgentErrorBoundary label={he.symbol.recommendation}>
            <CallPanel symbol={symbol} explanations={data} />
          </AgentErrorBoundary>
        )}
        <Chart symbol={symbol} />
      </div>
      <div className="pt-4">
        {questions.map((question) => (
          <AgentErrorBoundary key={question.id} label={he.stockPage.questions[question.id]}>
            <QuestionSection
              question={question}
              results={rows}
              resultsKnown={results.data !== undefined}
              agents={agents.data}
              lesson={lesson.data}
              fund={fund}
            />
          </AgentErrorBoundary>
        ))}
      </div>
      {!fund && (
        <AgentErrorBoundary label={he.symbol.filingNews}>
          <FilingNewsCard symbol={symbol} />
        </AgentErrorBoundary>
      )}
    </>,
  )
}
