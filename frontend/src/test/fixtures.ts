import type {
  Exposure,
  Performance,
  Portfolio,
  Position,
  Transaction,
  AgentResult,
  AgentRun,
  LLMCall,
  LLMProvider,
  LLMUsageReport,
  PriceHistory,
  Recommendation,
  SymbolFilingNews,
  SymbolOverview,
  SymbolTrackRecord,
  TrackRecordReport,
} from "@/types/api"

export const recommendation: Recommendation = {
  symbol: "AAPL",
  run_date: "2026-10-23",
  updated_at: "2026-10-23T22:30:00Z",
  action: "BUY",
  signal: "bullish",
  confidence: 72,
  weighted_score: 42.5,
  reasoning: "Wide moat and accelerating services growth",
  summary: "RECOMMENDATION: BUY",
  agents_available: 7,
  agents_missing: ["institutional"],
  needs_review: [],
  risk_override_applied: false,
  compliance: { status: "pass", findings: [], original_reasoning: null },
  disclaimer: "This is an automated analysis for informational purposes only and is not investment advice.",
  agent_breakdown: [
    { agent: "moat", signal: "bullish", confidence: 80, weight: 15, contribution: 12, reasoning: "brand", needs_review: false },
    { agent: "risk", signal: "bearish", confidence: 40, weight: 15, contribution: -6, reasoning: "litigation", needs_review: false },
    { agent: "institutional", signal: "missing", confidence: 0, weight: 5, contribution: 0, reasoning: "", needs_review: false },
  ],
}

export const overview: SymbolOverview[] = [
  { symbol: "AAPL", recommendation },
  { symbol: "MSFT", recommendation: null },
]

export const completedRun: AgentRun = {
    run_id: "r1", pipeline_run_id: "p1", agent_type: "financial_history", symbol: "AAPL",
    run_date: "2026-10-23", status: "completed", error: null,
    started_at: "2026-10-23T22:30:00Z", finished_at: "2026-10-23T22:30:05Z",
    fetch_ms: 1200, analyze_ms: 3400, llm_calls: 1, input_tokens: 1850, output_tokens: 96,
    cost_usd: 0.00233, llm_fallbacks: 0, llm_reused: 0,
}
export const failedRun: AgentRun = {
    run_id: "r2", pipeline_run_id: "p1", agent_type: "moat", symbol: "AAPL",
    run_date: "2026-10-23", status: "failed", error: "provider down",
    started_at: "2026-10-23T22:31:00Z", finished_at: "2026-10-23T22:31:02Z",
    fetch_ms: null, analyze_ms: null, llm_calls: 0, input_tokens: 0, output_tokens: 0,
    cost_usd: null, llm_fallbacks: 0, llm_reused: 0,
}
export const runs: AgentRun[] = [completedRun, failedRun]

export const llmUsage: LLMUsageReport = {
  since: "2026-10-16T22:30:00Z",
  group_by: "agent",
  rows: [
    {
      key: "risk", calls: 9, errors: 1, input_tokens: 19800, output_tokens: 860,
      cache_read_tokens: 0, cache_write_tokens: 0, cost_usd: 0.0241, avg_latency_ms: 1840,
    },
    {
      key: "technicals", calls: 9, errors: 0, input_tokens: 1210, output_tokens: 700,
      cache_read_tokens: 0, cache_write_tokens: 0, cost_usd: 0.0047, avg_latency_ms: 910,
    },
  ],
  total_calls: 18,
  total_input_tokens: 21010,
  total_output_tokens: 1560,
  total_cost_usd: 0.0288,
}

export const llmCall: LLMCall = {
    call_id: "c1", created_at: "2026-10-23T22:30:03Z", pipeline_run_id: "p1", run_id: "r1",
    agent: "financial_history", symbol: "AAPL", provider: "anthropic", model: "claude-haiku-4-5",
    prompt_name: "financial_history", prompt_version: "3f9a1c2b7d10", status: "ok",
    stop_reason: "end_turn", error: null, latency_ms: 1420, input_tokens: 1850,
    output_tokens: 96, cache_read_tokens: 0, cache_write_tokens: 0, cost_usd: 0.00233,
    system_prompt: "You are a financial analyst reviewing five years of financial statements.",
    prompt: "Symbol: AAPL\nRevenue CAGR: +8.1%",
    response: '{"signal":"bullish","confidence":72,"reasoning":"Steady growth"}',
}
export const llmCalls: LLMCall[] = [llmCall]

