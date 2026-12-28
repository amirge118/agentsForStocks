import { ActionWord } from "@/components/features/stocks/action-word"
import { Badge } from "@/components/ui/badge"
import { he } from "@/lib/i18n/he"
import type { Action } from "@/types/api"

const VARIANT: Record<Action, "gain" | "loss" | "default"> = {
  BUY: "gain",
  SELL: "loss",
  HOLD: "default",
}

export function ActionBadge({ action }: { action: Action | null }) {
  if (!action) return <Badge variant="default">{he.common.notAvailable}</Badge>
  return (
    <Badge variant={VARIANT[action]} className="gap-1 whitespace-nowrap">
      <ActionWord action={action} />
    </Badge>
  )
}
