/**
 * The inventory (T-40) says what the regular page shows; this holds it to the page.
 * inventory-contract.json is written and checked by the backend
 * (tests/unit/domain/test_inventory_page_contract.py): full results, the sentences
 * made from them, and the status the inventory gives each block: full, a fund, a
 * valuation that doesn't fit (readable or not), with data missing, and stale.
 *
 * The page reads some figures from the stored results itself. For each block, those
 * figures are changed and the page is drawn again: it must change if the block is
 * "shown" without a sentence, and stay as it was if the block is "stored_not_shown".
 */
import { cleanup, screen } from "@testing-library/react"

import { StockPage } from "@/components/features/stock-page/stock-page"
import { ApiError } from "@/lib/api/client"
import { filingNews, recommendation, symbolTrackRecord } from "@/test/fixtures"
import contract from "@/test/inventory-contract.json"
import { fakeSymbolRepository, renderWithProviders } from "@/test/render"
import { stockAgents } from "@/test/stock-fixtures"
import {
  AgentResultSchema,
  ExplanationsSchema,
  InventorySchema,
  RecommendationSchema,
  type AgentResult,
  type InventoryBlock,
} from "@/types/api"

jest.mock("@/components/features/stocks/price-chart", () => ({
  PriceChart: () => <div data-testid="chart" />,
}))

beforeEach(() => {
  jest.useFakeTimers({ advanceTimers: true, now: new Date("2026-12-25T12:00:00Z") })
})
afterEach(() => jest.useRealTimers())

type State = keyof typeof contract

/** A different value of the same type, so the page still parses it. */
function changed(value: unknown): unknown {
  if (typeof value === "number") return value === 0 ? 1 : value * 0.5
  if (typeof value === "boolean") return !value
  if (Array.isArray(value)) return value.map(changed)
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([key, v]) => [key, changed(v)]))
  }
  if (typeof value !== "string") return value
  // Dates and the closed vocabularies stay valid
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value.replace(/^\d{4}/, "2020")
  const swaps: Record<string, string> = { bullish: "bearish", bearish: "neutral", neutral: "bullish" }
  const actions: Record<string, string> = { BUY: "SELL", SELL: "HOLD", HOLD: "BUY" }
  const review: Record<string, string> = { pass: "flag", flag: "fail", fail: "pass" }
  return swaps[value] ?? actions[value] ?? review[value] ?? `${value} CHANGED`
}

/** Change the values at a dot path, through objects and rows. */
function changeAt(node: unknown, path: string[]): unknown {
  if (Array.isArray(node)) return node.map((row) => changeAt(row, path))
  if (!node || typeof node !== "object") return node
  const [key, ...rest] = path as [string, ...string[]]
  if (!(key in node)) return node
  const value = (node as Record<string, unknown>)[key]
  return { ...node, [key]: rest.length ? changeAt(value, rest) : changed(value) }
}

async function draw(state: State, results: AgentResult[]) {
  const explanations = ExplanationsSchema.parse(contract[state].explanations)
  const stored = results.find((r) => r.agent_type === "recommendation")?.result
  const symbols = fakeSymbolRepository({
    getExplanations: async () => explanations,
    getResults: async () => results,
    getRecommendation: stored
      ? async () =>
          RecommendationSchema.parse({
            ...recommendation,
            ...stored,
            symbol: explanations.symbol,
            run_date: explanations.run_date,
            explanation: null,
          })
      : () => Promise.reject(new ApiError("not found", 404)),
    getOutcomes: async () => symbolTrackRecord,
    getFilingNews: async () => ({ ...filingNews, status: "off" as const, lines: [] }),
  })
  const { container } = renderWithProviders(<StockPage symbol={explanations.symbol} />, {
    symbols,
    agents: { getAll: async () => stockAgents },
  })
  await screen.findByRole("region", { name: "מה קורה עכשיו?" })
  await screen.findAllByText("מי אמר את זה")
  await jest.advanceTimersByTimeAsync(50)
  // Ids are generated per render
  const html = container.innerHTML.replace(/ (id|aria-labelledby|for|aria-describedby|aria-controls)="[^"]*"/g, "")
  const text = container.textContent ?? ""
  cleanup()
  return { html, text }
}

const rows = (state: State) => contract[state].results.map((row) => AgentResultSchema.parse(row))

// Figures another block shares: changing them would test that block instead
const SHARED = new Set(["recommendation.view:confidence", "recommendation.breakdown:agent_breakdown.confidence"])

function withChanged(state: State, block: InventoryBlock): AgentResult[] {
  return rows(state).map((row) =>
    row.agent_type === block.agent
      ? {
          ...row,
          result: block.figures
            .filter((path) => !SHARED.has(`${block.id}:${path}`))
            .reduce((result, path) => changeAt(result, path.split(".")) as typeof result, row.result),
        }
      : row,
  )
}

describe.each(Object.keys(contract) as State[])("%s page against the inventory", (state) => {
  const { blocks } = InventorySchema.parse(contract[state].inventory)
  const sentences = ExplanationsSchema.parse(contract[state].explanations).questions.flatMap((q) => q.sentences)
  const bySentence = new Set<string>(contract[state].by_sentence)

  it("shows every sentence the inventory relies on", async () => {
    const { text } = await draw(state, rows(state))
    const questions = state === "fund" ? ["now"] : null
    for (const sentence of sentences) {
      if (sentence.agent === null || (questions && !questions.some((q) => sentence.id.startsWith(`${q}.`)))) continue
      if (sentence.id.startsWith("fund.")) continue
      const filled = sentence.text.replace(/\{(\w+)\}/g, (_, key) => sentence.figures.find((f) => f.key === key)!.display)
      expect(text).toContain(filled)
    }
  })

  it("changes with the figures of a shown block, and not with a hidden one's", async () => {
    const before = (await draw(state, rows(state))).html
    const wrong: string[] = []
    for (const block of blocks) {
      const shownByResults = block.status === "shown" && !bySentence.has(block.id)
      if (!shownByResults && block.status !== "stored_not_shown") continue
      const changes = (await draw(state, withChanged(state, block))).html !== before
      if (changes !== shownByResults) wrong.push(`${block.id} is ${block.status}, page changed: ${changes}`)
    }
    expect(wrong).toEqual([])
  }, 120_000)
})
