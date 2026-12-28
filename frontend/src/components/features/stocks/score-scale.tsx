import { formatScore, shownScore } from "@/lib/format"
import { he } from "@/lib/i18n/he"
import { SCORE_RANGE, SCORE_THRESHOLDS } from "@/lib/scoring"

const span = SCORE_RANGE.max - SCORE_RANGE.min
const pct = (score: number) =>
  ((Math.min(Math.max(score, SCORE_RANGE.min), SCORE_RANGE.max) - SCORE_RANGE.min) / span) * 100

/** Label, position and how it hangs on that position: the end ones stay inside the line. */
const LABELS: readonly [string, number, string][] = [
  [`${SCORE_RANGE.min}`, SCORE_RANGE.min, ""],
  [`${SCORE_THRESHOLDS.sell}`, SCORE_THRESHOLDS.sell, "-translate-x-1/2"],
  [`+${SCORE_THRESHOLDS.buy}`, SCORE_THRESHOLDS.buy, "-translate-x-1/2"],
  [`+${SCORE_RANGE.max}`, SCORE_RANGE.max, "-translate-x-full"],
]

/**
 * The weighted score on its −100…+100 scale, with a tick at each of the SELL and BUY
 * limits, so a +16 reads as "only just a BUY". No colour: a call is not a gain.
 */
export function ScoreScale({
  score,
  label = he.scale.weighted,
  display = formatScore(score),
}: {
  score: number
  label?: string
  /** The score as it is shown beside the scale, when that isn't the usual one decimal */
  display?: string
}) {
  return (
    /* A number line: negative on the left in any language */
    <div dir="ltr" className="pb-6">
      <div
        role="meter"
        aria-label={label}
        aria-valuemin={SCORE_RANGE.min}
        aria-valuemax={SCORE_RANGE.max}
        aria-valuenow={shownScore(score)}
        aria-valuetext={he.scale.value(
          display,
          SCORE_RANGE.min,
          SCORE_RANGE.max,
          SCORE_THRESHOLDS.buy,
          SCORE_THRESHOLDS.sell,
        )}
        className="relative h-2.5 rounded-full bg-rule"
      >
        {[SCORE_THRESHOLDS.sell, SCORE_THRESHOLDS.buy].map((limit) => (
          <div key={limit} className="absolute -inset-y-1 w-0.5 -translate-x-1/2 bg-ink-2" style={{ left: `${pct(limit)}%` }} />
        ))}
        <div
          className="absolute -inset-y-1.5 w-1.5 -translate-x-1/2 rounded-full bg-ink ring-2 ring-paper-2"
          style={{ left: `${pct(score)}%` }}
        />
        {LABELS.map(([text, at, hang]) => (
          <span
            key={text}
            aria-hidden
            className={`absolute top-4 font-mono text-xs text-muted ${hang}`}
            style={{ left: `${pct(at)}%` }}
          >
            {text}
          </span>
        ))}
      </div>
    </div>
  )
}