export const gemini: LLMProvider = {
  name: "gemini", model: "gemini-3.5-flash-lite", structured_mode: "json_schema",
  chain_position: 1, rpm: 10, tpm: 250000, rpd: 1000, tpd: null,
  day_start: "2026-10-23T07:00:00Z", day_requests: 950, day_tokens: 410000,
}
export const claude: LLMProvider = {
  name: "anthropic", model: "claude-haiku-4-5", structured_mode: "native",
  chain_position: null, rpm: null, tpm: null, rpd: null, tpd: null,
  day_start: "2026-10-23T00:00:00Z", day_requests: 12, day_tokens: 30000,
}
export const llmProviders: LLMProvider[] = [claude, gemini]

const stats = (
  daily_rows: number,
  calls: number,
  hits: number,
  periods: number,
  hit_rate: number | null = null,
  mean_alpha_captured: number | null = null,
) => ({ daily_rows, calls, hits, periods, hit_rate, mean_alpha_captured })

// The recommendation has enough independent calls for rates; financial_history doesn't
export const trackRecord: TrackRecordReport = {
  horizon: 20, since: null, settled: 12, pending: 4, unavailable: 1,
  agents: [
    {
      agent: "recommendation",
      overall: stats(410, 36, 24, 9, 2 / 3, 0.0123),
      by_signal: [
        { key: "bullish", ...stats(300, 30, 30, 9, 1, 0.025) },
        { key: "bearish", ...stats(110, 6, 0, 4) },
      ],
      by_confidence: [
        { key: "60-80", ...stats(260, 31, 20, 8, 20 / 31, 0.004) },
        { key: "80-100", ...stats(150, 5, 4, 3) },
      ],
    },
    {
      agent: "financial_history",
      overall: stats(48, 9, 6, 3),
      by_signal: [{ key: "neutral", ...stats(48, 9, 6, 3) }],
      by_confidence: [{ key: "40-60", ...stats(48, 9, 6, 3) }],
    },
  ],
}

export const symbolTrackRecord: SymbolTrackRecord = {
  symbol: "AAPL", horizon: 20, pending: 2,
  overall: stats(3, 2, 1, 2),
  calls: [
    {
      decision_date: "2026-09-30", exit_date: "2026-10-28", signal: "bearish", confidence: 58,
      raw_return: 0.031, benchmark_return: 0.012, alpha: 0.019, hit: false, benchmark: "SPY",
      counted: true,
    },
    {
      decision_date: "2026-09-02", exit_date: "2026-10-01", signal: "bullish", confidence: 70,
      raw_return: 0.035, benchmark_return: 0.011, alpha: 0.024, hit: true, benchmark: "SPY",
      counted: false,
    },
    {
      decision_date: "2026-09-01", exit_date: "2026-09-30", signal: "bullish", confidence: 72,
      raw_return: 0.041, benchmark_return: 0.013, alpha: 0.028, hit: true, benchmark: "SPY",
      counted: true,
    },
  ],
}
export const priceHistory: PriceHistory = {
  symbol: "AAPL",
  range: "6M",
  bars: [
    { date: "2026-10-21", open: 228, high: 231, low: 227, close: 230, volume: 5e7, sma20: 226, sma50: 220, rsi14: 58 },
    { date: "2026-10-22", open: 230, high: 233, low: 229, close: 232.5, volume: 4.8e7, sma20: 226.5, sma50: 220.4, rsi14: 61 },
    { date: "2026-10-23", open: 232, high: 236, low: 231, close: 235, volume: 6.1e7, sma20: 227.1, sma50: 220.9, rsi14: 66 },
  ],
}

const resultRow = (agent_type: string, result: Record<string, unknown>, run_date = "2026-10-23"): AgentResult => ({
  agent_type,
  symbol: "AAPL",
  run_date,
  run_id: `${agent_type}-${run_date}`,
  updated_at: `${run_date}T22:30:00Z`,
  result,
})

const base = (signal: string, confidence: number, reasoning: string) => ({
  signal,
  confidence,
  reasoning,
  summary: `${signal} ${confidence}`,
  data_gaps: [],
  contract_violations: [],
})

