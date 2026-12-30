"use client"

/**
 * One inventory block, self-contained and keyed by its id, so it can be drawn on any
 * page (T-43). An agent's own view is a block too, and carries what belongs to the
 * agent: weight, reasoning, data gaps and rule violations.
 */
import { useId, type ReactNode } from "react"

import { AgentDescription } from "@/components/features/agents/agent-description"
import { ComplianceNotice } from "@/components/features/stocks/compliance-notice"
import { ReviewMarker } from "@/components/features/stocks/review-marker"
import { SignalText } from "@/components/features/stocks/signal-text"
import { Icon } from "@/components/features/stock-page/icons"
import { WeightText, weightOf } from "@/components/features/stock-page/agent-disclosure"
import { Skeleton } from "@/components/ui/skeleton"
import { Ltr, Original, OriginalMark, Term } from "@/components/ui/bidi"
import { formatConfidence, formatDate, formatScore } from "@/lib/format"
import { BLOCK_MEANINGS } from "@/lib/i18n/blocks"
import { he } from "@/lib/i18n/he"
import { clean } from "@/lib/text"
import { cn } from "@/lib/utils"
import { valuationFit } from "@/lib/valuation"
import {
  BaseAgentResultSchema,
  ComplianceSchema,
  ContributionSchema,
  ValuationResultSchema,
  type AgentInfo,
  type AgentResult,
  type InventoryBlock,
} from "@/types/api"

import { BLOCK_FIGURES, FiguresMark } from "./block-figures"
import { Later } from "./evidence/stored"
import { StatusTag } from "./status-tag"

export interface BlockContext {
  symbol: string
  /** Whether the stored rows are on hand, on their way or lost: a card never guesses */
  state: "loading" | "failed" | "ready"
  /** The newest stored row of each agent; undefined while loading or after a failure */
  results: Map<string, AgentResult> | undefined
  agents: AgentInfo[] | undefined
  /** outcome_review's newest row that holds a lesson */
  lessons: AgentResult | null | undefined
}

export const isView = (block: InventoryBlock) => block.id === `${block.agent}.view`

export const hasData = (block: InventoryBlock) => block.status === "shown" || block.status === "stored_not_shown"

/** Whether the card takes the whole row of the two-column grid on its own account. */
export const isWide = (block: InventoryBlock) => hasData(block) && BLOCK_FIGURES[block.id]?.wide === true

export function BlockCard({
  block,
  context,
  fullRow = false,
  action,
}: {
  block: InventoryBlock
  context: BlockContext
  fullRow?: boolean
  /** The extended page's add or remove button, at the foot; the card names itself by `heading` */
  action?: ReactNode
}) {
  const heading = useId()
  const stored = hasData(block)
  const row =
    block.id === "outcome_review.lessons" ? (context.lessons ?? undefined) : context.results?.get(block.agent)
  const meaning = BLOCK_MEANINGS[block.id]
  return (
    <article
      aria-labelledby={heading}
      data-block={block.id}
      className={cn(
        "flex min-w-0 flex-col gap-3 rounded-card border p-4",
        stored ? "border-rule bg-paper-2" : "border-dashed border-rule-2",
        fullRow && "lg:col-span-2",
      )}
    >
      <header className="flex flex-wrap items-start justify-between gap-2">
        {/* Focusable: where focus goes when the card's button goes */}
        <h3 id={heading} tabIndex={action === undefined ? undefined : -1} className="min-w-0 text-base font-semibold">
          {block.title}
        </h3>
        <StatusTag status={block.status} />
      </header>
      {block.status === "missing" ? (
        <>
          <p className="text-sm text-ink-2">{block.reason_text ?? he.common.notAvailable}</p>
          {block.reason === "not_run_since_added" && <Later />}
        </>
      ) : (
        meaning && <p className="max-w-[64ch] text-sm text-ink-2">{meaning}</p>
      )}
      {stored && <Stored block={block} row={row} context={context} />}
      <Meta block={block} />
      {action}
    </article>
  )
}

/** What the card shows of a stored item: one of the figures, the agent's view, or why neither. */
function Stored({ block, row, context }: { block: InventoryBlock; row?: AgentResult; context: BlockContext }) {
  if (context.state === "loading") {
    return (
      <div aria-busy="true">
        <Skeleton className="h-16 w-full" />
        <span className="sr-only">{he.extended.blockLoading}</span>
      </div>
    )
  }
  if (context.state === "failed") return <p className="text-sm text-ink-2">{he.extended.blockFailed}</p>
  if (!row) return <p className="text-sm text-ink-2">{he.extended.noRow}</p>
  if (isView(block)) return <AgentView block={block} row={row} context={context} />
  return <BlockValue block={block} row={row} symbol={context.symbol} />
}

function BlockValue({ block, row, symbol }: { block: InventoryBlock; row: AgentResult; symbol: string }) {
  const entry = BLOCK_FIGURES[block.id]
  if (!entry) return <p className="text-sm text-ink-2">{he.common.notAvailable}</p>
  return (
    <div className="space-y-1">
      <FiguresMark id={block.id} />
      {entry.draw({ result: row.result, symbol, title: block.title })}
    </div>
  )
}

