import { Badge } from "@/components/ui/badge"
import type { Action } from "@/types/api"

const VARIANT: Record<Action, "gain" | "loss" | "default"> = {
  BUY: "gain",
  SELL: "loss",
  HOLD: "default",
}

export function ActionBadge({ action }: { action: Action | null }) {
  if (!action) return <Badge variant="default">N/A</Badge>
  return <Badge variant={VARIANT[action]}>{action}</Badge>
}
