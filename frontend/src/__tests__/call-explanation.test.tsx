import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { WatchlistTable } from "@/components/features/dashboard/watchlist-table"
import { CallMarker, CallWithReasoning, NO_EXPLANATION } from "@/components/features/stocks/call-explanation"
import { AnalysisStory } from "@/components/features/stocks/analysis-story"
import { RecommendationCard } from "@/components/features/stocks/recommendation-card"
import type { SymbolRepository } from "@/lib/api/repositories"
import { recommendation } from "@/test/fixtures"
import { renderWithProviders } from "@/test/render"
import { RecommendationSchema, type CallExplanation, type ReasonCode, type Recommendation } from "@/types/api"

function why(code: ReasonCode, text = `sentence for ${code}`): CallExplanation {
  return { code, score_action: "HOLD", against_score: false, analysts_reported: 7, text }
}

function symbols(rec: Recommendation): SymbolRepository {
  return {
    getAll: async () => [{ symbol: rec.symbol, recommendation: rec }],
    getRecommendation: async () => rec,
    getResults: async () => [],
    getPrices: jest.fn(),
    getOutcomes: jest.fn(),
  }
}

const broken: Recommendation = { ...recommendation, action: null, weighted_score: null, explanation: null }

describe("CallWithReasoning", () => {
  it.each(["thin_evidence", "rule", "risk_cap", "model"] as const)("shows the %s sentence, then the reasoning", (code) => {
    const { container } = render(<CallWithReasoning explanation={why(code)} reasoning="Because." />)
    expect(container).toHaveTextContent(`sentence for ${code}Because.`)
  })

  it("renders the model's reasoning as text, never as markup", () => {
    const { container } = render(<CallWithReasoning explanation={why("model")} reasoning={'<img src=x onerror="x">'} />)
    expect(screen.getByText('<img src=x onerror="x">')).toBeInTheDocument()
    expect(container.querySelector("img")).toBeNull()
  })

  it("says so when there is no explanation", () => {
    render(<CallWithReasoning explanation={null} reasoning="Because." />)
    expect(screen.getByText(NO_EXPLANATION)).toBeInTheDocument()
  })
})

describe("CallMarker", () => {
  it.each([
    ["thin_evidence", "Why? Thin data"],
    ["risk_cap", "Why? Risk cap"],
    ["model", "Why? Model’s call"],
  ] as const)("opens the %s sentence on click", async (code, label) => {
    render(<CallMarker explanation={why(code)} reasoning="Because." />)
    expect(screen.getByText(`sentence for ${code}`)).not.toBeVisible()

    await userEvent.click(screen.getByText(label))

    expect(screen.getByText(`sentence for ${code}`)).toBeVisible()
    // Only the model's sentence introduces the reasoning
    expect(screen.queryByText("Because.") !== null).toBe(code === "model")
  })

  it.each([why("rule"), null])("marks nothing for %o", (explanation) => {
    const { container } = render(<CallMarker explanation={explanation} reasoning="Because." />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe("a call on the dashboard", () => {
  it("is explained on the stock page", async () => {
    renderWithProviders(<RecommendationCard symbol="AAPL" />, { symbols: symbols(recommendation) })
    expect(await screen.findByText(recommendation.explanation!.text)).toBeInTheDocument()
  })

  it.each([
    ["risk_cap", false],
    ["rule", true],
    ["model", true],
    ["thin_evidence", true],
  ] as const)("with a %s code and the cap applied, shows the override box: %s", async (code, boxed) => {
    const rec = { ...recommendation, risk_override_applied: true, explanation: why(code) }
    renderWithProviders(<RecommendationCard symbol="AAPL" />, { symbols: symbols(rec) })
    expect(await screen.findByText(`sentence for ${code}`)).toBeInTheDocument()
    expect(screen.queryByText(/^Risk override applied/) !== null).toBe(boxed)
  })

  it.each([
    ["risk_cap", false],
    ["model", true],
  ] as const)("in the story, with a %s code and the cap applied, shows the override line: %s", async (code, boxed) => {
    const rec = { ...recommendation, risk_override_applied: true, explanation: why(code) }
    renderWithProviders(<AnalysisStory symbol="AAPL" />, { symbols: symbols(rec) })
    expect(await screen.findByText(`sentence for ${code}`)).toBeInTheDocument()
    expect(screen.queryByText(/bearish risk signal capped/) !== null).toBe(boxed)
  })

  it("is marked in the watchlist row when it isn't the score rule's", async () => {
    const rec = { ...recommendation, explanation: why("model") }
    renderWithProviders(<WatchlistTable />, { symbols: symbols(rec) })
    expect(await screen.findByText("Why? Model’s call")).toBeInTheDocument()
  })

  it("keeps the rest of the card without a score or a known action", async () => {
    renderWithProviders(<RecommendationCard symbol="AAPL" />, { symbols: symbols(RecommendationSchema.parse(broken)) })
    expect(await screen.findByText(NO_EXPLANATION)).toBeInTheDocument()
    expect(screen.getByLabelText("Recommendation: N/A")).toBeInTheDocument()
    expect(screen.getByText(recommendation.reasoning)).toBeInTheDocument()
    expect(screen.getByRole("table", { name: "Agent breakdown" })).toBeInTheDocument()
    expect(screen.queryByRole("meter", { name: "Weighted score" })).not.toBeInTheDocument()
  })

  it("keeps the watchlist row without a score or a known action", async () => {
    renderWithProviders(<WatchlistTable />, { symbols: symbols(broken) })
    expect(await screen.findByRole("link", { name: "AAPL" })).toBeInTheDocument()
    expect(screen.getAllByText("N/A")).toHaveLength(2)
  })
})
