import { render, screen } from "@testing-library/react"

import { WatchlistTable } from "@/components/features/dashboard/watchlist-table"
import { ScoreScale } from "@/components/features/stocks/score-scale"
import { recommendation } from "@/test/fixtures"
import { fakeSymbolRepository, renderWithProviders } from "@/test/render"

/** A score that prints as 0.0 is zero: no gain or loss colour, and no "-0.0" read out. */
describe("a score that shows as 0.0", () => {
  it.each([0.03, -0.03])("has no colour in the watchlist (%s)", async (score) => {
    renderWithProviders(<WatchlistTable />, {
      symbols: fakeSymbolRepository({
        getAll: async () => [{ symbol: "AAPL", recommendation: { ...recommendation, weighted_score: score } }],
        getResults: async () => [],
      }),
    })
    const cell = (await screen.findByText("0.0")).parentElement
    expect(cell).toHaveClass("text-muted")
    expect(cell).not.toHaveClass("text-ok", "text-bad")
  })

  it("is read as 0.0 on the scale", () => {
    render(<ScoreScale score={-0.03} />)
    const meter = screen.getByRole("meter")
    expect(meter).toHaveAttribute("aria-valuenow", "0")
    expect(meter.getAttribute("aria-valuetext")).toMatch(/^0\.0 /)
  })
})
