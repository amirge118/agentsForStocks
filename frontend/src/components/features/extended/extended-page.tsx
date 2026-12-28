"use client"

import Link from "next/link"
import { useState, type ReactNode } from "react"

import { AgentErrorBoundary } from "@/components/features/agents/agent-error-boundary"
import { AgentRunsTable } from "@/components/features/agents/agent-runs-table"
import { RunPipelineButton } from "@/components/features/dashboard/run-pipeline-button"
import { StaleNotice } from "@/components/features/stock-page/call-panel"
import { Icon } from "@/components/features/stock-page/icons"
import { StockHeader } from "@/components/features/stock-page/stock-header"
import { ViewTabs } from "@/components/features/stock-page/view-tabs"
import { ScoreHistoryChart } from "@/components/features/stocks/score-history-chart"
import { TrackRecordCard } from "@/components/features/stocks/track-record-card"
import { English } from "@/components/ui/bidi"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api/client"
import { useAgentResults, useAgents, useInventory, useLessonsResult } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"
import type { InventoryBlock, Question } from "@/types/api"

import { BlockCard, hasData, isView, type BlockContext } from "./block-card"
import { STATUS_LOOK, STATUSES, type Status } from "./status-tag"

const QUESTIONS = Object.keys(he.stockPage.questions) as Question["id"][]
const LINK = "inline-flex min-h-11 items-center text-sm underline decoration-control underline-offset-4 hover:text-accent"
const SUMMARY =
  "flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 text-sm text-ink-2 underline decoration-control underline-offset-4 hover:text-ink [&::-webkit-details-marker]:hidden"

