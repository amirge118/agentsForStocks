import { Ltr, Original, SignedFigures } from "@/components/ui/bidi"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"
import type { CallExplanation } from "@/types/api"

/** The backend's sentence: Hebrew as it is, anything else marked as original English. */
function ExplanationText({ text, className }: { text: string; className?: string }) {
  // Decided by the text itself, so it holds whichever language the backend sends
  return /\p{Script=Hebrew}/u.test(text) ? (
    <p lang="he" dir="rtl" className={cn("max-w-[70ch]", className)}>
      <SignedFigures text={text} />
    </p>
  ) : (
    <Original className={className}>{text}</Original>
  )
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
    <div className="space-y-2 text-start">
      {explanation ? (
        <ExplanationText text={explanation.text} className={cn("text-ink", className)} />
      ) : (
        <p className="text-ink">{he.why.none}</p>
      )}
      <Original by="model" className={className}>
        {reasoning}
      </Original>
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

  const label = explanation.code === "model" && heldByCap ? he.why.capOrModel : he.why[explanation.code]

  // w-0 min-w-full: the marker takes the cell's width and never widens the table
  return (
    <details className="mt-1 w-0 min-w-full text-start text-xs xl:w-auto">
      <summary className="min-h-6 w-fit max-w-full cursor-pointer rounded-chip border border-rule-2 px-1.5 py-1 text-ink-2 xl:whitespace-nowrap">
        {label}
        <span className="sr-only">
          {" "}
          {he.why.for} <Ltr>{symbol}</Ltr>
        </span>
      </summary>
      <div className="mt-1 space-y-1 whitespace-normal break-words xl:w-64">
        <ExplanationText text={explanation.text} className="text-xs text-ink" />
        {explanation.code === "model" && (
          <Original by="model" className="text-xs">
            {reasoning}
          </Original>
        )}
      </div>
    </details>
  )
}
