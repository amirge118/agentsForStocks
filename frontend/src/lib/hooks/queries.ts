"use client"

/** TanStack Query v5 hooks — the only way components read or change server data. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createElement } from "react"

import { English } from "@/components/ui/bidi"

import { ApiError } from "@/lib/api/client"
import { useRepositories } from "@/lib/api/repository-context"
import type { RunFilters } from "@/lib/api/repositories"
import { toast } from "@/lib/hooks/use-toast"
import { he } from "@/lib/i18n/he"
import {
  OutcomeReviewResultSchema,
  type AgentResult,
  type Horizon,
  type PipelineRunRequest,
  type PriceRange,
  type SymbolOverview,
  type UsageGroup,
} from "@/types/api"

/** An API error message is the backend's English. */
const errorText = (error: Error) => createElement(English, null, error.message)

export const queryKeys = {
  symbols: ["symbols"] as const,
  agents: ["agents"] as const,
  recommendation: (symbol: string) => ["symbols", symbol, "recommendation"] as const,
  runs: (filters: RunFilters) => ["runs", filters] as const,
  llmUsage: (days: number, groupBy: UsageGroup) => ["llm", "usage", days, groupBy] as const,
  runLLMCalls: (runId: string) => ["llm", "runs", runId] as const,
  llmProviders: ["llm", "providers"] as const,
  agentResults: (symbol: string) => ["symbols", symbol, "results"] as const,
  explanations: (symbol: string) => ["symbols", symbol, "explanations"] as const,
  inventory: (symbol: string) => ["symbols", symbol, "inventory"] as const,
  scoreHistory: (symbol: string) => ["symbols", symbol, "results", "recommendation"] as const,
  prices: (symbol: string, range: PriceRange) => ["symbols", symbol, "prices", range] as const,
  symbolOutcomes: (symbol: string, horizon: Horizon) =>
    ["symbols", symbol, "outcomes", horizon] as const,
  filingNews: (symbol: string) => ["symbols", symbol, "filing-news"] as const,
  trackRecord: (horizon: Horizon) => ["outcomes", "track-record", horizon] as const,
}

/** The newest stored result of each agent (rows arrive newest first). */
export function latestPerAgent(rows: AgentResult[]): Map<string, AgentResult> {
  const latest = new Map<string, AgentResult>()
  for (const row of rows) if (!latest.has(row.agent_type)) latest.set(row.agent_type, row)
  return latest
}

export function useSymbols() {
  const { symbols } = useRepositories()
  return useQuery({ queryKey: queryKeys.symbols, queryFn: () => symbols.getAll() })
}

export function useAgents() {
  const { agents } = useRepositories()
  return useQuery({ queryKey: queryKeys.agents, queryFn: () => agents.getAll() })
}

export function useRecommendation(symbol: string) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.recommendation(symbol),
    queryFn: () => symbols.getRecommendation(symbol),
  })
}

/** The Hebrew sentences of the stock page. 404: the symbol was never analysed. */
export function useExplanations(symbol: string) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.explanations(symbol),
    queryFn: () => symbols.getExplanations(symbol),
    // A 404 is an answer: show it at once
    retry: (failures, error) => !(error instanceof ApiError && error.status === 404) && failures < 1,
  })
}

/** Every block of information about a stock and where it is. 404: never analysed. */
export function useInventory(symbol: string) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.inventory(symbol),
    queryFn: () => symbols.getInventory(symbol),
    retry: (failures, error) => !(error instanceof ApiError && error.status === 404) && failures < 1,
  })
}

/** The newest outcome_review result that holds a lesson, as the inventory picks it. */
export function useLessonsResult(symbol: string) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.agentResults(symbol),
    queryFn: () => symbols.getResults(symbol, { limit: 200 }),
    select: (rows: AgentResult[]) =>
      rows.find(
        (row) =>
          row.agent_type === "outcome_review" &&
          Array.isArray(row.result.lessons) &&
          row.result.lessons.length > 0,
      ) ?? null,
  })
}

/** The newest lesson outcome_review has stored; null when there is none yet. */
export function useLatestLesson(symbol: string) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.agentResults(symbol),
    queryFn: () => symbols.getResults(symbol, { limit: 200 }),
    select: latestLesson,
  })
}

function latestLesson(rows: AgentResult[]): string | null {
  for (const row of rows) {
    if (row.agent_type !== "outcome_review") continue
    const parsed = OutcomeReviewResultSchema.safeParse(row.result)
    if (!parsed.success || parsed.data.lessons.length === 0) continue
    return parsed.data.lessons.reduce((a, b) => (b.decision_date > a.decision_date ? b : a)).text
  }
  return null
}

export function useAgentResults(symbol: string) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.agentResults(symbol),
    queryFn: () => symbols.getResults(symbol, { limit: 200 }),
    select: latestPerAgent,
  })
}

