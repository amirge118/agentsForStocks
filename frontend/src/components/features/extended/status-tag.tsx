import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"
import type { InventoryBlock } from "@/types/api"

export type Status = InventoryBlock["status"]

export const STATUSES: readonly Status[] = ["shown", "stored_not_shown", "fetched_not_stored", "missing"]

/** The words say it; the fill and the border only help to scan (docs/DESIGN.md 3.1). */
export const STATUS_LOOK: Record<Status, string> = {
  shown: "border-rule-2 bg-paper-3",
  stored_not_shown: "border-cool bg-cool-soft",
  fetched_not_stored: "border-accent bg-accent-soft",
  missing: "border-dashed border-control",
}

export function StatusTag({ status }: { status: Status }) {
  return (
    <span className={cn("inline-block rounded-chip border px-2 py-0.5 text-xs whitespace-nowrap", STATUS_LOOK[status])}>
      {he.extended.status[status]}
    </span>
  )
}
