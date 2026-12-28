import { SignedFigures } from "@/components/ui/bidi"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"
import type { Sentence } from "@/types/api"

import { Icon } from "./icons"

type Figure = Sentence["figures"][number]

/** Numbers and dates are measured, so they take the mono face; a provider's words don't. */
export function isMeasured({ value }: Figure): boolean {
  return typeof value === "number" || (typeof value === "string" && /^\d{4}(-\d\d-\d\d)?$/.test(value))
}

/**
 * The API's sentence with each `{key}` slot filled by its figure, set left to right.
 * Split once, so a provider's text can't add a slot. Text nodes only.
 */
export function SentenceText({ sentence }: { sentence: Sentence }) {
  return sentence.text.split(/\{(\w+)\}/).map((part, i) => {
    // A number the sentence spells out itself needs the same isolation as a figure
    if (i % 2 === 0) return <SignedFigures key={i} text={part} />
    const figure = sentence.figures.find((f) => f.key === part)
    if (!figure) return he.common.notAvailable
    return (
      <bdi
        key={i}
        dir="ltr"
        className={isMeasured(figure) ? "font-mono whitespace-nowrap" : undefined}
      >
        {figure.display}
      </bdi>
    )
  })
}

const COLOURS = { good: "text-ok", bad: "text-bad", neutral: "text-ink-2", no_data: "text-muted" } as const

/** A finding: the tone has its own icon shape and a word, so colour is never alone. */
export function ToneSentence({ sentence }: { sentence: Sentence }) {
  return (
    <li className="flex max-w-[64ch] gap-2.5">
      <Icon name={sentence.tone} className={cn("mt-1.5", COLOURS[sentence.tone])} />
      <span className={sentence.tone === "no_data" ? "text-ink-2" : undefined}>
        <span className="sr-only">{he.stockPage.tones[sentence.tone]}: </span>
        <SentenceText sentence={sentence} />
      </span>
    </li>
  )
}