/** Recommendation results over time, oldest first (one row per market day). */
export function useScoreHistory(symbol: string) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.scoreHistory(symbol),
    queryFn: () => symbols.getResults(symbol, { agent: "recommendation", limit: 250 }),
    select: (rows: AgentResult[]) => [...rows].sort((a, b) => a.run_date.localeCompare(b.run_date)),
  })
}

export function usePrices(symbol: string, range: PriceRange) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.prices(symbol, range),
    queryFn: () => symbols.getPrices(symbol, range),
    retry: false, // a 502 means the provider is down; the panel says so instead of spinning
  })
}

export function useRuns(filters: RunFilters = {}) {
  const { runs } = useRepositories()
  return useQuery({
    queryKey: queryKeys.runs(filters),
    queryFn: () => runs.getAll(filters),
    refetchInterval: 10_000, // runs progress in the background
  })
}

export function useLLMUsage(days: number, groupBy: UsageGroup) {
  const { llm } = useRepositories()
  return useQuery({
    queryKey: queryKeys.llmUsage(days, groupBy),
    queryFn: () => llm.getUsage(days, groupBy),
  })
}

export function useRunLLMCalls(runId: string) {
  const { llm } = useRepositories()
  return useQuery({
    queryKey: queryKeys.runLLMCalls(runId),
    queryFn: () => llm.getRunCalls(runId),
  })
}

export function useLLMProviders() {
  const { llm } = useRepositories()
  return useQuery({ queryKey: queryKeys.llmProviders, queryFn: () => llm.getProviders() })
}

/**
 * Add / remove / reorder watchlist symbols. Each change refreshes the overview the
 * watchlist table renders; failures surface as a destructive toast.
 */
export function useWatchlistMutations() {
  const { watchlist } = useRepositories()
  const queryClient = useQueryClient()
  const refresh = () => queryClient.invalidateQueries({ queryKey: queryKeys.symbols })
  const fail = (title: string) => (error: Error) => toast({ variant: "destructive", title, description: errorText(error) })
  return {
    add: useMutation({
      mutationFn: (symbol: string) => watchlist.add(symbol),
      onSuccess: async (item) => {
        await refresh()
        toast({ title: he.toasts.added(item.symbol), description: he.toasts.addedDetail })
      },
      onError: fail(he.toasts.addFailed),
    }),
    remove: useMutation({
      mutationFn: (symbol: string) => watchlist.remove(symbol),
      onSuccess: refresh,
      onError: fail(he.toasts.removeFailed),
    }),
    // Optimistic: the rows move at once (a drop or an arrow), and snap back if the API refuses
    reorder: useMutation({
      mutationFn: (symbols: string[]) => watchlist.reorder(symbols),
      onMutate: async (symbols: string[]) => {
        await queryClient.cancelQueries({ queryKey: queryKeys.symbols, exact: true })
        const previous = queryClient.getQueryData<SymbolOverview[]>(queryKeys.symbols)
        if (previous) {
          const bySymbol = new Map(previous.map((row) => [row.symbol, row]))
          const next = symbols.flatMap((symbol) => bySymbol.get(symbol) ?? [])
          queryClient.setQueryData(queryKeys.symbols, next)
        }
        return { previous }
      },
      onError: (error: Error, _symbols, context) => {
        if (context?.previous) queryClient.setQueryData(queryKeys.symbols, context.previous)
        fail(he.toasts.reorderFailed)(error)
      },
      onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.symbols, exact: true }),
    }),
  }
}

export function useStartPipelineRun() {
  const { runs } = useRepositories()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: PipelineRunRequest) => runs.create(request),
    onSuccess: async (accepted) => {
      await queryClient.invalidateQueries({ queryKey: ["runs"] })
      await queryClient.invalidateQueries({ queryKey: ["llm"] })
      await queryClient.invalidateQueries({ queryKey: queryKeys.symbols })
      toast({
        title: he.pipeline.started,
        description: he.pipeline.startedDetail(accepted.symbols.length, accepted.agents.length),
      })
    },
    onError: (error) => {
      toast({ variant: "destructive", title: he.pipeline.startFailed, description: errorText(error) })
    },
  })
}

export function useSymbolOutcomes(symbol: string, horizon: Horizon) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.symbolOutcomes(symbol, horizon),
    queryFn: () => symbols.getOutcomes(symbol, horizon),
  })
}

export function useSymbolFilingNews(symbol: string) {
  const { symbols } = useRepositories()
  return useQuery({
    queryKey: queryKeys.filingNews(symbol),
    queryFn: () => symbols.getFilingNews(symbol),
    retry: false, // a local service that is off stays off: say so at once
  })
}

export function useTrackRecord(horizon: Horizon) {
  const { outcomes } = useRepositories()
  return useQuery({
    queryKey: queryKeys.trackRecord(horizon),
    queryFn: () => outcomes.getTrackRecord(horizon),
  })
}
