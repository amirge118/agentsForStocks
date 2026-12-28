import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { WatchlistTable } from "@/components/features/dashboard/watchlist-table"
import { CallMarker, CallWithReasoning } from "@/components/features/stocks/call-explanation"
import { AnalysisStory } from "@/components/features/stocks/analysis-story"
import { RecommendationCard } from "@/components/features/stocks/recommendation-card"
import { SignedFigures } from "@/components/ui/bidi"
import type { SymbolRepository } from "@/lib/api/repositories"
import { he } from "@/lib/i18n/he"
import { agentResults, recommendation } from "@/test/fixtures"
import { fakeSymbolRepository, renderWithProviders } from "@/test/render"
import { RecommendationSchema, type CallExplanation, type ReasonCode, type Recommendation } from "@/types/api"

function why(code: ReasonCode, text = `sentence for ${code}`): CallExplanation {
  return { code, score_action: "HOLD", against_score: false, analysts_reported: 7, text }
}

function symbols(rec: Recommendation): SymbolRepository {
  return fakeSymbolRepository({
    getAll: async () => [{ symbol: rec.symbol, recommendation: rec }],
    getRecommendation: async () => rec,
    getResults: async () => [],
  })
}

const broken: Recommendation = { ...recommendation, action: null, weighted_score: null, explanation: null }

describe("CallWithReasoning", () => {
  it.each(["thin_evidence", "rule", "risk_cap", "model"] as const)("shows the %s sentence, then the reasoning", (code) => {
    const { container } = render(<CallWithReasoning explanation={why(code)} reasoning="Because." />)
    // The sentence first, then the reasoning, each marked as original English and set left to right
    expect(container.textContent).toMatch(new RegExp(`sentence for ${code}.*Because\\.`))
    for (const text of [`sentence for ${code}`, "Because."]) {
      expect(screen.getByText(text)).toHaveAttribute("lang", "en")
      expect(screen.getByText(text)).toHaveAttribute("dir", "ltr")
    }
  })

  it("renders the model's reasoning as text, never as markup", () => {
    const { container } = render(<CallWithReasoning explanation={why("model")} reasoning={'<img src=x onerror="x">'} />)
    expect(screen.getByText('<img src=x onerror="x">')).toBeInTheDocument()
    expect(container.querySelector("img")).toBeNull()
  })

  it("says so when there is no explanation", () => {
    render(<CallWithReasoning explanation={null} reasoning="Because." />)
    expect(screen.getByText(he.why.none)).toBeInTheDocument()
  })
})

describe("the backend's sentence", () => {
  const hebrew = "הציון לבדו אומר קנייה (BUY)."
  const english = "The score alone says BUY."

  it.each([
    ["on a page", () => <CallWithReasoning explanation={why("risk_cap", hebrew)} reasoning="Because." />],
    ["in the watchlist marker", () => <CallMarker symbol="AAPL" explanation={why("risk_cap", hebrew)} reasoning="Because." />],
  ])("in Hebrew %s is right to left, with no original English mark", (_, view) => {
    render(view())
    expect(screen.getByText(hebrew)).toHaveAttribute("lang", "he")
    expect(screen.getByText(hebrew)).toHaveAttribute("dir", "rtl")
    expect(screen.queryByText(he.common.original)).not.toBeInTheDocument()
  })

  it.each([
    ["on a page", () => <CallWithReasoning explanation={why("risk_cap", english)} reasoning="Because." />],
    ["in the watchlist marker", () => <CallMarker symbol="AAPL" explanation={why("risk_cap", english)} reasoning="Because." />],
  ])("in English %s is left to right and marked", (_, view) => {
    render(view())
    expect(screen.getByText(english)).toHaveAttribute("lang", "en")
    expect(screen.getByText(english)).toHaveAttribute("dir", "ltr")
    expect(screen.getByText(he.common.original)).toBeInTheDocument()
  })
})

describe("SignedFigures", () => {
  it.each([
    ["שהוא -12.4, הקריאה", ["-12.4"]],
    ["שהוא +42.5. מתחת ל--15 או +6.0%", ["+42.5", "-15", "+6.0%"]],
    ["צדקנו ב-3 מתוך 4 בתאריך 24.12.2026", []],
    ["בטווח של 0-40% בשנה", []],
  ])("sets only the signed numbers of %s left to right", (text, signed) => {
    const { container } = render(<SignedFigures text={text} />)
    expect(container.textContent).toBe(text)
    const isolated = [...container.querySelectorAll('bdi[dir="ltr"]')].map((el) => el.textContent)
    expect(isolated).toEqual(signed)
  })
})

