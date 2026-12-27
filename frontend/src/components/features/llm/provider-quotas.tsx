"use client"

import { Empty, LoadError, Loading } from "@/components/features/common/query-states"
import { Badge } from "@/components/ui/badge"
import { English, Ltr } from "@/components/ui/bidi"
import { formatTokens } from "@/lib/format"
import { useLLMProviders } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import type { LLMProvider } from "@/types/api"

/** The configured model providers, in fallback-chain order, with today's use of each free tier. */
export function ProviderQuotas() {
  const { data, isPending, isError, error } = useLLMProviders()

  if (isPending) return <Loading label={he.providers.loading} className="h-28" />
  if (isError) {
    return <LoadError what={he.providers.what} error={error} className="p-0" />
  }
  if (data.length === 0) return <Empty className="p-0">{he.providers.empty}</Empty>

  // Chain steps first, in order; providers outside the chain after them
  const sorted = [...data].sort(
    (a, b) => (a.chain_position ?? Infinity) - (b.chain_position ?? Infinity),
  )
  return (
    <ul className="grid gap-4 md:grid-cols-3" aria-label={he.providers.title}>
      {sorted.map((p) => (
        <ProviderCard key={p.name} provider={p} />
      ))}
    </ul>
  )
}

function ProviderCard({ provider: p }: { provider: LLMProvider }) {
  return (
    <li className="rounded-card border border-rule bg-paper-2 p-4 text-sm" aria-label={p.name}>
      <div className="flex items-center justify-between gap-2">
        <English className="font-medium">{p.name}</English>
        <Badge variant={p.chain_position !== null ? "default" : "outline"}>
          {p.chain_position !== null ? he.providers.chain(p.chain_position) : he.providers.notInChain}
        </Badge>
      </div>
      <p dir="ltr" className="mt-1 truncate text-end font-mono text-xs text-muted">{p.model}</p>
      <dl className="mt-3 space-y-2 tabular-nums">
        <Usage label={he.providers.requests} used={p.day_requests} limit={p.rpd} />
        <Usage label={he.providers.tokens} used={p.day_tokens} limit={p.tpd} />
      </dl>
    </li>
  )
}

function Usage({ label, used, limit }: { label: string; used: number; limit: number | null }) {
  const share = limit ? Math.min(100, (100 * used) / limit) : null
  return (
    <div className="flex flex-wrap justify-between text-xs">
      <dt className="text-muted">{label}</dt>
      <dd className="font-mono">
        <Ltr>
          {formatTokens(used)}
          {limit ? ` / ${formatTokens(limit)}` : ""}
        </Ltr>
      </dd>
      {share !== null && (
        <dd className="w-full">
          <div
            className="mt-1 h-1.5 rounded-full bg-paper-3"
            role="meter"
            aria-label={he.providers.ofLimit(label)}
            aria-valuenow={Math.round(share)}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <div
              className={`h-full rounded-full ${share >= 90 ? "bg-bad" : "bg-ok"}`}
              style={{ width: `${share}%` }}
            />
          </div>
        </dd>
      )}
    </div>
  )
}
