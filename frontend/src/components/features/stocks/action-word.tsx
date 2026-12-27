import { English } from "@/components/ui/bidi"
import { he } from "@/lib/i18n/he"
import type { Action } from "@/types/api"

/** קנייה / החזקה / מכירה with the English word beside it. */
export function ActionWord({ action, englishClassName = "text-[0.8em] opacity-80" }: { action: Action; englishClassName?: string }) {
  return (
    <>
      {he.names.action(action)} <English className={englishClassName}>{action}</English>
    </>
  )
}
