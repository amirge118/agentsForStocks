"use client"

import { Empty, LoadError, Loading } from "@/components/features/common/query-states"
import Link from "next/link"
import { useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Ltr, OriginalMark } from "@/components/ui/bidi"
import { Button } from "@/components/ui/button"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import type { RunFilters } from "@/lib/api/repositories"
import { formatCost, formatDateTime, formatTokens } from "@/lib/format"
import { useRuns } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import { clean } from "@/lib/text"
import type { RunStatus } from "@/types/api"

const STATUS_VARIANT: Record<RunStatus, "gain" | "loss" | "outline"> = {
  completed: "gain",
  failed: "loss",
  skipped: "outline",
  reused: "outline",
}

/** Skipped runs did no work, and a daily run that finds everything done writes 14 per symbol. */
const VIEWS = [
  { label: he.runs.views.ran, filters: { hideSkipped: true } },
  { label: he.runs.views.failed, filters: { status: "failed" } },
  { label: he.runs.views.reused, filters: { status: "reused" } },
  { label: he.runs.views.skipped, filters: { status: "skipped" } },
  { label: he.runs.views.all, filters: {} },
] as const satisfies readonly { label: string; filters: RunFilters }[]

export function AgentRunsTable({ filters = {} }: { filters?: RunFilters }) {
  const [view, setView] = useState<(typeof VIEWS)[number]>(VIEWS[0])

  return (
    <>
      <div role="group" aria-label={he.runs.which} className="flex flex-wrap gap-1 border-b border-rule px-4 py-2">
        {VIEWS.map((option) => (
          <Button
            key={option.label}
            variant={option === view ? "outline" : "ghost"}
            size="sm"
            aria-pressed={option === view}
            onClick={() => setView(option)}
          >
            {option.label}
          </Button>
        ))}
      </div>
      <RunRows filters={{ ...filters, ...view.filters }} />
    </>
  )
}

function RunRows({ filters }: { filters: RunFilters }) {
  const { data, isPending, isError, error } = useRuns(filters)

  if (isPending) {
    return <Loading label={he.runs.loading} />
  }
  if (isError) {
    return <LoadError what={he.runs.what} error={error} />
  }
  if (data.length === 0) {
    return <Empty>{he.runs.empty}</Empty>
  }

  return (
    <Table aria-label={he.runs.table}>
      <TableHeader>
        <TableRow>
          <TableHead>{he.runs.started}</TableHead>
          <TableHead>{he.common.symbol}</TableHead>
          <TableHead>{he.common.agent}</TableHead>
          <TableHead>{he.runs.status}</TableHead>
          <TableHead className="hidden text-end md:table-cell">{he.runs.tokens}</TableHead>
          <TableHead className="hidden text-end md:table-cell">{he.common.cost}</TableHead>
          <TableHead className="hidden md:table-cell">
            {he.runs.error} <OriginalMark />
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {data.map((run) => (
          <TableRow key={run.run_id}>
            <TableCell className="text-muted">
              <Ltr>{formatDateTime(run.started_at)}</Ltr>
            </TableCell>
            <TableCell className="font-mono">
              <Ltr>{run.symbol}</Ltr>
            </TableCell>
            <TableCell>{he.names.agent(run.agent_type)}</TableCell>
            <TableCell>
              <Badge variant={STATUS_VARIANT[run.status]}>{he.names.runStatus(run.status)}</Badge>
              {run.llm_fallbacks > 0 && (
                <Badge variant="outline" className="ms-2" title={he.runs.fallbackHint}>
                  {he.runs.fallback}
                </Badge>
              )}
              {run.llm_reused > 0 && (
                <Badge
                  variant="outline"
                  className="ms-2"
                  title={he.runs.reusedHint}
                >
                  {he.runs.reusedBadge}
                </Badge>
              )}
            </TableCell>
            <TableCell className="hidden text-end font-mono tabular-nums md:table-cell">
              {run.llm_calls > 0 ? (
                <Link href={`/runs/${encodeURIComponent(run.run_id)}`} className="hover:text-ink hover:underline">
                  <Ltr>
                    {formatTokens(run.input_tokens)} / {formatTokens(run.output_tokens)}
                  </Ltr>
                </Link>
              ) : (
                <span className="font-sans text-muted">
                  {run.status === "reused" || run.llm_reused > 0 ? he.runs.reused : he.common.none}
                </span>
              )}
            </TableCell>
            <TableCell className="hidden text-end font-mono tabular-nums md:table-cell">
              {run.llm_calls > 0 ? <Ltr>{formatCost(run.cost_usd)}</Ltr> : ""}
            </TableCell>
            <TableCell className="hidden max-w-md text-bad md:table-cell">
              <div lang="en" dir="ltr" className="truncate text-end">
                {run.error && clean(run.error)}
              </div>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
