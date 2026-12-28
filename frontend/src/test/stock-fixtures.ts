/**
 * The stock page's states. stock-fixtures.json was made by the backend's own
 * `explain_symbol` from invented results (AAPL and JPM are placeholders, FUND is no
 * real fund), so the sentences and figure keys are the API's.
 */
import {
  AgentResultSchema,
  ExplanationsSchema,
  RecommendationSchema,
  type AgentInfo,
  type AgentResult,
  type Explanations,
  type Recommendation,
} from "@/types/api"

import { recommendation } from "./fixtures"
import data from "./stock-fixtures.json"

export type StockState = keyof typeof data

export interface StockFixture {
  symbol: string
  explanations: Explanations
  results: AgentResult[]
  /** null: the API answers 404 (a fund) */
  recommendation: Recommendation | null
}

export function stockFixture(state: StockState): StockFixture {
  const explanations = ExplanationsSchema.parse(data[state].explanations)
  const results = data[state].results.map((row) => AgentResultSchema.parse(row))
  const stored = results.find((r) => r.agent_type === "recommendation")?.result
  return {
    symbol: explanations.symbol,
    explanations,
    results,
    recommendation: stored
      ? RecommendationSchema.parse({
          ...recommendation,
          ...stored,
          symbol: explanations.symbol,
          run_date: explanations.run_date,
          needs_review: [],
          compliance: { status: "pass", findings: [], original_reasoning: null },
          explanation: null,
        })
      : null,
  }
}

/** The registry's weights (GET /agents); five agents don't move the score. */
export const stockAgents: AgentInfo[] = Object.entries({
  financial_history: 20,
  valuation: 20,
  moat: 15,
  risk: 15,
  broad_analysis: 10,
  growth: 10,
  earnings: 5,
  institutional: 5,
  fundamentals: 0,
  technicals: 0,
  sentiment: 0,
  market_scanner: 0,
  outcome_review: 0,
  recommendation: 0,
}).map(([name, recommendation_weight]) => ({
  name,
  description: `${name} agent`,
  depends_on: [],
  recommendation_weight,
  refresh: { max_age_days: 0, on_new_report: false },
  profile: { provider: "anthropic", model: null, skills: [], use_llm: true },
}))
