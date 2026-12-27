import { he } from "@/lib/i18n/he"
import { consensus } from "@/lib/charts"
import { cn } from "@/lib/utils"
import type { Contribution } from "@/types/api"

const SEGMENTS = [
  { key: "bullish", fill: "bg-ok-soft text-ok border-ok/30" },
  { key: "neutral", fill: "bg-paper-3 text-ink-2 border-rule" },
  { key: "bearish", fill: "bg-bad-soft text-bad border-bad/30" },
] as const

/** How the analysts split, at a glance: one bar, a count in each part. */
export function ConsensusBar({ breakdown }: { breakdown: Contribution[] }) {
  const counts = consensus(breakdown)
  const reported = counts.bullish + counts.neutral + counts.bearish
  if (reported === 0) return null
  const summary = he.consensus.summary(SEGMENTS.map((s) => ({ signal: s.key, count: counts[s.key] })))
  return (
    <figure className="space-y-2" aria-label={he.consensus.label}>
      <figcaption className="flex items-baseline justify-between text-sm">
        <span className="text-muted">{he.consensus.label}</span>
        <span className="text-xs text-muted">
          {he.consensus.reported(reported)}
          {counts.missing > 0 && `, ${he.consensus.missing(counts.missing)}`}
        </span>
      </figcaption>
      <div className="flex h-8 overflow-hidden rounded-control border border-rule" role="img" aria-label={summary}>
        {SEGMENTS.filter((s) => counts[s.key] > 0).map((s) => (
          <div
            key={s.key}
            className={cn("flex items-center justify-center gap-1.5 border-e last:border-e-0 text-xs", s.fill)}
            style={{ flexGrow: counts[s.key] }}
            title={he.consensus.summary([{ signal: s.key, count: counts[s.key] }])}
          >
            <span className="font-mono">{counts[s.key]}</span>
            <span className="hidden sm:inline">{he.names.signal(s.key)}</span>
          </div>
        ))}
      </div>
    </figure>
  )
}
