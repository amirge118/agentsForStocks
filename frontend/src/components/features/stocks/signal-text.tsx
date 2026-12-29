import { he } from "@/lib/i18n/he"
import { clean } from "@/lib/text"

const TONE: Record<string, string> = {
  bullish: "text-ok",
  bearish: "text-bad",
}

export function SignalText({ signal }: { signal: string }) {
  return <span className={TONE[signal] ?? "wrap-anywhere text-muted"}>{clean(he.names.signal(signal))}</span>
}
