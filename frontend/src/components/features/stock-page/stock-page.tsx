"use client"

import Link from "next/link"
import { Suspense, type ReactNode } from "react"

import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { RunPipelineButton } from "@/components/features/dashboard/run-pipeline-button"
import { BlockCard, type BlockContext } from "@/components/features/extended/block-card"
import { FilingNewsCard } from "@/components/features/stocks/filing-news-card"
import { PriceChart } from "@/components/features/stocks/price-chart"
import { English } from "@/components/ui/bidi"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api/client"
import { useStockLayout } from "@/lib/hooks/layout"
import {
  useAgentResults,
  useAgents,
  useExplanations,
  useInventory,
  useLatestLesson,
  useLessonsResult,
} from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"

import { arrange, asIs, lines, type Line } from "./arrange"
import { ArrangeList } from "./arrange-list"
import { useArranging } from "./arranging"
import { CallPanel, PANEL, StaleNotice } from "./call-panel"
import { QuestionSection, rowNames } from "./question-section"
import { StockHeader } from "./stock-header"
import { SentenceText } from "./tone-sentence"
import { ViewTabs } from "./view-tabs"

const TWO_COLUMNS = "grid items-start gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]"
const LINK = "inline-flex min-h-11 items-center text-sm underline decoration-control underline-offset-4 hover:text-accent"
// Full width under the question, with 44px for the controls inside a card (DESIGN 8)
const CARDS =
  "min-w-0 space-y-3 pt-3 lg:col-span-2 [&_button]:min-h-11 [&_[tabindex='0']]:min-h-11 [&_td_a]:inline-flex [&_td_a]:min-h-11 [&_td_a]:items-center"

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
  const lessons = useLessonsResult(symbol)
  const layout = useStockLayout()
  const inventory = useInventory(symbol)
  const blocks = inventory.data?.blocks ?? []
  const arranging = useArranging(layout.data, blocks)
  const { data, error, isPending } = explanations
  // Only a saved layout needs the inventory to be drawn; wait for it, so nothing jumps
  const saved = layout.data !== undefined && !layout.data.is_default
  const waiting = layout.isPending || (saved && inventory.isPending)

  const path = `/symbols/${encodeURIComponent(symbol)}`
  const actions = (story: boolean, more?: ReactNode) => (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <RunPipelineButton symbols={[symbol]} variant="outline" size="lg" />
      {story && (
        <Link href={`${path}/story`} className={LINK}>
          {he.symbol.story}
        </Link>
      )}
      {more}
    </div>
  )
  const frame = (children: ReactNode) => (
    <div ref={arranging.root} className="space-y-4 md:px-2">
      <StockHeader
        symbol={symbol}
        results={results.data}
        analysed={!isPending && !(error instanceof ApiError && error.status === 404)}
      />
      <ViewTabs symbol={symbol} current="regular" />
      {children}
    </div>
  )

  if (isPending || (data && waiting)) {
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
      </>,
    )
  }

  const fund = data.call.id === "call.fund"
  const rows = results.data ?? new Map()
  // A fund has no business of its own: the other six don't apply
  const questions = fund ? data.questions.filter((q) => q.id === "now") : data.questions

  const canArrange = layout.data !== undefined && inventory.data !== undefined
  const context: BlockContext = {
    symbol,
    state: results.data ? "ready" : results.isError ? "failed" : "loading",
    results: results.data,
    agents: agents.data,
    lessons: lessons.data,
  }
  const said = new Set(questions.flatMap((q) => q.sentences.map((s) => s.id)))
  const rowed = new Set(questions.flatMap((q) => rowNames(q.id, rows, results.data !== undefined, fund)))
  /** Listed, yet the page has nothing of it for this stock. Never claimed while unknown. */
  const drawsNothing = ({ block, kind }: Line) => {
    if (kind === "sentence") return !block.sentences.some((id) => said.has(id))
    if (block.id === "outcome_review.lessons") return lesson.data === null
    if (block.id === `${block.agent}.view`) return results.data !== undefined && !rowed.has(block.agent)
    return false
  }

  return frame(
    <>
      {actions(!fund, canArrange && arranging.buttons)}
      {arranging.extras}
      {layout.data === undefined && (
        <p data-layout-unknown tabIndex={-1} className="text-sm text-ink-2">
          {he.arrange.unknown}
        </p>
      )}
      {saved && !inventory.data && <p className="text-sm text-ink-2">{he.arrange.notApplied}</p>}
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
        {questions.map((question) => {
          const drawn = saved && inventory.data ? arrange(question, layout.data.blocks, blocks) : asIs(question)
          const title = he.stockPage.questions[question.id]
          return (
            <AgentErrorBoundary key={question.id} label={title}>
              <QuestionSection
                question={question}
                results={rows}
                resultsKnown={results.data !== undefined}
                agents={agents.data}
                lesson={lesson.data}
                fund={fund}
                drawn={drawn}
                cards={
                  drawn.cards.length > 0 ? (
                    <div className={CARDS}>
                      {drawn.cards.map((block) => (
                        <BlockCard key={block.id} block={block} context={context} />
                      ))}
                    </div>
                  ) : undefined
                }
                list={
                  arranging.on && canArrange ? (
                    <ArrangeList
                      question={title}
                      lines={lines(question.id, layout.data.blocks, blocks)}
                      drawsNothing={drawsNothing}
                      onPress={(line, act) => arranging.press(question.id, line, act)}
                    />
                  ) : undefined
                }
              />
            </AgentErrorBoundary>
          )
        })}
      </div>
      {!fund && (
        <AgentErrorBoundary label={he.symbol.filingNews}>
          <FilingNewsCard symbol={symbol} />
        </AgentErrorBoundary>
      )}
    </>,
  )
}
