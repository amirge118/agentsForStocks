"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"

import { isAgentsPath } from "@/components/features/common/agents-tabs"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"

const LINKS = [
  { href: "/", label: he.nav.myStocks, match: (path: string) => path === "/" || path.startsWith("/symbols") },
  { href: "/agents", label: he.nav.agents, match: isAgentsPath },
] as const

/** Top bar: the wordmark and the destinations, the current one marked. */
export function MainNav() {
  const pathname = usePathname() ?? "/"
  return (
    <nav aria-label={he.nav.main} className="mx-auto flex max-w-6xl items-center gap-1 overflow-x-auto px-4 py-2 text-sm">
      <Link href="/" className="me-4 shrink-0 rounded-control px-1 py-1.5 font-medium whitespace-nowrap text-ink">
        <bdi dir="ltr">agentsForStocks</bdi>
      </Link>
      {LINKS.map(({ href, label, match }) => {
        const current = match(pathname)
        return (
          <Link
            key={href}
            href={href}
            aria-current={current ? "page" : undefined}
            className={cn(
              "shrink-0 rounded-control px-3 py-1.5 whitespace-nowrap transition-colors duration-[var(--dur-micro)]",
              current
                ? "bg-paper-2 text-ink shadow-[inset_0_-2px_0_var(--color-accent)]"
                : "text-muted hover:bg-paper-2 hover:text-ink",
            )}
          >
            {label}
          </Link>
        )
      })}
    </nav>
  )
}
