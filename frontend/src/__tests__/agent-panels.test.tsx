import { screen, within } from "@testing-library/react"

import { AgentPanels } from "@/components/features/stocks/agent-panels"
import { ScoreHistoryChart } from "@/components/features/stocks/score-history-chart"
import type { AgentRepository, SymbolRepository } from "@/lib/api/repositories"
import { agentResults } from "@/test/fixtures"
import { pending, renderWithProviders } from "@/test/render"

function symbols(getResults: SymbolRepository["getResults"]): SymbolRepository {
  return {
    getAll: jest.fn(),
    getRecommendation: jest.fn(),
    getExplanations: jest.fn(),
    getResults,
    getPrices: jest.fn(),
    getOutcomes: jest.fn(),
    getFilingNews: jest.fn(),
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

describe("AgentPanels", () => {
  it("shows a skeleton, then an error, then an empty state", async () => {
    const { unmount } = renderWithProviders(<AgentPanels symbol="AAPL" />, { symbols: symbols(() => pending()), agents })
    expect(screen.getByLabelText("טוען את תוצאות הסוכנים")).toBeInTheDocument()
    unmount()

    const failing = renderWithProviders(<AgentPanels symbol="AAPL" />, {
      symbols: symbols(() => Promise.reject(new Error("down"))),
      agents,
    })
    expect(await screen.findByRole("alert")).toHaveTextContent("לא הצלחנו לטעון את תוצאות הסוכנים: down")
    failing.unmount()

    renderWithProviders(<AgentPanels symbol="AAPL" />, { symbols: symbols(async () => []), agents })
    expect(await screen.findByText("אף סוכן עוד לא ניתח את AAPL.")).toBeInTheDocument()
  })

  it("renders one panel per analyst, newest result, in pipeline order", async () => {
    renderWithProviders(<AgentPanels symbol="AAPL" />, { symbols: symbols(async () => agentResults), agents })
    const panels = await screen.findAllByRole("article")
    expect(panels.map((p) => p.getAttribute("aria-label"))).toEqual([
      "ניתוח: ניתוח טכני",
      "ניתוח: הערכת שווי",
      "ניתוח: יתרון תחרותי",
      "ניתוח: סיכונים",
      "ניתוח: דוחות מול תחזיות",
    ])

    const moat = screen.getByRole("article", { name: "ניתוח: יתרון תחרותי" })
    expect(within(moat).getByText("80%")).toBeInTheDocument() // newest run, not the older 10%
    const note = (label: string) => within(moat).getByText(`${label}:`, { exact: false }).closest("div")
    expect(note("נתונים חסרים")).toHaveTextContent("נתונים חסרים: תיאור העסק מהדוחות")
    expect(note("לבדוק לפני שסומכים")).toHaveTextContent(
      "לבדוק לפני שסומכים: מקור באנגלית model unavailable for 1 judgement: a rule-based fallback was used",
    )
    expect(note("בדיקת כללים")).toHaveTextContent("בדיקת כללים: מקור באנגלית bullish without a moat")
    // Its share of today's score, from the recommendation's breakdown
    expect(within(moat).getByText(/משקל בציון/).closest("p")).toHaveTextContent("משקל בציון: 15 מתוך 100 · תרם +12.0")
    expect(within(moat).getByText("+12.0")).toHaveClass("text-ok")
    expect(within(screen.getByRole("article", { name: "ניתוח: סיכונים" })).getByText("-6.0")).toHaveClass("text-bad")

    const valuation = screen.getByRole("article", { name: "ניתוח: הערכת שווי" })
    expect(within(valuation).getByText("+12.00%").closest("dd")).toHaveClass("text-ok")
    expect(within(valuation).getByText("$3,260B")).toBeInTheDocument()
    const priced = within(valuation).getByText("+13.50%").closest("dd")
    expect(priced).toHaveTextContent("+13.50% מול +15.80%")
    expect(priced).toHaveClass("text-ok") // priced below its own growth

    const technicals = screen.getByRole("article", { name: "ניתוח: ניתוח טכני" })
    expect(within(technicals).getByText("חזרה לממוצע")).toBeInTheDocument()
    expect(within(technicals).getByText("-0.20")).toHaveClass("text-bad")

    const risk = screen.getByRole("article", { name: "ניתוח: סיכונים" })
    expect(within(risk).getByText("0.90").closest("dd")).toHaveClass("text-bad") // current ratio below 1

    // A payload that doesn't match falls back instead of breaking the page
    const earnings = screen.getByRole("article", { name: "ניתוח: דוחות מול תחזיות" })
    expect(within(earnings).getByText(/במבנה לא צפוי/)).toBeInTheDocument()
  })
})

describe("AgentPanels groups", () => {
  it("splits the analysts that count toward the score from those that only give context", async () => {
    const weighted: AgentRepository = {
      getAll: async () =>
        (await agents.getAll()).map((a) => ({ ...a, recommendation_weight: a.name === "technicals" ? 0 : 10 })),
    }
    renderWithProviders(<AgentPanels symbol="AAPL" />, { symbols: symbols(async () => agentResults), agents: weighted })

    const counting = await screen.findByRole("heading", { name: /נספרים בציון/ })
    const context = screen.getByRole("heading", { name: /להקשר בלבד/ })
    expect(counting.parentElement).not.toContainElement(screen.getByRole("article", { name: "ניתוח: ניתוח טכני" }))
    expect(context.parentElement).toContainElement(screen.getByRole("article", { name: "ניתוח: ניתוח טכני" }))
    expect(context.parentElement).not.toContainElement(screen.getByRole("article", { name: "ניתוח: יתרון תחרותי" }))
  })
})

describe("AgentPanels variants", () => {
  it("lists fundamentals factors and splits sentiment into insider and news", async () => {
    const row = (agent_type: string, result: Record<string, unknown>) => ({
      ...agentResults[1]!,
      agent_type,
      run_id: agent_type,
      result: { signal: "bullish", confidence: 60, reasoning: "r", ...result },
    })
    const rows = [
      row("fundamentals", {
        factors: [
          { name: "profit_margin", signal: "bullish", score: 1, detail: "28%" },
          { name: "debt", signal: "bearish", score: -1, detail: "high" },
          { name: "growth", signal: "neutral", score: 0, detail: "flat" },
        ],
      }),
      row("sentiment", {
        insider: { signal: "bearish", confidence: 55, detail: "3 sales" },
        news: { signal: "bullish", confidence: 70, detail: "upbeat" },
      }),
      row("earnings", { quarters_analyzed: 8, beat_rate: 0.75, avg_surprise_pct: 4.2, next_earnings: "2026-10-29" }),
    ]
    renderWithProviders(<AgentPanels symbol="AAPL" />, { symbols: symbols(async () => rows), agents })

    const fundamentals = await screen.findByRole("article", { name: "ניתוח: מדדים פיננסיים" })
    expect(within(fundamentals).getByLabelText("חיובי")).toHaveTextContent("✓")
    expect(within(fundamentals).getByLabelText("שלילי")).toHaveTextContent("✗")
    // A factor with no Hebrew shows its English name, not the raw key
    expect(within(fundamentals).getByText("profit margin")).toBeInTheDocument()
    expect(within(fundamentals).getByText("צמיחה")).toBeInTheDocument()

    const sentiment = screen.getByRole("article", { name: "ניתוח: חדשות ומנהלים" })
    const insider = within(sentiment).getByText("55%").closest("dd")
    expect(insider).toHaveTextContent("שלילי 55%")
    expect(insider).toHaveClass("text-bad")
    const news = within(sentiment).getByText("70%").closest("dd")
    expect(news).toHaveTextContent("חיובי 70%")
    expect(news).toHaveClass("text-ok")

    const earnings = screen.getByRole("article", { name: "ניתוח: דוחות מול תחזיות" })
    expect(within(earnings).getByText("75%").closest("dd")).toHaveClass("text-ok")
    expect(within(earnings).getByText("+4.20%")).toBeInTheDocument()
    expect(within(earnings).getByText("29.10.2026")).toBeInTheDocument()
  })

  it("gives every analyst its own figures, with אין נתון for what wasn't reported", async () => {
    const row = (agent_type: string, result: Record<string, unknown>) => ({
      ...agentResults[1]!,
      agent_type,
      run_id: agent_type,
      result: { signal: "bullish", confidence: 60, reasoning: `${agent_type} reasoning`, ...result },
    })
    const rows = [
      row("financial_history", { revenue_cagr: 0.137, net_income_cagr: null, fcf_cagr: -0.02 }),
      row("moat", { avg_gross_margin: 0.688, gross_margin_variance: 0.0001, intangibles_pct: 0.18, moat_keywords: ["switching costs"] }),
      row("institutional", { institutional_pct: 0.757, net_share_change: 33_774_968, direction: "accumulating", top5_concentration: null }),
      row("growth", { analyst_coverage: 5, transcript_available: false, earnings_release_used: true }),
      row("broad_analysis", { company_name: "Microsoft", sector: "Technology", industry: "Software", market_cap_b: 3868.9 }),
      row("market_scanner", { observations: ["Volume near average"], risk_level: "low", metrics: { price_vs_sma20_pct: -1.04 } }),
      row("outcome_review", { lessons: [] }),
    ]
    const all: AgentRepository = {
      getAll: async () => {
        const [template] = await agents.getAll()
        return rows.map((r) => ({ ...template!, name: r.agent_type, description: "d" }))
      },
    }
    renderWithProviders(<AgentPanels symbol="AAPL" />, { symbols: symbols(async () => rows), agents: all })

    const history = await screen.findByRole("article", { name: "ניתוח: היסטוריה פיננסית" })
    expect(within(history).getByText("financial_history reasoning")).toBeVisible() // not behind a toggle
    const perYear = (figure: string) => within(history).getByText(figure).closest("dd")
    expect(perYear("+13.70%")).toHaveTextContent("+13.70% בשנה")
    expect(perYear("+13.70%")).toHaveClass("text-ok")
    expect(perYear("-2.00%")).toHaveClass("text-bad")
    expect(within(history).getByText("אין נתון").closest("dd")).not.toHaveClass("text-ok") // not computable, not 0%

    const moat = screen.getByRole("article", { name: "ניתוח: יתרון תחרותי" })
    expect(within(moat).getByText("68.8%")).toBeInTheDocument()
    expect(within(moat).getByText("±1.0").closest("dd")).toHaveTextContent("±1.0 נק׳")
    expect(within(moat).getByText("switching costs")).toBeInTheDocument()

    const institutional = screen.getByRole("article", { name: "ניתוח: גופים מוסדיים" })
    expect(within(institutional).getByText("75.7%")).toBeInTheDocument()
    expect(within(institutional).getByText("אין נתון")).toBeInTheDocument()
    const shares = within(institutional).getByText("+33.8M").closest("dd")
    expect(shares).toHaveTextContent("+33.8M מניות")
    expect(shares).toHaveClass("text-ok")

    const growth = screen.getByRole("article", { name: "ניתוח: צמיחה" })
    expect(within(growth).getByText("הודעה על הדוחות")).toBeInTheDocument()

    const broad = screen.getByRole("article", { name: "ניתוח: סקירת החברה" })
    expect(within(broad).getByText("$3,868.9B")).toBeInTheDocument()

    const scanner = screen.getByRole("article", { name: "ניתוח: סורק שוק" })
    expect(within(scanner).getByText("-1.04%").closest("dd")).toHaveClass("text-bad")
    expect(within(scanner).getByText("Volume near average")).toBeInTheDocument()

    const review = screen.getByRole("article", { name: "ניתוח: בדיקת תוצאות" })
    expect(within(review).getByText(/אין ממה ללמוד/)).toBeInTheDocument()
  })

  it("shows אין נתון, not 0, for risk figures the sources didn't report", async () => {
    const row = {
      ...agentResults[1]!,
      agent_type: "risk",
      run_id: "risk",
      result: { signal: "neutral", confidence: 20, reasoning: "r", debt_to_equity: null, current_ratio: null, beta: 1.1 },
    }
    renderWithProviders(<AgentPanels symbol="AAPL" />, { symbols: symbols(async () => [row]), agents })

    const risk = await screen.findByRole("article", { name: "ניתוח: סיכונים" })
    expect(within(risk).getAllByText("אין נתון")).toHaveLength(2)
    expect(within(risk).getByText("1.10")).toBeInTheDocument()
  })

  it("still draws a valuation stored before the company-specific fields", async () => {
    const older = {
      ...agentResults[1]!,
      agent_type: "valuation",
      result: {
        signal: "bearish",
        confidence: 90,
        reasoning: "r",
        dcf: { bear: 0.9e12, base: 1.45e12, bull: 2.33e12 },
        owner_earnings_value: 1.36e12,
        ev_ebitda_value: 2.83e12,
        avg_intrinsic_value: 1.88e12,
        margin_of_safety: -0.63,
        market_cap: 5.02e12,
      },
    }
    renderWithProviders(<AgentPanels symbol="AAPL" />, { symbols: symbols(async () => [older]), agents })
    const valuation = await screen.findByRole("article", { name: "ניתוח: הערכת שווי" })
    expect(within(valuation).getByText("-63.00%").closest("dd")).toHaveClass("text-bad")
    expect(within(valuation).getByLabelText("תרחישי תזרים מול שווי השוק")).toBeInTheDocument()
    expect(within(valuation).queryByText("צמיחה שהמחיר מניח")).not.toBeInTheDocument()
  })
})

describe("ScoreHistoryChart", () => {
  it("waits for a second run before drawing a history", async () => {
    renderWithProviders(<ScoreHistoryChart symbol="AAPL" />, {
      symbols: symbols(async () => agentResults.filter((r) => r.agent_type === "recommendation").slice(0, 1)),
    })
    expect(await screen.findByText(/אחרי ההרצה היומית השנייה/)).toBeInTheDocument()
  })

  it("summarises the history for screen readers", async () => {
    renderWithProviders(<ScoreHistoryChart symbol="AAPL" />, {
      symbols: symbols(async () => agentResults.filter((r) => r.agent_type === "recommendation")),
    })
    const chart = await screen.findByRole("group", { name: /ציון מ: -20.0 בתאריך 21.10.2026, עד: \+42.5 בתאריך 23.10.2026/ })
    expect(chart).toHaveAttribute("dir", "ltr") // time runs left to right
    // The threshold is words and a number, with no hyphen against a minus sign
    expect(screen.getByText(/אזור אדום: מכירה/)).toHaveTextContent("מתחת למינוס 15.")
    expect(screen.getByText("21.10.2026").closest("span")).toHaveTextContent("הרצות: 3, 21.10.2026 עד 23.10.2026")
  })

  it("reports a failed load", async () => {
    renderWithProviders(<ScoreHistoryChart symbol="AAPL" />, { symbols: symbols(() => Promise.reject(new Error("boom"))) })
    expect(await screen.findByRole("alert")).toHaveTextContent("לא הצלחנו לטעון את היסטוריית הציון: boom")
  })
})
