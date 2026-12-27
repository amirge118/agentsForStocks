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
  explanation,
  reasoning,
}: {
  explanation: CallExplanation | null
  reasoning: string
}) {
  if (!explanation || explanation.code === "rule") return null

  return (
    <details className="mt-1 text-start text-xs">
      <summary className="w-24 cursor-pointer rounded-chip border border-rule-2 px-1.5 py-0.5 text-ink-2 sm:w-fit sm:whitespace-nowrap">
        {MARKER_LABEL[explanation.code]}
      </summary>
      <div className="mt-1 w-24 space-y-1 whitespace-normal break-words sm:w-64">
        <p className="text-ink">{explanation.text}</p>
        {explanation.code === "model" && <p className="text-ink-2">{reasoning}</p>}
      </div>
    </details>
  )
}
