import { Original } from "@/components/ui/bidi"
import { disclaimerHebrew } from "@/lib/i18n/he"

/** The disclaimer every recommendation carries: in Hebrew when its wording is the known one. */
export function Disclaimer({ text }: { text: string }) {
  const hebrew = disclaimerHebrew(text)
  return hebrew ? <p>{hebrew}</p> : <Original>{text}</Original>
}