/** Everything the system knows about a stock, block by block (docs/DESIGN.md 3.1, T-41). */
export function ExtendedPage({ symbol }: { symbol: string }) {
  const inventory = useInventory(symbol)
  const results = useAgentResults(symbol)
  const agents = useAgents()
  const lessons = useLessonsResult(symbol)
  const [filter, setFilter] = useState<Status | null>(null)
  const { data, error, isPending } = inventory
  const path = `/symbols/${encodeURIComponent(symbol)}`
  const never = error instanceof ApiError && error.status === 404
  const back = (
    <Link href={path} className={LINK}>
      {he.stockPage.backToStock}
    </Link>
  )

  const frame = (children: ReactNode) => (
    // 44px for every control here, including the shared ones drawn smaller elsewhere (DESIGN 8)
    <div className="space-y-4 md:px-2 [&_button]:min-h-11 [&_[tabindex='0']]:min-h-11 [&_td_a]:inline-flex [&_td_a]:min-h-11 [&_td_a]:items-center">
      <StockHeader symbol={symbol} results={results.data} analysed={!isPending && !never} />
      <ViewTabs symbol={symbol} current="extended" />
      {children}
    </div>
  )

  if (isPending) {
    return frame(
      <div role="status" aria-label={he.extended.loading} aria-busy="true" className="space-y-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-32 w-full rounded-card" />
        ))}
      </div>,
    )
  }

  // A refetch that fails keeps what is on screen
  if (!data) {
    if (never) {
      return frame(
        <section className="space-y-3 rounded-card border border-rule bg-paper-2 p-5">
          <h2 className="text-xl">{he.stockPage.noAnalysis}</h2>
          <p className="text-ink-2">{he.extended.noAnalysisDetail}</p>
          <div className="flex flex-wrap items-center gap-4">
            <RunPipelineButton symbols={[symbol]} size="lg" />
            {back}
          </div>
        </section>,
      )
    }
    return frame(
      <div role="alert" className="space-y-3 rounded-card border border-rule bg-paper-2 p-5">
        <h2 className="text-xl">{he.extended.loadFailed}</h2>
        <p className="text-sm text-ink-2">
          {he.common.loadError(he.extended.what)}: <English>{error?.message}</English>
        </p>
        <div className="flex flex-wrap items-center gap-4">
          <Button variant="outline" size="lg" onClick={() => void inventory.refetch()}>
            {he.common.retry}
          </Button>
          {back}
        </div>
      </div>,
    )
  }

  const context: BlockContext = { symbol, results: results.data, agents: agents.data, lessons: lessons.data }
  const shown = filter ? data.blocks.filter((b) => b.status === filter) : data.blocks

  return frame(
    <>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <RunPipelineButton symbols={[symbol]} variant="outline" size="lg" />
        <Link href={`${path}/story`} className={LINK}>
          {he.symbol.story}
        </Link>
        {back}
      </div>
      <StaleNotice runDate={data.run_date} />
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
      <StatusFilter blocks={data.blocks} active={filter} onChange={setFilter} />
      <p role="status" className="text-sm text-ink-2">
        {he.extended.showing(shown.length, data.blocks.length, filter ? he.extended.status[filter] : undefined)}
      </p>
      <nav aria-label={he.extended.jump}>
        <ul className="flex flex-wrap gap-x-5">
          {QUESTIONS.map((id) => (
            <li key={id}>
              <a href={`#question-${id}`} className={LINK}>
                {he.stockPage.questions[id]}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      {QUESTIONS.map((id) => (
        <AgentErrorBoundary key={id} label={he.stockPage.questions[id]}>
          <QuestionBlocks
            id={id}
            blocks={shown.filter((b) => b.question === id)}
            filter={filter}
            context={context}
          />
        </AgentErrorBoundary>
      ))}
      <section aria-labelledby="history" className="space-y-4 border-t border-rule pt-6">
        <h2 id="history" className="text-xl">
          {he.extended.history}
        </h2>
        <Card>
          <CardContent className="p-6">
            <AgentErrorBoundary label={he.symbol.scoreHistory}>
              <ScoreHistoryChart symbol={symbol} />
            </AgentErrorBoundary>
          </CardContent>
        </Card>
        <AgentErrorBoundary label={he.symbol.trackRecord}>
          <TrackRecordCard symbol={symbol} />
        </AgentErrorBoundary>
        <details className="group">
          <summary className={SUMMARY}>
            {he.symbol.recentRuns}
            <Icon name="chevron" className="group-open:rotate-180" />
          </summary>
          <Card>
            <CardContent className="p-0">
              <AgentErrorBoundary label={he.symbol.runs}>
                <AgentRunsTable filters={{ symbol, limit: 50 }} />
              </AgentErrorBoundary>
            </CardContent>
          </Card>
        </details>
      </section>
    </>,
  )
}

/** Four toggles with their counts: pressing the active one again clears the filter. */
function StatusFilter({
  blocks,
  active,
  onChange,
}: {
  blocks: InventoryBlock[]
  active: Status | null
  onChange: (status: Status | null) => void
}) {
  return (
    <div role="group" aria-label={he.extended.filter} className="grid grid-cols-2 gap-2 lg:grid-cols-4">
      {STATUSES.map((status) => (
        <button
          key={status}
          type="button"
          aria-pressed={active === status}
          onClick={() => onChange(active === status ? null : status)}
          className={cn(
            "min-h-11 rounded-control border p-3 text-start transition-colors duration-[var(--dur-micro)] hover:bg-paper-3",
            active === status ? "border-accent bg-accent-soft hover:bg-accent-soft" : "border-control bg-paper-2",
          )}
        >
          <span className="flex items-baseline justify-between gap-2">
            <span className={cn("rounded-chip border px-2 text-sm", STATUS_LOOK[status], active === status && "font-semibold")}>
              {he.extended.status[status]}
            </span>
            <bdi dir="ltr" className="font-mono text-xl">
              {blocks.filter((b) => b.status === status).length}
            </bdi>
          </span>
          <span className="mt-1 block text-xs text-ink-2">{he.extended.statusMeaning[status]}</span>
        </button>
      ))}
    </div>
  )
}

/** One question: the data first, then who said what, and what is absent closed below. */
function QuestionBlocks({
  id,
  blocks,
  filter,
  context,
}: {
  id: Question["id"]
  blocks: InventoryBlock[]
  filter: Status | null
  context: BlockContext
}) {
  const data = blocks.filter((b) => hasData(b) && !isView(b))
  const views = blocks.filter((b) => hasData(b) && isView(b))
  const without = blocks.filter((b) => !hasData(b))
  // A question with nothing to show for one reason says it without being opened
  const reasons = new Set(without.map((b) => b.reason_text))
  const why = data.length === 0 && views.length === 0 && reasons.size === 1 ? [...reasons][0] : null
  const grid = (list: InventoryBlock[]) => (
    <div className="grid items-start gap-3 lg:grid-cols-2">
      {list.map((block) => (
        <BlockCard key={block.id} block={block} context={context} />
      ))}
    </div>
  )
  return (
    <section aria-labelledby={`question-${id}`} className="space-y-4 border-t border-rule pt-6">
      <h2 id={`question-${id}`} className="scroll-mt-4 text-xl">
        {he.stockPage.questions[id]}
      </h2>
      {blocks.length === 0 && <p className="text-sm text-muted">{he.extended.noneHere}</p>}
      {data.length > 0 && grid(data)}
      {views.length > 0 && (
        <>
          <p className="text-sm font-semibold text-ink-2">{he.extended.agentViews}</p>
          {grid(views)}
        </>
      )}
      {why && <p className="text-sm text-ink-2">{why}</p>}
      {without.length > 0 && (
        // Open when the reader asked for exactly these
        <details key={filter ?? "all"} open={filter !== null} className="group">
          <summary className={SUMMARY}>
            {he.extended.without} <bdi dir="ltr" className="font-mono">({without.length})</bdi>
            <Icon name="chevron" className="group-open:rotate-180" />
          </summary>
          <div className="pt-2">{grid(without)}</div>
        </details>
      )}
    </section>
  )
}
