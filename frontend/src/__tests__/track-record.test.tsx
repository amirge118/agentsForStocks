import { screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { TrackRecordTable } from "@/components/features/outcomes/track-record-table"
import { TrackRecordCard } from "@/components/features/stocks/track-record-card"
import type { OutcomeRepository, SymbolRepository } from "@/lib/api/repositories"
import { symbolTrackRecord, trackRecord } from "@/test/fixtures"
import { pending, renderWithProviders } from "@/test/render"

function outcomes(overrides: Partial<OutcomeRepository> = {}): OutcomeRepository {
  return { getTrackRecord: jest.fn(async () => trackRecord), ...overrides }
}

function symbols(getOutcomes: SymbolRepository["getOutcomes"]): SymbolRepository {
  return {
    getAll: jest.fn(),
    getRecommendation: jest.fn(),
    getExplanations: jest.fn(),
    getInventory: jest.fn(),
    getResults: jest.fn(),
    getPrices: jest.fn(),
    getOutcomes,
    getFilingNews: jest.fn(),
  }
}

describe("TrackRecordTable", () => {
  it("shows a skeleton while loading", () => {
    renderWithProviders(<TrackRecordTable />, {
      outcomes: outcomes({ getTrackRecord: () => pending() }),
    })
    expect(screen.getByLabelText("טוען את ביצועי העבר")).toBeInTheDocument()
  })

  it("shows the error", async () => {
    const getTrackRecord = jest.fn(async () => {
      throw new Error("backend down")
    })
    renderWithProviders(<TrackRecordTable />, { outcomes: outcomes({ getTrackRecord }) })
    expect(await screen.findByRole("alert")).toHaveTextContent("backend down")
  })

  it("explains an empty record", async () => {
    const getTrackRecord = jest.fn(async () => ({ ...trackRecord, agents: [] }))
    renderWithProviders(<TrackRecordTable />, { outcomes: outcomes({ getTrackRecord }) })
    expect(await screen.findByText(/עדיין אין קריאות שאפשר לשפוט. ממתינות: 4/)).toBeInTheDocument()
  })

  it("renders each agent, per signal and per confidence, and switches horizon", async () => {
    const repo = outcomes()
    renderWithProviders(<TrackRecordTable />, { outcomes: repo })

    const table = await screen.findByRole("table", { name: "ביצועי עבר לפי סוכן" })
    const rec = within(table).getByText("הקריאה הסופית").closest("tr") as HTMLElement
    expect(within(rec).getByText("67%").closest("td")).toHaveTextContent("67% מתוך 36 קריאות בלתי תלויות")
    expect(within(rec).getByText("410 שורות יומיות")).toBeInTheDocument()
    expect(within(rec).getByText("+1.23%").closest("td")).toHaveClass("text-ok")
    expect(within(rec).getByText("100%").parentElement).toHaveTextContent("100% מתוך 30") // bullish
    expect(within(rec).getByText("0 מתוך 6")).toBeInTheDocument() // bearish: too few
    const history = within(table).getByText("היסטוריה פיננסית").closest("tr") as HTMLElement
    expect(
      within(history).getByText(
        "צדקנו ב-6 מתוך 9 קריאות בלתי תלויות (48 שורות יומיות). מעט מדי לאחוז.",
      ),
    ).toBeInTheDocument()
    expect(history).not.toHaveTextContent("%")

    const calibration = screen.getByRole("table", { name: "דיוק לפי רמת ביטחון" })
    expect(within(calibration).getByText("80-100%")).toBeInTheDocument()
    expect(within(screen.getByLabelText("סיכום הקריאות")).getByText("12")).toBeInTheDocument()
    expect(repo.getTrackRecord).toHaveBeenLastCalledWith(20)

    await userEvent.click(screen.getByRole("button", { name: "שבוע" }))
    expect(repo.getTrackRecord).toHaveBeenLastCalledWith(5)
    expect(screen.getByRole("button", { name: "שבוע" })).toHaveAttribute("aria-pressed", "true")
  })
})

describe("TrackRecordCard", () => {
  it("shows a skeleton while loading", () => {
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(() => pending()) })
    expect(screen.getByLabelText("טוען את ביצועי העבר")).toBeInTheDocument()
  })

  it("shows the error", async () => {
    const getOutcomes = jest.fn(async () => {
      throw new Error("nope")
    })
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(getOutcomes) })
    expect(await screen.findByRole("alert")).toHaveTextContent("לא הצלחנו לטעון את ביצועי העבר: nope")
  })

  it("explains that nothing has settled yet", async () => {
    const getOutcomes = jest.fn(async () => ({ ...symbolTrackRecord, calls: [] }))
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(getOutcomes) })
    expect(await screen.findByText(/עדיין אין קריאות שאפשר לשפוט. ממתינות: 2/)).toBeInTheDocument()
  })

  it("lists past calls with their alpha and result", async () => {
    const getOutcomes = jest.fn(async () => symbolTrackRecord)
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(getOutcomes) })

    const table = await screen.findByRole("table", { name: "קריאות קודמות" })
    const [, newest, repeat, oldest] = within(table).getAllByRole("row") as [
      HTMLElement,
      HTMLElement,
      HTMLElement,
      HTMLElement,
    ]
    expect(within(newest).getByText("נספרה")).toBeInTheDocument()
    expect(within(repeat).getByText("לא נספרה")).toBeInTheDocument()
    expect(within(newest).getByText("30.09.2026")).toBeInTheDocument()
    expect(within(newest).getByText("טעינו")).toHaveClass("text-bad")
    expect(within(newest).getByText("SPY +1.20%")).toBeInTheDocument()
    expect(within(oldest).getByText("צדקנו")).toHaveClass("text-ok")
    expect(within(oldest).getByText("+2.80%").closest("td")).toHaveClass("text-ok")
    expect(
      screen.getByText(/צדקנו ב-1 מתוך 2 קריאות בלתי תלויות \(3 שורות יומיות\). מעט מדי לאחוז./),
    ).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /להציג את כל/ })).not.toBeInTheDocument()
    expect(getOutcomes).toHaveBeenLastCalledWith("AAPL", 20)

    await userEvent.click(screen.getByRole("button", { name: "3 חודשים" }))
    expect(getOutcomes).toHaveBeenLastCalledWith("AAPL", 60)
  })

  it("shows the rate and alpha with enough independent calls", async () => {
    const overall = { ...symbolTrackRecord.overall, daily_rows: 400, calls: 32, hits: 20 }
    const getOutcomes = jest.fn(async () => ({
      ...symbolTrackRecord,
      overall: { ...overall, periods: 10, hit_rate: 0.625, mean_alpha_captured: 0.0045 },
    }))
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(getOutcomes) })

    const summary = await screen.findByText(/עדיין ממתינות/)
    expect(summary).toHaveTextContent(
      "צדקנו ב-20 מתוך 32 קריאות בלתי תלויות (63%; 400 שורות יומיות). פעולה לפי הקריאות הייתה משיגה בממוצע אלפא (alpha) +0.45% לכל קריאה.",
    )
  })

  it("keeps every row within reach", async () => {
    const [row] = symbolTrackRecord.calls as [(typeof symbolTrackRecord.calls)[number]]
    const calls = Array.from({ length: 14 }, (_, n) => ({
      ...row,
      decision_date: `2026-09-${String(28 - n).padStart(2, "0")}`,
    }))
    const getOutcomes = jest.fn(async () => ({ ...symbolTrackRecord, calls }))
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(getOutcomes) })

    const table = await screen.findByRole("table", { name: "קריאות קודמות" })
    expect(within(table).getAllByRole("row")).toHaveLength(11)
    await userEvent.click(screen.getByRole("button", { name: "להציג את כל השורות (14)" }))
    expect(within(table).getAllByRole("row")).toHaveLength(15)
  })
})
