"use client"

import { useState } from "react"

import { Empty, LoadError, Loading } from "@/components/features/common/query-states"
import { HorizonPicker } from "@/components/features/outcomes/horizon-picker"
import { AlphaCell } from "@/components/features/outcomes/track-record-table"
import { SignalText } from "@/components/features/stocks/signal-text"
import { Ltr, Term } from "@/components/ui/bidi"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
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
  formatConfidence,
  formatDailyRows,
  formatDate,
  formatHitRate,
  formatReturn,
  formatTooFew,
} from "@/lib/format"
import { useSymbolOutcomes } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import type { Horizon } from "@/types/api"

const SHOWN = 10

/** How this symbol's past recommendations turned out against the benchmark. */
export function TrackRecordCard({ symbol }: { symbol: string }) {
  const [horizon, setHorizon] = useState<Horizon>(20)
  const [showAll, setShowAll] = useState(false)
  const { data, isPending, isError, error } = useSymbolOutcomes(symbol, horizon)

  return (
    <Card>
      <CardHeader className="gap-3 sm:flex-row sm:items-start sm:justify-between sm:space-y-0">
        <div className="space-y-1.5">
          <CardTitle>{he.outcomes.title}</CardTitle>
          <CardDescription>
            {he.outcomes.cardStart(symbol, horizon)} <Term name="benchmark" />
            {he.outcomes.cardEnd}
          </CardDescription>
        </div>
        <HorizonPicker value={horizon} onChange={setHorizon} />
      </CardHeader>
      <CardContent className="px-0">
        {isPending ? (
          <Loading label={he.outcomes.loading} className="h-32" />
        ) : isError ? (
          <LoadError what={he.outcomes.what} error={error} />
        ) : data.calls.length === 0 ? (
          <Empty>
            {he.outcomes.cardEmpty(data.pending)}
          </Empty>
        ) : (
          <div className="space-y-4">
            <p className="px-6 text-sm">
              {data.overall.hit_rate === null ? (
                formatTooFew(data.overall)
              ) : (
                <>
                  {he.outcomes.rightOn}<strong className="font-medium">{data.overall.hits}</strong> {he.outcomes.outOf}{" "}
                  {formatCalls(data.overall.calls)} (<Ltr>{formatHitRate(data.overall.hit_rate)}</Ltr>;{" "}
                  {formatDailyRows(data.overall.daily_rows)}). {he.outcomes.followed} <Term name="alpha" />{" "}
                  <strong className="font-mono font-medium">
                    <Ltr>{formatReturn(data.overall.mean_alpha_captured)}</Ltr>
                  </strong>{" "}
                  {he.outcomes.perCall}
                </>
              )}{" "}
              {he.outcomes.stillPending} {data.pending}.
            </p>
            <Table aria-label={he.outcomes.pastTable}>
              <TableHeader>
                <TableRow>
                  <TableHead>{he.outcomes.decided}</TableHead>
                  <TableHead>{he.outcomes.call}</TableHead>
                  <TableHead className="hidden text-end sm:table-cell">
                    <Term name="confidence" />
                  </TableHead>
                  <TableHead className="hidden text-end sm:table-cell">{he.outcomes.return}</TableHead>
                  <TableHead className="hidden text-end sm:table-cell">
                    <Term name="benchmark" />
                  </TableHead>
                  <TableHead className="text-end">
                    <Term name="alpha" />
                  </TableHead>
                  <TableHead className="text-end">{he.outcomes.result}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="tabular-nums">
                {data.calls.slice(0, showAll ? data.calls.length : SHOWN).map((c) => (
                  <TableRow key={c.decision_date}>
                    <TableCell className="whitespace-nowrap">
                      <Ltr>{formatDate(c.decision_date)}</Ltr>
                      <span className={c.counted ? "block text-xs" : "block text-xs text-muted"}>
                        {c.counted ? he.outcomes.counted : he.outcomes.notCounted}
                      </span>
                    </TableCell>
                    <TableCell>
                      <SignalText signal={c.signal} />
                    </TableCell>
                    <TableCell className="hidden text-end sm:table-cell">
                      <Ltr>{formatConfidence(c.confidence)}</Ltr>
                    </TableCell>
                    <TableCell className="hidden text-end font-mono sm:table-cell">
                      <Ltr>{formatReturn(c.raw_return)}</Ltr>
                    </TableCell>
                    <TableCell className="hidden text-end font-mono sm:table-cell">
                      <Ltr>
                        {c.benchmark} {formatReturn(c.benchmark_return)}
                      </Ltr>
                    </TableCell>
                    <AlphaCell value={c.alpha} />
                    <TableCell className={c.hit ? "text-end text-ok" : "text-end text-bad"}>
                      {c.hit ? he.outcomes.hit : he.outcomes.miss}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {data.calls.length > SHOWN && (
              <div className="px-6">
                <Button size="sm" variant="outline" onClick={() => setShowAll(!showAll)}>
                  {showAll ? he.outcomes.newest(SHOWN) : he.outcomes.all(data.calls.length)}
                </Button>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
