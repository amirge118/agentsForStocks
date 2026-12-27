import { he } from "@/lib/i18n/he"

const TONE: Record<string, string> = {
  bullish: "text-ok",
  bearish: "text-bad",
}

export function SignalText({ signal }: { signal: string }) {
  return <span className={TONE[signal] ?? "text-muted"}>{he.names.signal(signal)}</span>
}
