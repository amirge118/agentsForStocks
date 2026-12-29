import { screen, within } from "@testing-library/react"

import { AnalysisStory } from "@/components/features/stocks/analysis-story"
import { ApiError } from "@/lib/api/client"
import type { AgentRepository, SymbolRepository } from "@/lib/api/repositories"
import { agentResults, recommendation } from "@/test/fixtures"
import { pending, renderWithProviders } from "@/test/render"

function symbols(over: Partial<SymbolRepository>): SymbolRepository {
  return {
    getAll: jest.fn(),
    getRecommendation: async () => recommendation,
    getExplanations: jest.fn(),
    getInventory: jest.fn(),
    getResults: async () => agentResults,
    getPrices: jest.fn(),
    getOutcomes: jest.fn(),
    getFilingNews: jest.fn(),
    ...over,
  }
}

const agents: AgentRepository = {
  getAll: async () =>
    ["technicals", "valuation", "moat", "risk", "earnings", "recommendation"].map((name) => ({
      name,
      description: `${name} agent`,
      depends_on: [],
      recommendation_weight: 10, refresh: { max_age_days: 0, on_new_report: false },
      profile: { provider: "anthropic", model: null, skills: [], use_llm: true },
    })),
}

describe("AnalysisStory", () => {
  it("shows a skeleton while loading", () => {
    renderWithProviders(<AnalysisStory symbol="AAPL" />, { symbols: symbols({ getRecommendation: () => pending() }), agents })
    expect(screen.getByLabelText("טוען את הניתוח")).toBeInTheDocument()
  })

  it("has no story to tell without a recommendation", async () => {
    const notFound = () => Promise.reject(new ApiError("not found", 404))
    renderWithProviders(<AnalysisStory symbol="MSFT" />, { symbols: symbols({ getRecommendation: notFound }), agents })
    expect(await screen.findByText(/עדיין אין קריאה למניה MSFT/)).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "חזרה אל MSFT" })).toHaveAttribute("href", "/symbols/MSFT")
  })

  it("introduces a single agent in the singular", async () => {
    const one = agentResults.filter((r) => r.agent_type === "technicals")
    renderWithProviders(<AnalysisStory symbol="AAPL" />, { symbols: symbols({ getResults: async () => one }), agents })
    expect(await screen.findByText(/^סוכן אחד קרא את הנתונים/)).toBeInTheDocument()
  })

  it("shows other errors as alerts", async () => {
    const broken = () => Promise.reject(new Error("results down"))
    renderWithProviders(<AnalysisStory symbol="AAPL" />, { symbols: symbols({ getResults: broken }), agents })
    expect(await screen.findByRole("alert")).toHaveTextContent("results down")
  })

  it("tells one act per analyst in pipeline order, then the disagreement, then the verdict", async () => {
    renderWithProviders(<AnalysisStory symbol="AAPL" />, { symbols: symbols({}), agents })

    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("קנייה, מכירה או החזקה של AAPL?")
    const acts = screen.getAllByRole("region", { name: /סוכן \d מתוך 5/ })
    expect(acts.map((a) => a.getAttribute("aria-label"))).toEqual([
      "ניתוח טכני, סוכן 1 מתוך 5",
      "הערכת שווי, סוכן 2 מתוך 5",
      "יתרון תחרותי, סוכן 3 מתוך 5",
      "סיכונים, סוכן 4 מתוך 5",
      "דוחות מול תחזיות, סוכן 5 מתוך 5",
    ])
    expect(screen.getByText("הניתוח נעשה בלי: תיאור העסק מהדוחות.")).toBeInTheDocument()
    expect(screen.getByText(/במבנה לא צפוי/)).toBeInTheDocument() // malformed earnings row
    expect(screen.getByRole("heading", { name: "לא כולם מסכימים." })).toBeInTheDocument()

    const verdict = screen.getByRole("region", { name: "ההחלטה" })
    expect(verdict).toHaveTextContent("קנייה BUY")
    expect(verdict).toHaveTextContent("+42.5")
    expect(verdict).toHaveTextContent(recommendation.explanation!.text)
    expect(verdict).toHaveTextContent(recommendation.reasoning)
    expect(screen.getByText(/ולא ייעוץ השקעות/)).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "כל הנתונים על AAPL" })).toHaveAttribute("href", "/symbols/AAPL")
  })

  it("says what each analyst did to the score, and keeps a running total beside the acts", async () => {
    renderWithProviders(<AnalysisStory symbol="AAPL" />, { symbols: symbols({}), agents })

    const moat = await screen.findByRole("region", { name: "יתרון תחרותי, סוכן 3 מתוך 5" })
    expect(moat).toHaveTextContent("תרם +12.0, והציון עכשיו +12.0.")
    expect(screen.getByRole("region", { name: "סיכונים, סוכן 4 מתוך 5" })).toHaveTextContent(
      "תרם -6.0, והציון עכשיו +6.0.",
    )
    expect(screen.getByRole("region", { name: "ניתוח טכני, סוכן 1 מתוך 5" })).toHaveTextContent(
      "לא נספר בציון.",
    )

    // No IntersectionObserver in jsdom: the aside shows the whole tally, as it does without JS
    const aside = screen.getByRole("complementary", { name: "ציון מצטבר" })
    expect(within(aside).getByRole("meter", { name: "ציון מצטבר" })).toHaveAttribute("aria-valuenow", "6")
    expect(within(aside).getByText("יתרון תחרותי").nextSibling).toHaveTextContent("+12.0")
  })
})
