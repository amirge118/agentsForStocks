/**
 * Data access, one repository per domain (repository pattern). Hooks depend on
 * these interfaces, so tests can substitute in-memory implementations.
 */
import { z } from "zod"

import {
  AgentInfoSchema,
  AgentResultSchema,
  AgentRunSchema,
  LLMCallSchema,
  LLMProviderSchema,
  LLMUsageReportSchema,
  PipelineRunAcceptedSchema,
  ExposureSchema,
  PerformanceSchema,
  SectorTargetSchema,
  PortfolioSchema,
  PriceHistorySchema,
  RecommendationSchema,
  SymbolOverviewSchema,
  WatchlistItemSchema,
  SymbolFilingNewsSchema,
  SymbolTrackRecordSchema,
  TrackRecordReportSchema,
  TransactionSchema,
  type AgentInfo,
  type AgentResult,
  type AgentRun,
  type LLMCall,
  type LLMProvider,
  type LLMUsageReport,
  type PipelineRunAccepted,
  type PipelineRunRequest,
  type Exposure,
  type Performance,
  type SectorTarget,
  type SectorTargetIn,
  type Portfolio,
  type PriceHistory,
  type PriceRange,
  type Recommendation,
  type RunStatus,
  type Horizon,
  type SymbolOverview,
  type SymbolFilingNews,
  type SymbolTrackRecord,
  type TrackRecordReport,
  type Transaction,
  type TransactionIn,
  type UsageGroup,
  type WatchlistItem,
} from "@/types/api"

import { del, get, post, put } from "./client"

export interface SymbolRepository {
  getAll(): Promise<SymbolOverview[]>
  getRecommendation(symbol: string): Promise<Recommendation>
  getResults(symbol: string, filters?: { agent?: string; runDate?: string; limit?: number }): Promise<AgentResult[]>
  getPrices(symbol: string, range: PriceRange): Promise<PriceHistory>
  getOutcomes(symbol: string, horizon: Horizon): Promise<SymbolTrackRecord>
  getFilingNews(symbol: string): Promise<SymbolFilingNews>
}

export interface OutcomeRepository {
  getTrackRecord(horizon: Horizon): Promise<TrackRecordReport>
}

export interface WatchlistRepository {
  getAll(): Promise<WatchlistItem[]>
  add(symbol: string): Promise<WatchlistItem>
  remove(symbol: string): Promise<void>
  reorder(symbols: string[]): Promise<WatchlistItem[]>
}

export interface PortfolioRepository {
  get(): Promise<Portfolio>
  getPerformance(): Promise<Performance>
  getExposure(): Promise<Exposure>
  setSectorTargets(targets: SectorTargetIn[]): Promise<SectorTarget[]>
  getTransactions(): Promise<Transaction[]>
  addTransaction(body: TransactionIn): Promise<Transaction>
  updateTransaction(id: number, body: TransactionIn): Promise<Transaction>
  deleteTransaction(id: number): Promise<void>
}

export interface AgentRepository {
  getAll(): Promise<AgentInfo[]>
}

export interface RunFilters {
  symbol?: string
  status?: RunStatus
  pipelineRunId?: string
  hideSkipped?: boolean
  limit?: number
}

export interface RunRepository {
  getAll(filters?: RunFilters): Promise<AgentRun[]>
  create(request: PipelineRunRequest): Promise<PipelineRunAccepted>
}

export interface LLMRepository {
  getUsage(days: number, groupBy: UsageGroup): Promise<LLMUsageReport>
  getRunCalls(runId: string): Promise<LLMCall[]>
  getProviders(): Promise<LLMProvider[]>
}

export const symbolRepository: SymbolRepository = {
  getAll: () => get("/symbols", z.array(SymbolOverviewSchema)),
  getRecommendation: (symbol) =>
    get(`/symbols/${encodeURIComponent(symbol)}/recommendation`, RecommendationSchema),
  getResults: (symbol, filters = {}) =>
    get(`/symbols/${encodeURIComponent(symbol)}/results`, z.array(AgentResultSchema), {
      agent: filters.agent,
      run_date: filters.runDate,
      limit: filters.limit,
    }),
  getPrices: (symbol, range) =>
    get(`/symbols/${encodeURIComponent(symbol)}/prices`, PriceHistorySchema, { range }),
  getOutcomes: (symbol, horizon) =>
    get(`/symbols/${encodeURIComponent(symbol)}/outcomes`, SymbolTrackRecordSchema, { horizon }),
  getFilingNews: (symbol) =>
    get(`/symbols/${encodeURIComponent(symbol)}/filing-news`, SymbolFilingNewsSchema),
}

export const outcomeRepository: OutcomeRepository = {
  getTrackRecord: (horizon) => get("/outcomes/track-record", TrackRecordReportSchema, { horizon }),
}

export const watchlistRepository: WatchlistRepository = {
  getAll: () => get("/watchlist", z.array(WatchlistItemSchema)),
  add: (symbol) => post("/watchlist", WatchlistItemSchema, { symbol }),
  remove: (symbol) => del(`/watchlist/${encodeURIComponent(symbol)}`, z.undefined()),
  reorder: (symbols) => put("/watchlist/order", z.array(WatchlistItemSchema), { symbols }),
}

export const agentRepository: AgentRepository = {
  getAll: () => get("/agents", z.array(AgentInfoSchema)),
}

export const runRepository: RunRepository = {
  getAll: (filters = {}) =>
    get("/runs", z.array(AgentRunSchema), {
      symbol: filters.symbol,
      status: filters.status,
      pipeline_run_id: filters.pipelineRunId,
      hide_skipped: filters.hideSkipped,
      limit: filters.limit,
    }),
  create: (request) => post("/pipeline/runs", PipelineRunAcceptedSchema, request),
}

export const llmRepository: LLMRepository = {
  getUsage: (days, groupBy) =>
    get("/llm/usage", LLMUsageReportSchema, { days, group_by: groupBy }),
  getRunCalls: (runId) =>
    get(`/runs/${encodeURIComponent(runId)}/llm-calls`, z.array(LLMCallSchema)),
  getProviders: () => get("/llm/providers", z.array(LLMProviderSchema)),
}

export const portfolioRepository: PortfolioRepository = {
  get: () => get("/portfolio", PortfolioSchema),
  getPerformance: () => get("/portfolio/performance", PerformanceSchema),
  getExposure: () => get("/portfolio/exposure", ExposureSchema),
  setSectorTargets: (targets) => put("/portfolio/sector-targets", z.array(SectorTargetSchema), targets),
  getTransactions: () => get("/portfolio/transactions", z.array(TransactionSchema)),
  addTransaction: (body) => post("/portfolio/transactions", TransactionSchema, body),
  updateTransaction: (id, body) => put(`/portfolio/transactions/${id}`, TransactionSchema, body),
  deleteTransaction: (id) => del(`/portfolio/transactions/${id}`, z.undefined()),
}