describe("CallMarker", () => {
  it.each([
    ["thin_evidence", "למה? מעט נתונים"],
    ["risk_cap", "למה? תקרת סיכון"],
    ["model", "למה? החלטת המודל"],
  ] as const)("opens the %s sentence on click", async (code, label) => {
    render(<CallMarker symbol="AAPL" explanation={why(code)} reasoning="Because." />)
    expect(screen.getByText(`sentence for ${code}`)).not.toBeVisible()

    await userEvent.click(screen.getByText(label))

    expect(screen.getByText(`sentence for ${code}`)).toBeVisible()
    // Only the model's sentence introduces the reasoning
    expect(screen.queryByText("Because.") !== null).toBe(code === "model")
  })

  it.each([why("rule"), null])("marks nothing for %o", (explanation) => {
    const { container } = render(<CallMarker symbol="AAPL" explanation={explanation} reasoning="Because." />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe("a marker's name", () => {
  it("includes the symbol", () => {
    const { container } = render(<CallMarker symbol="JPM" explanation={why("risk_cap")} reasoning="r" />)
    expect(container.querySelector("summary")).toHaveTextContent("למה? תקרת סיכון עבור JPM")
  })

  it("names no chooser for a model code held by the cap", () => {
    render(<CallMarker symbol="JPM" explanation={why("model")} reasoning="r" heldByCap />)
    expect(screen.getByText("למה? תקרת סיכון או המודל")).toBeInTheDocument()
    expect(screen.queryByText("למה? החלטת המודל")).not.toBeInTheDocument()
  })
})

describe("a call on the dashboard", () => {
  it("is explained on the stock page", async () => {
    renderWithProviders(<RecommendationCard symbol="AAPL" />, { symbols: symbols(recommendation) })
    const { text } = recommendation.explanation!
    expect(await screen.findByText((_, el) => el?.tagName === "P" && el.textContent === text)).toBeInTheDocument()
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
    expect(screen.queryByText(he.recommendation.riskOverride) !== null).toBe(boxed)
  })

  it.each([
    ["risk_cap", false],
    ["model", true],
  ] as const)("in the story, with a %s code and the cap applied, shows the override line: %s", async (code, boxed) => {
    const rec = { ...recommendation, risk_override_applied: true, explanation: why(code) }
    renderWithProviders(<AnalysisStory symbol="AAPL" />, { symbols: symbols(rec) })
    expect(await screen.findByText(`sentence for ${code}`)).toBeInTheDocument()
    expect(screen.queryByText(he.recommendation.riskOverride) !== null).toBe(boxed)
  })

  it("is marked in the watchlist row when it isn't the score rule's", async () => {
    const rec = { ...recommendation, explanation: why("model") }
    renderWithProviders(<WatchlistTable />, { symbols: symbols(rec) })
    expect(await screen.findByText("למה? החלטת המודל")).toBeInTheDocument()
  })

  it("keeps the rest of the card without a score or a known action", async () => {
    renderWithProviders(<RecommendationCard symbol="AAPL" />, { symbols: symbols(RecommendationSchema.parse(broken)) })
    expect(await screen.findByText(he.why.none)).toBeInTheDocument()
    expect(screen.getByLabelText("קריאה: אין נתון")).toBeInTheDocument()
    expect(screen.getByText(recommendation.reasoning)).toBeInTheDocument()
    expect(screen.getByRole("table", { name: "פירוט לפי סוכן" })).toBeInTheDocument()
    expect(screen.queryByRole("meter", { name: "ציון משוקלל" })).not.toBeInTheDocument()
  })

  it.each([
    [null, false],
    [42.5, true],
  ])("with a score of %s, the story shows a running total: %s", async (weighted_score, shown) => {
    const rec = { ...recommendation, weighted_score }
    const repository = fakeSymbolRepository({
      getRecommendation: async () => rec,
      getResults: async () => agentResults,
    })
    renderWithProviders(<AnalysisStory symbol="AAPL" />, { symbols: repository })
    const moat = await screen.findByRole("region", { name: /^יתרון תחרותי, סוכן/ })
    expect(moat).toHaveTextContent(`${he.story.counts} +12.0`)
    expect(moat.textContent?.includes(he.story.scoreNow)).toBe(shown)
    expect(screen.queryByRole("complementary", { name: "ציון מצטבר" }) !== null).toBe(shown)
  })

  it("keeps the watchlist row without a score or a known action", async () => {
    renderWithProviders(<WatchlistTable />, { symbols: symbols(broken) })
    expect(await screen.findByRole("link", { name: "AAPL" })).toBeInTheDocument()
    expect(screen.getAllByText(he.common.notAvailable)).toHaveLength(2)
  })
})