/** Newest first, as /symbols/{symbol}/results returns them */
export const agentResults: AgentResult[] = [
  resultRow("recommendation", { ...recommendation, weighted_score: 42.5, action: "BUY" }),
  resultRow("valuation", {
    ...base("bullish", 70, "Trades below the DCF base case"),
    dcf: { bear: 2.6e12, base: 3.9e12, bull: 5.1e12 },
    earnings_power_value: 1.4e12,
    ev_ebitda_value: null,
    avg_intrinsic_value: 3.65e12,
    margin_of_safety: 0.12,
    market_cap: 3.26e12,
    growth_rate: 0.158,
    discount_rate: 0.097,
    implied_growth: 0.135,
  }),
  resultRow("technicals", {
    ...base("bullish", 64, "Trend and momentum agree"),
    strategies: { trend: 0.6, mean_rev: -0.2, momentum: 0.5, volatility: 0.1, stat_arb: 0 },
    composite: 0.31,
  }),
  resultRow("risk", {
    ...base("bearish", 40, "Litigation"),
    debt_to_equity: 1.8,
    current_ratio: 0.9,
    beta: 1.2,
    risk_keywords: ["litigation"],
  }),
  resultRow("moat", {
    ...base("bullish", 80, "Brand"),
    data_gaps: ["edgar"],
    needs_review: ["model unavailable for 1 judgement: a rule-based fallback was used"],
    contract_violations: ["bullish without a moat"],
  }),
  resultRow("earnings", { signal: "neutral" }), // malformed: no confidence / reasoning
  resultRow("moat", base("neutral", 10, "older run"), "2026-10-22"),
  resultRow("recommendation", { ...recommendation, weighted_score: 3, action: "HOLD" }, "2026-10-22"),
  resultRow("recommendation", { ...recommendation, weighted_score: -20, action: "SELL" }, "2026-10-21"),
]

export const msftPosition: Position = {
  symbol: "MSFT",
  shares: 10,
  avg_cost: 500.1,
  cost_basis: 5001,
  realised_pnl: 0,
  dividends: 0,
  price: 520,
  price_as_of: "2026-11-13",
  price_stale: false,
  value: 5200,
  unrealised_pnl: 199,
  unrealised_pct: 3.979,
  day_change: 100,
  weight: 52,
}

export const portfolio: Portfolio = {
  cash: 4999,
  holdings_value: 5200,
  total_value: 10199,
  unrealised_pnl: 199,
  day_change: 100,
  day_change_pct: 0.99,
  cost_basis: 5001,
  deposited: 10000,
  transferred_in: 0,
  realised_pnl: 0,
  dividends: 0,
  fees: 1,
  unpriced: [],
  positions: [msftPosition],
}

export const transactions: Transaction[] = [
  {
    id: 2,
    trade_date: "2026-11-03",
    kind: "BUY",
    symbol: "MSFT",
    shares: 10,
    price: 500,
    fee: 1,
    amount: null,
    note: null,
    created_at: "2026-11-03T10:00:00Z",
  },
  {
    id: 1,
    trade_date: "2026-11-02",
    kind: "DEPOSIT",
    symbol: null,
    shares: null,
    price: null,
    fee: 0,
    amount: 10000,
    note: "opening cash",
    created_at: "2026-11-02T10:00:00Z",
  },
]

export const performance: Performance = {
  benchmark: "SPY",
  since: "2026-11-02",
  total_return_pct: 1.99,
  benchmark_return_pct: 1,
  week_start: null,
  week_change: 150,
  week_change_pct: 1.5,
  gainers: [{ symbol: "MSFT", change: 99, change_pct: 1.94 }],
  losers: [],
  series: [
    { day: "2026-11-02", value: 10000, flow: 10000, index: 1, benchmark: 1.002 },
    { day: "2026-11-03", value: 10050, flow: 0, index: 1.005, benchmark: 1.006 },
    { day: "2026-11-04", value: 10199, flow: 0, index: 1.0199, benchmark: 1.01 },
  ],
}

export const exposure: Exposure = {
  sectors: [
    { sector: "Technology", value: 5200, weight: 50.99, target: 40, drift: 10.99, symbols: ["MSFT"] },
    { sector: "Energy", value: 0, weight: 0, target: 10, drift: -10, symbols: [] },
    { sector: "Cash", value: 4999, weight: 49.01, target: null, drift: null, symbols: [] },
  ],
  risk: {
    largest_symbol: "MSFT",
    largest_weight: 50.99,
    cash_weight: 49.01,
    beta: 0.91,
    beta_coverage: 100,
    together: [{ first: "MSFT", second: "QQQ", correlation: 0.87, sessions: 60 }],
  },
  actions: [{ action: "SELL", value: 5200, weight: 50.99, symbols: ["MSFT"] }],
  changed: [{ symbol: "MSFT", action: "SELL", previous: "HOLD", run_date: "2026-11-13" }],
}

export const filingNews: SymbolFilingNews = {
  symbol: "AAPL", status: "ready", since: "2026-02-23", checked_at: "2026-10-23T12:00:00Z", unconfirmed: 1,
  lines: [1, 2, 3, 4, 5, 6].map((n) => ({
    date: `2026-09-0${n}`, form: "8-K", text: `New fact number ${n}.`, quotes: [`words of the filing ${n}`],
    url: `https://www.sec.gov/Archives/${n}.htm`,
  })),
}
