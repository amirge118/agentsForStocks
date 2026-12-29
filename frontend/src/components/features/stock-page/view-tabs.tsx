import Link from "next/link"

import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"

/** The two views of a stock: links with aria-current, not ARIA tabs (docs/DESIGN.md 3). */
export function ViewTabs({ symbol, current }: { symbol: string; current: "regular" | "extended" }) {
  const path = `/symbols/${encodeURIComponent(symbol)}`
  const views = [
    { id: "regular", href: path },
    { id: "extended", href: `${path}/extended` },
  ] as const
  return (
    <nav aria-label={he.stockPage.views} className="flex gap-1">
      {views.map(({ id, href }) => (
        <Link
          key={id}
          href={href}
          aria-current={id === current ? "page" : undefined}
          className={cn(
            "inline-flex min-h-11 min-w-16 items-center justify-center border-b-2 px-3 text-sm hover:text-ink",
            id === current ? "border-accent font-semibold text-ink" : "border-transparent text-ink-2",
          )}
        >
          {he.stockPage[id]}
        </Link>
      ))}
    </nav>
  )
}
