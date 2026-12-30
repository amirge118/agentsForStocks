"use client"

import { LoadError, Loading } from "@/components/features/common/query-states"
import { Badge } from "@/components/ui/badge"
import { English, Ltr, OriginalMark } from "@/components/ui/bidi"
import { formatCost, formatDateTime, formatTokens } from "@/lib/format"
import { useRunLLMCalls } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import { clean } from "@/lib/text"
import type { LLMCall } from "@/types/api"

/** Every request one agent run sent to the model — what was asked, and what came back. */
export function LLMCallsList({ runId }: { runId: string }) {
  const { data, isPending, isError, error } = useRunLLMCalls(runId)

  if (isPending) {
    return <Loading label={he.llm.loading} />
  }
  if (isError) {
    return <LoadError what={he.llm.what} error={error} />
  }
  if (data.length === 0) {
    return <p className="p-6 text-sm text-muted">{he.llm.none}</p>
  }
  return (
    <ol className="space-y-4" aria-label={he.runs.calls}>
      {data.map((call) => (
        <CallCard key={call.call_id} call={call} />
      ))}
    </ol>
  )
}

function CallCard({ call }: { call: LLMCall }) {
  return (
    <li className="rounded-card border border-rule bg-paper-2 p-4 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <Badge variant={call.status === "ok" ? "gain" : "loss"}>{call.status === "ok" ? he.llm.ok : he.llm.error}</Badge>
        <Ltr className="font-mono">{call.model}</Ltr>
        {call.provider && (
          <span className="text-muted">
            {he.llm.via} <English>{call.provider}</English>
          </span>
        )}
        <Ltr className="text-muted">
          {call.prompt_name ?? "—"}@{call.prompt_version}
        </Ltr>
        <Ltr className="text-muted">{formatDateTime(call.created_at)}</Ltr>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-2 tabular-nums md:grid-cols-5">
        <Field label={he.llm.input} value={formatTokens(call.input_tokens + call.cache_read_tokens + call.cache_write_tokens)} />
        <Field label={he.llm.output} value={formatTokens(call.output_tokens)} />
        <Field label={he.llm.cacheRead} value={formatTokens(call.cache_read_tokens)} />
        <Field label={he.common.cost} value={formatCost(call.cost_usd)} />
        <Field label={he.llm.latency} value={`${call.latency_ms} ms`} />
      </dl>
      {call.error && (
        <p lang="en" dir="ltr" className="mt-2 w-fit max-w-full text-bad">
          {clean(call.error)}
        </p>
      )}
      <Text label={he.llm.system} text={call.system_prompt} />
      <Text label={he.llm.prompt} text={call.prompt} />
      <Text label={he.llm.response} fromModel text={call.response} />
    </li>
  )
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-mono">
        <Ltr>{value}</Ltr>
      </dd>
    </div>
  )
}

function Text({ label, text, fromModel }: { label: string; text: string | null; fromModel?: boolean }) {
  return (
    <details className="mt-3">
      <summary className="cursor-pointer text-muted hover:text-ink">
        {label} <OriginalMark by={fromModel ? "model" : undefined} />
      </summary>
      {/* Focusable, so a long prompt can be scrolled from the keyboard */}
      <pre
        lang="en"
        dir="ltr"
        tabIndex={0}
        className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap rounded-control border border-rule bg-paper-3 p-3 font-mono text-xs"
      >
        {text ?? (
          <span lang="he" dir="rtl" className="block font-sans">
            {he.llm.notCaptured} (<English>LLM_CAPTURE_CONTENT=false</English>)
          </span>
        )}
      </pre>
    </details>
  )
}
