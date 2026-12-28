/**
 * Text that runs against the page: the page is Hebrew, right to left.
 * Direction comes from markup only, never from invisible direction characters.
 */
import type { ReactNode } from "react"

import { GLOSSARY, type Term as TermKey } from "@/lib/i18n/glossary"
import { he } from "@/lib/i18n/he"
import { clean } from "@/lib/text"
import { cn } from "@/lib/utils"

/** A symbol, price, percent, date or signed number: left to right, so a minus stays on its left. */
export function Ltr({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <bdi dir="ltr" className={className}>
      {children}
    </bdi>
  )
}

/** A signed number. A hyphen after a letter is a Hebrew prefix ("ב-3") and after a digit a range ("0-40%"), not a minus. */
const SIGNED = /((?<![\p{L}\d])[+-]\d+(?:[.,]\d+)*%?)/u

/** A Hebrew sentence that arrives already filled in: each signed number keeps its sign on its left. */
export function SignedFigures({ text }: { text: string }) {
  // Splitting on a captured group puts the signed numbers at the odd places
  return text.split(SIGNED).map((part, i) => (i % 2 ? <Ltr key={i}>{part}</Ltr> : part))
}

/** Every string among the children, stripped of format characters: what arrives here is outside text. */
function stripped(children: ReactNode): ReactNode {
  if (typeof children === "string") return clean(children)
  return Array.isArray(children) ? children.map(stripped) : children
}

/** English from the backend or a provider, set left to right inside a Hebrew line. */
export function English({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <bdi lang="en" dir="ltr" className={className}>
      {stripped(children)}
    </bdi>
  )
}

/** Who wrote the English, when it was a model or a data provider. */
export type Author = "model" | "provider"

export function OriginalMark({ by, className }: { by?: Author; className?: string }) {
  return (
    <span
      lang="he"
      dir="rtl"
      className={cn("inline-block rounded-chip border border-rule px-1.5 text-xs whitespace-nowrap text-muted", className)}
    >
      {by ? he.common.originalBy[by] : he.common.original}
    </span>
  )
}

/**
 * A block of original English from a model or a provider: marked, and set left to right.
 * wrap-anywhere, not break-words: only it lets a w-fit box shrink below a very long word.
 */
export function Original({ children, by, className }: { children: ReactNode; by?: Author; className?: string }) {
  return (
    <div className="space-y-1">
      <OriginalMark by={by} />
      <div lang="en" dir="ltr" className={cn("w-fit max-w-[70ch] wrap-anywhere text-sm text-ink-2", className)}>
        {stripped(children)}
      </div>
    </div>
  )
}

/** A professional term: Hebrew, then the English term (glossary.ts). */
export function Term({ name }: { name: TermKey }) {
  const { he: hebrew, en } = GLOSSARY[name] as { he?: string; en: string }
  if (!hebrew) return <English>{en}</English>
  return (
    <>
      {hebrew} (<English>{en}</English>)
    </>
  )
}
