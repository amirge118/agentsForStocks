"use client"

import { Bar, BarChart, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

import { Ltr } from "@/components/ui/bidi"
import { symmetricTicks, waterfall } from "@/lib/charts"
import { formatScore } from "@/lib/format"
import { useThemeColors } from "@/lib/hooks/use-theme-colors"
import { he } from "@/lib/i18n/he"
import type { Contribution } from "@/types/api"

/**
 * Why the score is what it is: from 0, each analyst's weighted contribution
 * (largest first) adds or subtracts, ending on the weighted score.
 */
export function ContributionWaterfall({
  breakdown,
  score,
}: {
  breakdown: Contribution[]
  score: number
}) {
  const colors = useThemeColors()
  const steps = waterfall(breakdown)
  if (steps.length === 0) return null
  const data = steps.map((s) => ({ ...s, range: [s.from, s.to] as [number, number] }))
  const ticks = symmetricTicks(Math.max(10, ...steps.flatMap((s) => [Math.abs(s.from), Math.abs(s.to)])))
  const edge = Math.max(...ticks)
  const summary = steps.map((s) => `${he.names.agent(s.agent)} ${formatScore(s.contribution)}`).join(", ")

  return (
    <figure aria-label={he.contribution.label} className="space-y-2">
      <figcaption className="flex items-baseline justify-between text-sm">
        <span className="text-muted">{he.contribution.title}</span>
        <span className="text-xs text-muted">
          {he.contribution.total} <Ltr className="font-mono">{formatScore(score)}</Ltr>
        </span>
      </figcaption>
      {/* "group", not "img": the chart takes keyboard focus. A number line, so left to right. */}
      <div role="group" dir="ltr" aria-label={he.contribution.aria(summary, formatScore(score))} style={{ height: 36 * data.length + 40 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 8, bottom: 4, left: 8 }}>
            <XAxis
              type="number"
              // Room for the value beside the longest bar on either side
              padding={{ left: 36, right: 36 }}
              domain={[-edge, edge]}
              ticks={ticks}
              tickFormatter={(value: number) => (value > 0 ? `+${value}` : String(value))}
              tick={{ fill: colors.muted, fontSize: 12 }}
              stroke={colors.rule}
            />
            <YAxis
              type="category"
              dataKey="agent"
              // Names on the side a Hebrew reader starts from
              orientation="right"
              tickFormatter={(agent: string) => he.names.agent(agent)}
              width={112}
              tick={{ fill: colors["ink-2"], fontSize: 13 }}
              stroke={colors.rule}
            />
            <ReferenceLine x={0} stroke={colors["rule-2"]} />
            <Tooltip
              separator=": "
              cursor={{ fill: colors["paper-3"], stroke: "none" }}
              contentStyle={{ background: colors["paper-3"], border: `1px solid ${colors["rule-2"]}`, borderRadius: 6, direction: "rtl" }}
              labelStyle={{ color: colors.ink }}
              // Without it the value takes the series colour, black on this surface
              itemStyle={{ color: colors.ink }}
              labelFormatter={(agent) => he.names.agent(String(agent))}
              formatter={(_value, _name, item) => [
                <Ltr key="value">{formatScore(item.payload.contribution)}</Ltr>,
                he.contribution.series,
              ]}
            />
            <Bar dataKey="range" isAnimationActive={false} radius={2}>
              {data.map((d) => (
                <Cell key={d.agent} fill={d.contribution >= 0 ? colors.ok : colors.bad} />
              ))}
              <LabelList
                dataKey="contribution"
                position="right"
                fill={colors["ink-2"]}
                fontSize={12}
                formatter={(value: unknown) => formatScore(Number(value))}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  )
}
