/**
 * The extended page's states, from the backend's own contract file: inventory-contract.json
 * holds invented results and the status the backend gives each block for them.
 */
import {
  AgentResultSchema,
  ExplanationsSchema,
  InventorySchema,
  type AgentResult,
  type Explanations,
  type Inventory,
  type InventoryBlock,
} from "@/types/api"

import contract from "./inventory-contract.json"

export type ExtendedState = keyof typeof contract
export const STATES = Object.keys(contract) as ExtendedState[]

export function inventoryFixture(state: ExtendedState): {
  inventory: Inventory
  results: AgentResult[]
  explanations: Explanations
} {
  return {
    explanations: ExplanationsSchema.parse(contract[state].explanations),
    inventory: InventorySchema.parse(contract[state].inventory),
    results: contract[state].results.map((row) => AgentResultSchema.parse(row)),
  }
}

export const REASONS: [reason: NonNullable<InventoryBlock["reason"]>, text: string][] = [
  ["provider_returned_nothing", "ספק הנתונים לא החזיר אותו"],
  ["not_in_plan", "תוכנית הנתונים הנוכחית לא כוללת אותו"],
  ["not_relevant", "לא רלוונטי לסוג ההשקעה הזה"],
  ["not_run", "הסוכן עוד לא שמר תוצאה למניה הזאת"],
  ["not_run_since_added", "הסוכן עוד לא רץ מאז שהתחלנו לשמור את הנתון"],
  ["unknown", "חסר, הסיבה לא ידועה"],
]

/** One block of each reason, over a full company: the "missing data" state. */
export function withMissing(inventory: Inventory, ids: string[]): Inventory {
  return {
    ...inventory,
    blocks: inventory.blocks.map((block) => {
      const at = ids.indexOf(block.id)
      if (at < 0) return block
      const [reason, reason_text] = REASONS[at % REASONS.length]!
      return { ...block, status: "missing", reason, reason_text, data_date: null }
    }),
  }
}

/** Five years with a year and a cell missing, and lists longer than the page keeps. Invented. */
export const HOSTILE_TITLE = '<img src=x onerror="alert(1)">Buy <b>now</b>'

const year = (y: number, scale: number) => ({
  year: String(y),
  revenue: 300e9 * scale,
  gross_profit: 130e9 * scale,
  net_income: y === 2023 ? -12e9 : 80e9 * scale,
  ebitda: 100e9 * scale,
  total_debt: 110e9,
  cash: y === 2025 ? null : 30e9 * scale,
  equity: 60e9,
  operating_cash_flow: 110e9 * scale,
  capex: -10e9,
  free_cash_flow: 100e9 * scale,
  gross_margin: 0.44,
  net_margin: y === 2023 ? -0.04 : 0.25,
  operating_margin: 0.3,
  return_on_equity: 1.5,
})

const EVIDENCE: Record<string, Record<string, unknown>> = {
  // 2024 is covered by no statement; newest first, as stored; a sixth year back is left out
  financial_history: {
    years: [year(2026, 1.3), year(2025, 1.2), year(2023, 1), year(2022, 0.9), year(2021, 0.8), year(2020, 0.7)],
  },
  growth: {
    estimates: [
      { period: "2028", revenue_avg: 500e9, eps_avg: null, analysts: 12 },
      { period: "2027", revenue_avg: 450e9, eps_avg: 7.5, analysts: 30 },
    ],
    revenue_growth: [{ year: "2026", growth: 0.064 }],
    documents: [{ source: "Earnings call transcript", date: "2026-10-30", quarter: 4, year: 2026 }],
  },
  earnings: {
    quarters: ["2026-10-30", "2026-07-30", "2026-04-30", "2026-01-30"].map((date, i) => ({
      date,
      eps_actual: 1.6 - i * 0.1,
      eps_estimated: i === 3 ? null : 1.5,
      surprise_pct: i === 3 ? null : 6.7 - i * 4,
    })),
    avg_3d_return_pct: 2.1,
  },
  sentiment: {
    headlines: [
      { title: HOSTILE_TITLE, publisher: "<script>Wire</script>", date: "2026-12-24", link: "javascript:alert(1)" },
      ...Array.from({ length: 11 }, (_, i) => ({
        title: `Headline number ${i + 1}`,
        publisher: "Example Wire",
        date: `2026-12-${String(20 - i).padStart(2, "0")}`,
        link: `https://news.example.com/${i + 1}`,
      })),
    ],
    insider_trades: [
      { date: "2026-12-01", name: "John Placeholder", role: "Officer", side: "sell", shares: 25_000, value: 5_200_000 },
      { date: "2026-11-02", name: "Jane Placeholder", role: null, side: "buy", shares: 1000, value: null },
    ],
  },
  institutional: {
    holders: ["Example Capital", "Sample Partners", "Placeholder Fund", "Fourth Holder"].map((name, i) => ({
      name,
      shares: 1.3e9 / (i + 1),
      change: i === 1 ? null : -1e7,
    })),
    ownership_trend: [{ date: "2026-09-30", investor: "Example Capital", shares: 1.3e9, change: 1e7 }],
  },
}

/** `full` above, `empty`: collected and nothing found, `old`: stored before evidence was kept. */
export function withEvidence(results: AgentResult[], state: "full" | "empty" | "old" = "full"): AgentResult[] {
  return results.map((row) => {
    const evidence = EVIDENCE[row.agent_type]
    if (!evidence) return row
    const empty = Object.fromEntries(Object.entries(evidence).map(([key, v]) => [key, Array.isArray(v) ? [] : v]))
    const stored = { full: evidence, empty, old: null }[state]
    return { ...row, result: { ...row.result, evidence: stored } }
  })
}
