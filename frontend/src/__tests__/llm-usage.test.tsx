import { screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { AgentRunsTable } from "@/components/features/agents/agent-runs-table"
import { LLMCallsList } from "@/components/features/llm/llm-calls-list"
import { ProviderQuotas } from "@/components/features/llm/provider-quotas"
import { UsageTable } from "@/components/features/llm/usage-table"
import type { LLMRepository, RunRepository } from "@/lib/api/repositories"
import { formatCost, formatTokens } from "@/lib/format"
import {
  completedRun,
  failedRun,
  llmCall,
  llmCalls,
  llmProviders,
  llmUsage,
} from "@/test/fixtures"
import { pending, renderWithProviders } from "@/test/render"

function llm(overrides: Partial<LLMRepository> = {}): LLMRepository {
  return {
    getUsage: jest.fn(async () => llmUsage),
    getRunCalls: jest.fn(async () => llmCalls),
    getProviders: jest.fn(async () => llmProviders),
    ...overrides,
  }
}

describe("UsageTable", () => {
  it("shows a skeleton while loading", () => {
    renderWithProviders(<UsageTable />, { llm: llm({ getUsage: () => pending() }) })
    expect(screen.getByLabelText("טוען נתוני שימוש")).toBeInTheDocument()
  })

  it("shows the error", async () => {
    const getUsage = jest.fn(async () => {
      throw new Error("backend down")
    })
    renderWithProviders(<UsageTable />, { llm: llm({ getUsage }) })
    expect(await screen.findByRole("alert")).toHaveTextContent("backend down")
  })

  it("shows an empty state", async () => {
    const getUsage = jest.fn(async () => ({ ...llmUsage, rows: [] }))
    renderWithProviders(<UsageTable />, { llm: llm({ getUsage }) })
    expect(await screen.findByText("לא היו פניות למודל בתקופה הזו.")).toBeInTheDocument()
  })

  it("renders totals and rows, and refetches when the grouping or period changes", async () => {
    const repo = llm()
    renderWithProviders(<UsageTable />, { llm: repo })

    const table = await screen.findByRole("table", { name: "שימוש במודלים" })
    expect(within(table).getByText("סיכונים")).toBeInTheDocument()
    expect(within(table).getByText("19,800")).toBeInTheDocument()
    expect(within(table).getByText("$0.0241")).toBeInTheDocument()
    expect(within(screen.getByLabelText("סיכומים")).getByText("$0.0288")).toBeInTheDocument()
    expect(repo.getUsage).toHaveBeenLastCalledWith(7, "agent")

    await userEvent.click(screen.getByRole("button", { name: "מודל" }))
    await userEvent.click(screen.getByRole("button", { name: "30 ימים" }))
    expect(repo.getUsage).toHaveBeenLastCalledWith(30, "model")
    await userEvent.click(screen.getByRole("button", { name: "ספק" }))
    expect(repo.getUsage).toHaveBeenLastCalledWith(30, "provider")
    expect(screen.getByRole("button", { name: "30 ימים" })).toHaveAttribute("aria-pressed", "true")
  })
})

describe("ProviderQuotas", () => {
  it("shows a skeleton while loading", () => {
    renderWithProviders(<ProviderQuotas />, { llm: llm({ getProviders: () => pending() }) })
    expect(screen.getByLabelText("טוען ספקים")).toBeInTheDocument()
  })

  it("shows the error", async () => {
    const getProviders = jest.fn(async () => {
      throw new Error("backend down")
    })
    renderWithProviders(<ProviderQuotas />, { llm: llm({ getProviders }) })
    expect(await screen.findByRole("alert")).toHaveTextContent("backend down")
  })

  it("shows an empty state", async () => {
    renderWithProviders(<ProviderQuotas />, { llm: llm({ getProviders: jest.fn(async () => []) }) })
    expect(await screen.findByText("לא הוגדר אף ספק מודלים.")).toBeInTheDocument()
  })

  it("lists chain steps first with today's use of each daily limit", async () => {
    renderWithProviders(<ProviderQuotas />, { llm: llm() })
    const list = await screen.findByRole("list", { name: "ספקי המודלים" })
    const cards = within(list).getAllByRole("listitem")
    expect(cards.map((c) => c.getAttribute("aria-label"))).toEqual(["gemini", "anthropic"])

    const gemini = within(list).getByRole("listitem", { name: "gemini" })
    expect(gemini).toHaveTextContent("מקום 1 בשרשרת")
    expect(gemini).toHaveTextContent("950 / 1,000")
    const meter = within(gemini).getByRole("meter", { name: "בקשות היום מתוך המכסה היומית" })
    expect(meter).toHaveAttribute("aria-valuenow", "95")
    // Claude has no free-tier limit: a count, no meter
    const claude = within(list).getByRole("listitem", { name: "anthropic" })
    expect(claude).toHaveTextContent("לא בשרשרת")
    expect(within(claude).queryByRole("meter")).not.toBeInTheDocument()
  })
})

describe("LLMCallsList", () => {
  it("drops hidden direction characters from a provider's error", async () => {
    const failed = { ...llmCall, status: "error" as const, error: "over \u202Equota\u202C" }
    renderWithProviders(<LLMCallsList runId="r1" />, { llm: llm({ getRunCalls: jest.fn(async () => [failed]) }) })
    expect((await screen.findByText(/over/)).textContent).toBe("over quota")
  })

  it("shows the prompts sent and the reply", async () => {
    const repo = llm()
    renderWithProviders(<LLMCallsList runId="r1" />, { llm: repo })

    const list = await screen.findByRole("list", { name: "פניות למודל" })
    expect(within(list).getByText("claude-haiku-4-5")).toBeInTheDocument()
    expect(within(list).getByText("anthropic").parentElement).toHaveTextContent("דרך anthropic")
    expect(within(list).getByText("financial_history@3f9a1c2b7d10")).toBeInTheDocument()
    expect(within(list).getByText(/five years of financial statements/)).toBeInTheDocument()
    expect(within(list).getByText(/"signal":"bullish"/)).toBeInTheDocument()
    expect(repo.getRunCalls).toHaveBeenCalledWith("r1")
  })

  it("says when content was not captured, and when there were no calls", async () => {
    const hidden = { ...llmCall, system_prompt: null, prompt: null, response: null }
    renderWithProviders(<LLMCallsList runId="r1" />, {
      llm: llm({ getRunCalls: jest.fn(async () => [hidden]) }),
    })
    expect(await screen.findAllByText(/התוכן לא נשמר/)).toHaveLength(3)

    renderWithProviders(<LLMCallsList runId="r2" />, {
      llm: llm({ getRunCalls: jest.fn(async () => []) }),
    })
    expect(await screen.findByText("בהרצה הזו לא הייתה פנייה למודל.")).toBeInTheDocument()
  })
})

describe("AgentRunsTable LLM columns", () => {
  it("links runs that called the model to their prompts and marks fallbacks", async () => {
    const withFallback = { ...failedRun, run_id: "r3", status: "completed" as const, llm_fallbacks: 1 }
    const repo: RunRepository = { getAll: jest.fn(async () => [completedRun, withFallback]), create: jest.fn() }
    renderWithProviders(<AgentRunsTable />, { runs: repo })

    const link = await screen.findByRole("link", { name: "1,850 / 96" })
    expect(link).toHaveAttribute("href", "/runs/r1")
    expect(screen.getByText("$0.0023")).toBeInTheDocument()
    expect(screen.getByText("גיבוי")).toBeInTheDocument()
  })

  it("says when a run reused a stored reply instead of calling the model", async () => {
    const reused = { ...completedRun, run_id: "r4", llm_calls: 0, input_tokens: 0, output_tokens: 0, llm_reused: 1 }
    const repo: RunRepository = { getAll: jest.fn(async () => [reused]), create: jest.fn() }
    renderWithProviders(<AgentRunsTable />, { runs: repo })

    expect(await screen.findByText("שמורה")).toBeInTheDocument()
    expect(screen.getByText("שימוש חוזר")).toBeInTheDocument()
  })
})

describe("LLM formatting", () => {
  it("formats costs and token counts", () => {
    expect(formatCost(0.00233)).toBe("$0.0023")
    expect(formatCost(1.5)).toBe("$1.50")
    expect(formatCost(null)).toBe("—")
    expect(formatTokens(123456)).toBe("123,456")
  })
})
