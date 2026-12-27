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
    expect(screen.getByLabelText("Loading track record")).toBeInTheDocument()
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
    expect(await screen.findByText(/No settled calls yet. 4 outcomes are pending/)).toBeInTheDocument()
  })

  it("renders each agent, per signal and per confidence, and switches horizon", async () => {
    const repo = outcomes()
    renderWithProviders(<TrackRecordTable />, { outcomes: repo })

    const table = await screen.findByRole("table", { name: "Track record" })
    const rec = within(table).getByText("recommendation").closest("tr") as HTMLElement
    expect(within(rec).getByText("67% of 36 independent calls")).toBeInTheDocument()
    expect(within(rec).getByText("410 daily rows")).toBeInTheDocument()
    expect(within(rec).getByText("+1.23%")).toHaveClass("text-ok")
    expect(within(rec).getByText("100% of 30")).toBeInTheDocument() // bullish
    expect(within(rec).getByText("0 right of 6")).toBeInTheDocument() // bearish: too few
    const history = within(table).getByText("financial history").closest("tr") as HTMLElement
    expect(
      within(history).getByText(
        "6 right of 9 independent calls (48 daily rows). Too few for a percentage.",
      ),
    ).toBeInTheDocument()
    expect(history).not.toHaveTextContent("%")

    const calibration = screen.getByRole("table", { name: "Calibration" })
    expect(within(calibration).getByText("80-100%")).toBeInTheDocument()
    expect(within(screen.getByLabelText("Outcomes")).getByText("12")).toBeInTheDocument()
    expect(repo.getTrackRecord).toHaveBeenLastCalledWith(20)

    await userEvent.click(screen.getByRole("button", { name: "1 week" }))
    expect(repo.getTrackRecord).toHaveBeenLastCalledWith(5)
    expect(screen.getByRole("button", { name: "1 week" })).toHaveAttribute("aria-pressed", "true")
  })
})

describe("TrackRecordCard", () => {
  it("shows a skeleton while loading", () => {
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(() => pending()) })
    expect(screen.getByLabelText("Loading track record")).toBeInTheDocument()
  })

  it("shows the error", async () => {
    const getOutcomes = jest.fn(async () => {
      throw new Error("nope")
    })
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(getOutcomes) })
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the track record: nope")
  })

  it("explains that nothing has settled yet", async () => {
    const getOutcomes = jest.fn(async () => ({ ...symbolTrackRecord, calls: [] }))
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(getOutcomes) })
    expect(await screen.findByText(/No settled calls yet \(2 pending\)/)).toBeInTheDocument()
  })

  it("lists past calls with their alpha and result", async () => {
    const getOutcomes = jest.fn(async () => symbolTrackRecord)
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(getOutcomes) })

    const table = await screen.findByRole("table", { name: "Past recommendations" })
    const [, newest, repeat, oldest] = within(table).getAllByRole("row") as [
      HTMLElement,
      HTMLElement,
      HTMLElement,
      HTMLElement,
    ]
    expect(within(newest).getByText("Counted")).toBeInTheDocument()
    expect(within(repeat).getByText("Not counted")).toBeInTheDocument()
    expect(within(newest).getByText("Sep 30, 2026")).toBeInTheDocument()
    expect(within(newest).getByText("Wrong")).toHaveClass("text-bad")
    expect(within(newest).getByText("SPY +1.20%")).toBeInTheDocument()
    expect(within(oldest).getByText("Right")).toHaveClass("text-ok")
    expect(within(oldest).getByText("+2.80%")).toHaveClass("text-ok")
    expect(
      screen.getByText(/1 right of 2 independent calls \(3 daily rows\). Too few for a percentage./),
    ).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Show all/ })).not.toBeInTheDocument()
    expect(getOutcomes).toHaveBeenLastCalledWith("AAPL", 20)

    await userEvent.click(screen.getByRole("button", { name: "3 months" }))
    expect(getOutcomes).toHaveBeenLastCalledWith("AAPL", 60)
  })

  it("shows the rate and alpha with enough independent calls", async () => {
    const overall = { ...symbolTrackRecord.overall, daily_rows: 400, calls: 32, hits: 20 }
    const getOutcomes = jest.fn(async () => ({
      ...symbolTrackRecord,
      overall: { ...overall, periods: 10, hit_rate: 0.625, mean_alpha_captured: 0.0045 },
    }))
    renderWithProviders(<TrackRecordCard symbol="AAPL" />, { symbols: symbols(getOutcomes) })

    const summary = await screen.findByText(/still pending/)
    expect(summary).toHaveTextContent(
      "Right on 20 of 32 independent calls (63%; 400 daily rows); following them captured +0.45% alpha per call.",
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

    const table = await screen.findByRole("table", { name: "Past recommendations" })
    expect(within(table).getAllByRole("row")).toHaveLength(11)
    await userEvent.click(screen.getByRole("button", { name: "Show all 14 rows" }))
    expect(within(table).getAllByRole("row")).toHaveLength(15)
  })
})
