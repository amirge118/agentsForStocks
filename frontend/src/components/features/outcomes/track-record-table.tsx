"use client"

import { useState } from "react"

import { Empty, LoadError, Loading } from "@/components/features/common/query-states"
import { HorizonPicker } from "@/components/features/outcomes/horizon-picker"
import { Ltr, Term } from "@/components/ui/bidi"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import {
  formatCalls,
  formatDailyRows,
  formatHitRate,
  formatReturn,
  formatTooFew,
} from "@/lib/format"
import { useTrackRecord } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"
import type { AgentTrackRecord, Horizon, TrackGroup, TrackStats } from "@/types/api"

const SIGNALS = ["bullish", "neutral", "bearish"] as const
const BUCKETS = ["0-40", "40-60", "60-80", "80-100"] as const

/** Every agent's settled calls: how often each was right and what following it earned. */
export function TrackRecordTable() {
  const [horizon, setHorizon] = useState<Horizon>(20)
  const { data, isPending, isError, error } = useTrackRecord(horizon)

  return (
    <div className="space-y-4">
      <div className="px-6">
        <HorizonPicker value={horizon} onChange={setHorizon} />
      </div>
      {isPending ? (
        <Loading label={he.outcomes.loading} />
      ) : isError ? (
        <LoadError what={he.outcomes.what} error={error} />
      ) : data.agents.length === 0 ? (
        <Empty>
          {he.outcomes.emptyAll(data.pending)}
        </Empty>
      ) : (
        <>
          <dl className="grid grid-cols-3 gap-4 px-6" aria-label={he.outcomes.summary}>
            <Stat label={he.outcomes.settled} value={data.settled} />
            <Stat label={he.outcomes.pending} value={data.pending} />
            <Stat label={he.outcomes.noPrices} value={data.unavailable} />
          </dl>
          <Table aria-label={he.outcomes.table}>
            <TableHeader>
              <TableRow>
                <TableHead>{he.common.agent}</TableHead>
                <TableHead className="text-end">{he.outcomes.right}</TableHead>
                <TableHead className="text-end">
                  <Term name="alpha" /> {he.outcomes.captured}
                </TableHead>
                {SIGNALS.map((s) => (
                  <TableHead key={s} className="hidden text-end md:table-cell">
                    {he.names.signal(s)}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody className="tabular-nums">
              {data.agents.map((a) => (
                <TableRow key={a.agent}>
                  <TableCell>{he.names.agent(a.agent)}</TableCell>
                  <OverallCells stats={a.overall} />
                  {SIGNALS.map((s) => (
                    <TableCell key={s} className="hidden text-end md:table-cell">
                      <GroupCell group={a.by_signal.find((g) => g.key === s)} />
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <Calibration agents={data.agents} />
        </>
      )}
    </div>
  )
}

/** Right and alpha captured, or one sentence over both when there are too few calls. */
function OverallCells({ stats }: { stats: TrackStats }) {
  if (stats.hit_rate === null) {
    return (
      <TableCell colSpan={2} className="min-w-40 text-end text-ink-2">
        {formatTooFew(stats)}
      </TableCell>
    )
  }
  return (
    <>
      <TableCell className="text-end">
        <Ltr>{formatHitRate(stats.hit_rate)}</Ltr> {he.outcomes.outOf} {formatCalls(stats.calls)}
        <span className="block text-xs text-muted">{formatDailyRows(stats.daily_rows)}</span>
      </TableCell>
      <AlphaCell value={stats.mean_alpha_captured} />
    </>
  )
}

/** Right-rate per confidence bucket: a calibrated agent is right more often when surer. */
function Calibration({ agents }: { agents: AgentTrackRecord[] }) {
  return (
    <Table aria-label={he.outcomes.calibration}>
      <TableHeader>
        <TableRow>
          <TableHead>
            {he.outcomes.rightBy} <Term name="confidence" />
          </TableHead>
          {BUCKETS.map((b) => (
            <TableHead key={b} className="text-end whitespace-nowrap">
              <Ltr>{b}%</Ltr>
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody className="tabular-nums">
        {agents.map((a) => (
          <TableRow key={a.agent}>
            <TableCell>{he.names.agent(a.agent)}</TableCell>
            {BUCKETS.map((b) => (
              <TableCell key={b} className="text-end">
                <GroupCell group={a.by_confidence.find((g) => g.key === b)} />
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function GroupCell({ group }: { group: TrackGroup | undefined }) {
  if (!group) return <span className="text-muted">{he.outcomes.none}</span>
  return (
    <>
      <span className="whitespace-nowrap">
        {group.hit_rate === null ? (
          `${group.hits} ${he.outcomes.outOf} ${group.calls}`
        ) : (
          <>
            <Ltr>{formatHitRate(group.hit_rate)}</Ltr> {he.outcomes.outOf} {group.calls}
          </>
        )}
      </span>
      <span className="block text-xs text-muted">{formatDailyRows(group.daily_rows)}</span>
    </>
  )
}

export function AlphaCell({ value, className }: { value: number | null; className?: string }) {
  return (
    <TableCell
      className={cn(
        "text-end font-mono",
        value === null || value === 0 ? "text-muted" : value > 0 ? "text-ok" : "text-bad",
        className,
      )}
    >
      <Ltr>{formatReturn(value)}</Ltr>
    </TableCell>
  )
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-mono text-lg tabular-nums">{value}</dd>
    </div>
  )
}
