"use client"

/** TanStack Query v5 hooks — the only way components read or change server data. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useRepositories } from "@/lib/api/repository-context"
import type { RunFilters } from "@/lib/api/repositories"
import { toast } from "@/lib/hooks/use-toast"
import type {
  AgentResult,
  Horizon,
  PipelineRunRequest,
  PriceRange,
  SectorTargetIn,
  SymbolOverview,
  TransactionIn,
  UsageGroup,
} from "@/types/api"

export const queryKeys = {
  symbols: ["symbols"] as const,
  agents: ["agents"] as const,
  recommendation: (symbol: string) => ["symbols", symbol, "recommendation"] as const,
  runs: (filters: RunFilters) => ["runs", filters] as const,
  llmUsage: (days: number, groupBy: UsageGroup) => ["llm", "usage", days, groupBy] as const,
  runLLMCalls: (runId: string) => ["llm", "runs", runId] as const,
  llmProviders: ["llm", "providers"] as const,
  agentResults: (symbol: string) => ["symbols", symbol, "results"] as const,
  scoreHistory: (symbol: string) => ["symbols", symbol, "results", "recommendation"] as const,
  prices: (symbol: string, range: PriceRange) => ["symbols", symbol, "prices", range] as const,
  symbolOutcomes: (symbol: string, horizon: Horizon) =>
    ["symbols", symbol, "outcomes", horizon] as const,
  filingNews: (symbol: string) => ["symbols", symbol, "filing-news"] as const,
  trackRecord: (horizon: Horizon) => ["outcomes", "track-record", horizon] as const,
  portfolio: ["portfolio"] as const,
  transactions: ["portfolio", "transactions"] as const,
  performance: ["portfolio", "performance"] as const,
  exposure: ["portfolio", "exposure"] as const,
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
  const fail = (title: string) => (error: Error) => toast({ variant: "destructive", title, description: error.message })
  return {
    add: useMutation({
      mutationFn: (symbol: string) => watchlist.add(symbol),
      onSuccess: async (item) => {
        await refresh()
        toast({ title: `${item.symbol} added`, description: "It is analysed in the next daily run, or run it now." })
      },
      onError: fail("Could not add the symbol"),
    }),
    remove: useMutation({
      mutationFn: (symbol: string) => watchlist.remove(symbol),
      onSuccess: refresh,
      onError: fail("Could not remove the symbol"),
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
        fail("Could not reorder the watchlist")(error)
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
        title: "Pipeline started",
        description: `${accepted.symbols.length} symbols · ${accepted.agents.length} agents`,
      })
    },
    onError: (error) => {
      toast({ variant: "destructive", title: "Could not start pipeline", description: error.message })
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

/** The portfolio at today's prices; quotes refresh every minute while the page is open. */
export function usePortfolio() {
  const { portfolio } = useRepositories()
  return useQuery({
    queryKey: queryKeys.portfolio,
    queryFn: () => portfolio.get(),
    refetchInterval: 60_000,
  })
}

/** Value over time, the week and its movers; the last point moves with the live prices. */
export function usePerformance() {
  const { portfolio } = useRepositories()
  return useQuery({
    queryKey: queryKeys.performance,
    queryFn: () => portfolio.getPerformance(),
    refetchInterval: 60_000,
  })
}

/** Sectors against their targets, the risk readings and the agents' calls on the holdings. */
export function useExposure() {
  const { portfolio } = useRepositories()
  return useQuery({
    queryKey: queryKeys.exposure,
    queryFn: () => portfolio.getExposure(),
    refetchInterval: 60_000,
  })
}

/** Replace the sector targets; a sector left out has none after. */
export function useSectorTargets() {
  const { portfolio } = useRepositories()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (targets: SectorTargetIn[]) => portfolio.setSectorTargets(targets),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.exposure }),
    onError: (error: Error) =>
      toast({ variant: "destructive", title: "Could not save the targets", description: error.message }),
  })
}

export function useTransactions() {
  const { portfolio } = useRepositories()
  return useQuery({ queryKey: queryKeys.transactions, queryFn: () => portfolio.getTransactions() })
}

/**
 * Record, change or remove a ledger entry. The API refuses one that breaks the ledger
 * (selling shares not held, spending cash not there) and says why; that reason is the
 * error shown. A symbol bought joins the watchlist, so the overview refreshes too.
 */
export function usePortfolioMutations() {
  const { portfolio } = useRepositories()
  const queryClient = useQueryClient()
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: queryKeys.portfolio })
    await queryClient.invalidateQueries({ queryKey: queryKeys.symbols })
  }
  const fail = (title: string) => (error: Error) => toast({ variant: "destructive", title, description: error.message })
  return {
    add: useMutation({
      mutationFn: (body: TransactionIn) => portfolio.addTransaction(body),
      onSuccess: refresh,
      onError: fail("Could not record the transaction"),
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: number; body: TransactionIn }) => portfolio.updateTransaction(id, body),
      onSuccess: refresh,
      onError: fail("Could not change the transaction"),
    }),
    remove: useMutation({
      mutationFn: (id: number) => portfolio.deleteTransaction(id),
      onSuccess: refresh,
      onError: fail("Could not delete the transaction"),
    }),
  }
}