/**
 * Who and when. Not the agent's signal: beside a figure it reads as a verdict on that figure
 * ("the company's name, positive"), so it stays on the agent's view.
 */
function Meta({ block }: { block: InventoryBlock }) {
  return (
    // Pinned to the foot, so cards that share a row's height line up
    <p className="mt-auto flex flex-wrap items-baseline gap-x-3 text-xs text-muted">
      <span className="text-ink-2">{he.names.agent(block.agent)}</span>
      {block.data_date ? (
        <span className="whitespace-nowrap">
          {he.extended.dataDate}: <Ltr className="font-mono">{formatDate(block.data_date)}</Ltr>
        </span>
      ) : (
        <span>{he.extended.noDate}</span>
      )}
    </p>
  )
}

function AgentView({ block, row, context }: { block: InventoryBlock; row: AgentResult; context: BlockContext }) {
  const parsed = BaseAgentResultSchema.safeParse(row.result)
  if (!parsed.success) return <p className="text-sm text-ink-2">{he.extended.badShape}</p>
  const result = parsed.data
  const info = context.agents?.find((a) => a.name === block.agent)
  const compliance = ComplianceSchema.safeParse(row.result.compliance)
  const notes: [string, ReactNode][] = []
  if (result.reused_from) {
    notes.push([
      he.panels.carried,
      <>
        {he.panels.carriedFrom} <Ltr>{formatDate(result.reused_from)}</Ltr>. {he.panels.carriedWhen}
      </>,
    ])
  }
  if (result.data_gaps?.length) notes.push([he.panels.missingData, clean(he.names.dataGaps(result.data_gaps))])
  return (
    <div className="space-y-3">
      <AgentDescription agent={block.agent} english={info?.description} className="text-sm text-muted" />
      <p className="flex flex-wrap items-baseline gap-x-4 gap-y-1 text-sm">
        <SignalText signal={result.signal} />
        <span>
          <Term name="confidence" /> <Ltr className="font-mono">{formatConfidence(result.confidence)}</Ltr>
        </span>
        <WeightText name={block.agent} weight={weightOf(context.agents, block.agent)} />
        <ScorePart agent={block.agent} results={context.results} />
        <ReviewMarker reasons={result.needs_review} />
      </p>
      {block.agent === "valuation" && <FitNote result={row.result} />}
      {notes.length > 0 && (
        <dl className="space-y-1 text-sm">
          {notes.map(([label, text]) => (
            <div key={label}>
              <dt className="inline text-muted">{label}: </dt>
              <dd className="inline wrap-anywhere text-ink-2">{text}</dd>
            </div>
          ))}
        </dl>
      )}
      <Reasons title={he.panels.check} list={result.needs_review} />
      <Reasons title={he.extended.violations(result.contract_violations?.length ?? 0)} list={result.contract_violations} />
      <details className="group">
        <summary className="flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 text-sm text-ink-2 underline decoration-control underline-offset-4 hover:text-ink [&::-webkit-details-marker]:hidden">
          {he.extended.reasoning}
          <Icon name="chevron" className="group-open:rotate-180" />
        </summary>
        <div className="space-y-2">
          <Original by="model">{result.reasoning}</Original>
          {compliance.success && typeof row.result.disclaimer === "string" && (
            <ComplianceNotice compliance={compliance.data} disclaimer={row.result.disclaimer} />
          )}
        </div>
      </details>
    </div>
  )
}

/** The model's own words about a problem, as it wrote them. */
function Reasons({ title, list }: { title: string; list?: string[] }) {
  if (!list?.length) return null
  return (
    <div className="space-y-1 text-sm">
      <p>
        {title} <OriginalMark />
      </p>
      <ul lang="en" dir="ltr" className="w-fit max-w-full list-disc ps-5 wrap-anywhere text-ink-2">
        {list.map((reason, i) => (
          <li key={i}>{clean(reason)}</li>
        ))}
      </ul>
    </div>
  )
}

/** A stored signal can be older than the fit rules, so the card says the model doesn't fit. */
function FitNote({ result }: { result: AgentResult["result"] }) {
  const parsed = ValuationResultSchema.safeParse(result)
  if (!parsed.success) return null
  const fit = valuationFit(parsed.data)
  if (fit === "fits") return null
  const text = { unfit: he.detail.unfit, "weak-fit": he.detail.weakFit, "no-value": he.detail.noValue }[fit]
  return <p className="text-sm text-ink-2">{text}</p>
}

/** What this analyst added to the score, from the recommendation's own breakdown. */
function ScorePart({ agent, results }: { agent: string; results: BlockContext["results"] }) {
  const breakdown = results?.get("recommendation")?.result.agent_breakdown
  const part = (Array.isArray(breakdown) ? breakdown : [])
    .map((c) => ContributionSchema.safeParse(c))
    .find((c) => c.success && c.data.agent === agent && c.data.weight > 0)
  if (!part?.success) return null
  return (
    <span className="text-muted">
      {he.panels.added} <Ltr className="font-mono">{formatScore(part.data.contribution)}</Ltr>
    </span>
  )
}
