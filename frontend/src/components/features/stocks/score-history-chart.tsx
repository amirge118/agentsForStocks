"use client"

import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

import { ActionWord } from "@/components/features/stocks/action-word"
import { English, Ltr } from "@/components/ui/bidi"
import { Empty, LoadError, Loading } from "@/components/features/common/query-states"
import { scorePoints } from "@/lib/charts"
import { formatDate, formatDayMonth, formatScore } from "@/lib/format"
import { useScoreHistory } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import { useThemeColors } from "@/lib/hooks/use-theme-colors"
import { SCORE_RANGE, SCORE_THRESHOLDS } from "@/lib/scoring"

/** The weighted score day by day, against the BUY and SELL zones. */
export function ScoreHistoryChart({ symbol }: { symbol: string }) {
  const colors = useThemeColors()
  const { data, isPending, isError, error } = useScoreHistory(symbol)

  if (isPending) return <Loading label={he.scoreChart.loading} className="h-56" />
  if (isError) return <LoadError what={he.scoreChart.what} error={error} />
  const points = scorePoints(data)
  if (points.length < 2) {
    return <Empty>{he.scoreChart.empty}</Empty>
  }
  const first = points[0]!
  const last = points[points.length - 1]!

  return (
    <figure aria-label={he.scoreChart.what} className="space-y-2">
      <figcaption className="flex items-baseline justify-between text-sm">
        <span className="text-muted">{he.scoreChart.title}</span>
        <span className="text-xs text-muted">
          {he.scoreChart.runs} {points.length}, <Ltr>{formatDate(first.date)}</Ltr> {he.common.until} <Ltr>{formatDate(last.date)}</Ltr>
        </span>
      </figcaption>
      <div
        // "group", not "img": the chart inside takes keyboard focus
        role="group"
        aria-label={he.scoreChart.aria(formatScore(first.score), formatDate(first.date), formatScore(last.score), formatDate(last.date))}
        // Time runs left to right
        dir="ltr"
        className="h-56"
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={points} margin={{ top: 8, right: 0, bottom: 4, left: 16 }}>
            <CartesianGrid stroke={colors.rule} vertical={false} />
            <ReferenceArea y1={SCORE_THRESHOLDS.buy} y2={SCORE_RANGE.max} fill={colors.ok} fillOpacity={0.08} />
            <ReferenceArea y1={SCORE_RANGE.min} y2={SCORE_THRESHOLDS.sell} fill={colors.bad} fillOpacity={0.08} />
            <XAxis
              dataKey="date"
              tickFormatter={(d: string) => formatDayMonth(d)}
              tick={{ fill: colors.muted, fontSize: 12 }}
              stroke={colors.rule}
              minTickGap={24}
            />
            <YAxis orientation="right" domain={[SCORE_RANGE.min, SCORE_RANGE.max]} ticks={[-100, -15, 15, 100]} tick={{ fill: colors.muted, fontSize: 12 }} stroke={colors.rule} width={40} />
            <Tooltip
              separator=": "
              contentStyle={{ background: colors["paper-3"], border: `1px solid ${colors["rule-2"]}`, borderRadius: 6, direction: "rtl" }}
              labelStyle={{ color: colors.ink }}
              labelFormatter={(d) => <Ltr>{formatDate(String(d))}</Ltr>}
              formatter={(value, _name, item) => [
                <>
                  <Ltr>{formatScore(Number(value))}</Ltr> <ActionWord action={item.payload.action} />
                </>,
                he.common.score,
              ]}
            />
            <Line type="monotone" dataKey="score" stroke={colors.ink} strokeWidth={2} dot={{ r: 2, fill: colors.ink }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="text-xs text-muted">
        {he.scoreChart.greenZone} (<English>BUY</English>) {he.scoreChart.above} <Ltr>+{SCORE_THRESHOLDS.buy}</Ltr>.{" "}
        {he.scoreChart.redZone} (<English>SELL</English>) {he.scoreChart.below}{" "}
        <Ltr>{Math.abs(SCORE_THRESHOLDS.sell)}</Ltr>.
      </p>
    </figure>
  )
}
