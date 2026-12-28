"use client"

import { Empty, LoadError, Loading } from "@/components/features/common/query-states"
import { useState } from "react"

import { English, Ltr } from "@/components/ui/bidi"
import { Button } from "@/components/ui/button"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { formatCost, formatDate, formatTokens } from "@/lib/format"
import { useLLMUsage } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import type { UsageGroup } from "@/types/api"

const GROUPS: UsageGroup[] = ["agent", "model", "provider", "day", "prompt_version"]
const PERIODS = [1, 7, 30] as const

/** Token and cost totals from the LLM ledger, grouped by agent / model / provider / day / prompt. */
export function UsageTable() {
  const [groupBy, setGroupBy] = useState<UsageGroup>("agent")
  const [days, setDays] = useState<number>(7)
  const { data, isPending, isError, error } = useLLMUsage(days, groupBy)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 px-6" role="toolbar" aria-label={he.usage.filters}>
        {GROUPS.map((g) => (
          <Button
            key={g}
            size="sm"
            variant={g === groupBy ? "default" : "outline"}
            aria-pressed={g === groupBy}
            onClick={() => setGroupBy(g)}
          >
            {he.usage.groups[g]}
          </Button>
        ))}
        <span className="mx-2 h-5 w-px bg-rule" aria-hidden />
        {PERIODS.map((d) => (
          <Button
            key={d}
            size="sm"
            variant={d === days ? "default" : "outline"}
            aria-pressed={d === days}
            onClick={() => setDays(d)}
          >
            {he.usage.periods[d]}
          </Button>
        ))}
      </div>
      {isPending ? (
        <Loading label={he.usage.loading} />
      ) : isError ? (
        <LoadError what={he.usage.what} error={error} />
      ) : data.rows.length === 0 ? (
        <Empty>{he.usage.empty}</Empty>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-4 px-6 md:grid-cols-4" aria-label={he.usage.totals}>
            <Stat label={he.usage.calls} value={formatTokens(data.total_calls)} />
            <Stat label={he.usage.inputTokens} value={formatTokens(data.total_input_tokens)} />
            <Stat label={he.usage.outputTokens} value={formatTokens(data.total_output_tokens)} />
            <Stat label={he.common.cost} value={formatCost(data.total_cost_usd)} />
          </dl>
          <Table aria-label={he.usage.table}>
            <TableHeader>
              <TableRow>
                <TableHead>{he.usage.groups[groupBy]}</TableHead>
                <TableHead className="text-end">{he.usage.calls}</TableHead>
                <TableHead className="text-end">{he.usage.errors}</TableHead>
                <TableHead className="text-end">{he.llm.input}</TableHead>
                <TableHead className="text-end">{he.llm.output}</TableHead>
                <TableHead className="hidden text-end md:table-cell">{he.llm.cacheRead}</TableHead>
                <TableHead className="text-end">{he.common.cost}</TableHead>
                <TableHead className="hidden text-end md:table-cell">{he.usage.avgLatency}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody className="tabular-nums">
              {data.rows.map((row) => (
                <TableRow key={row.key}>
                  <TableCell className="font-mono">
                    <RowKey value={row.key} group={groupBy} />
                  </TableCell>
                  <TableCell className="text-end">{row.calls}</TableCell>
                  <TableCell className={row.errors ? "text-end text-bad" : "text-end"}>
                    {row.errors}
                  </TableCell>
                  <TableCell className="text-end font-mono"><Ltr>{formatTokens(row.input_tokens)}</Ltr></TableCell>
                  <TableCell className="text-end font-mono"><Ltr>{formatTokens(row.output_tokens)}</Ltr></TableCell>
                  <TableCell className="hidden text-end font-mono md:table-cell">
                    <Ltr>{formatTokens(row.cache_read_tokens)}</Ltr>
                  </TableCell>
                  <TableCell className="text-end font-mono"><Ltr>{formatCost(row.cost_usd)}</Ltr></TableCell>
                  <TableCell className="hidden text-end md:table-cell">
                    <Ltr>{Math.round(row.avg_latency_ms)} ms</Ltr>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </>
      )}
    </div>
  )
}

/** What a row is grouped by: an agent in Hebrew, a day as a date, any other id as it is. */
function RowKey({ value, group }: { value: string; group: UsageGroup }) {
  if (group === "agent") return <span className="font-sans">{he.names.agent(value)}</span>
  if (group === "day" && /^\d{4}-\d{2}-\d{2}/.test(value)) return <Ltr>{formatDate(value)}</Ltr>
  return <English>{value.replaceAll("_", " ")}</English>
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-card border border-rule bg-paper-2 p-4">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-mono text-lg tabular-nums">
        <Ltr>{value}</Ltr>
      </dd>
    </div>
  )
}
