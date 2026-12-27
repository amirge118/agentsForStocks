import { cn } from "@/lib/utils"
import type { CallExplanation, ReasonCode } from "@/types/api"

export const NO_EXPLANATION = "No explanation available for this call"

const MARKER_LABEL: Record<Exclude<ReasonCode, "rule">, string> = {
  thin_evidence: "Why? Thin data",
  risk_cap: "Why? Risk cap",
  model: "Why? Model’s call",
}

/**
 * Why the call matches or differs from the score, then the model's reasoning (for the
 * "model" code the sentence introduces it). Both are plain text: the reasoning is untrusted.
 */
export function CallWithReasoning({
  explanation,
  reasoning,
  className,
}: {
  explanation: CallExplanation | null
  reasoning: string
  className?: string
}) {
  return (
    <div className={cn("max-w-prose space-y-2 text-start", className)}>
      <p className="text-ink">{explanation?.text ?? NO_EXPLANATION}</p>
      <p className="text-ink-2">{reasoning}</p>
    </div>
  )
}

/**
 * The watchlist row's marker for a call that isn't the score rule's: a native disclosure,
 * so it opens by click, tap or keyboard. Renders nothing for "rule".
 */
export function CallMarker({
  symbol,
  explanation,
  reasoning,
  heldByCap = false,
}: {
  symbol: string
  explanation: CallExplanation | null
  reasoning: string
  /** A HOLD with the risk cap on: under "model" it may still be the cap's doing */
  heldByCap?: boolean
}) {
  if (!explanation || explanation.code === "rule") return null

  const label = explanation.code === "model" && heldByCap ? "Why? Risk cap or model" : MARKER_LABEL[explanation.code]

  // w-0 min-w-full: the marker takes the cell's width and never widens the table
  return (
    <details className="mt-1 w-0 min-w-full text-start text-xs xl:w-auto">
      <summary className="min-h-6 w-fit max-w-full cursor-pointer rounded-chip border border-rule-2 px-1.5 py-1 text-ink-2 xl:whitespace-nowrap">
        {label}
        <span className="sr-only"> for {symbol}</span>
      </summary>
      <div className="mt-1 space-y-1 whitespace-normal break-words xl:w-64">
        <p className="text-ink">{explanation.text}</p>
        {explanation.code === "model" && <p className="text-ink-2">{reasoning}</p>}
      </div>
    </details>
  )
}
