import { screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { FilingNewsCard } from "@/components/features/stocks/filing-news-card"
import { ApiError } from "@/lib/api/client"
import type { SymbolRepository } from "@/lib/api/repositories"
import { filingNews } from "@/test/fixtures"
import { pending, renderWithProviders } from "@/test/render"
import type { SymbolFilingNews } from "@/types/api"

function show(getFilingNews: SymbolRepository["getFilingNews"]) {
  const symbols: SymbolRepository = {
    getAll: jest.fn(),
    getRecommendation: jest.fn(),
    getResults: jest.fn(),
    getPrices: jest.fn(),
    getOutcomes: jest.fn(),
    getFilingNews,
  }
  return renderWithProviders(<FilingNewsCard symbol="AAPL" />, { symbols })
}

const having = (changes: Partial<SymbolFilingNews>) => async () => ({ ...filingNews, ...changes })
const without = { since: null, unconfirmed: 0, lines: [] }

describe("FilingNewsCard", () => {
  it("shows a skeleton while loading", () => {
    show(() => pending())
    expect(screen.getByLabelText("Loading filing news")).toBeInTheDocument()
  })

  it("shows five lines, then all, each with its source and quote", async () => {
    show(having({}))
    const list = await screen.findByRole("list", { name: "New facts" })
    expect(within(list).getAllByRole("listitem")).toHaveLength(5)
    const link = within(list).getByRole("link", { name: /^8-K, Sep 1, 2026/ })
    expect(link).toHaveAttribute("href", "https://www.sec.gov/Archives/1.htm")
    expect(link).toHaveAttribute("rel", "noopener noreferrer")
    expect(within(list).getByText("words of the filing 1").closest("details")).not.toHaveAttribute("open")

    await userEvent.click(screen.getByRole("button", { name: "Show all 6" }))
    expect(within(list).getAllByRole("listitem")).toHaveLength(6)
    expect(screen.getByRole("button", { name: "Show fewer" })).toHaveAttribute("aria-expanded", "true")
  })

  it("says what the list is, how old it is and what it left out", async () => {
    show(having({}))
    expect(await screen.findByText(/Annual report filed Feb 23, 2026/)).toHaveTextContent(
      "Last checked for new filings Oct 23, 2026",
    )
    expect(screen.getByText(/1 more statement was found but could not be confirmed/)).toHaveTextContent(
      /Written by a model.*Not complete.*leans to bad news.*does not affect the recommendation/,
    )
    expect(screen.queryByText("Out of date")).not.toBeInTheDocument()
  })

  it("keeps an old list and marks it", async () => {
    show(having({ status: "out_of_date" }))
    expect(await screen.findByText("Out of date")).toBeInTheDocument()
    expect(screen.getByText(/AAPL has filed again since this list was made/)).toBeInTheDocument()
    expect(screen.getByText("New fact number 1.")).toBeInTheDocument()
  })

  it("tells nothing found, not prepared and not covered apart", async () => {
    const cases: [Partial<SymbolFilingNews>, RegExp][] = [
      [{ lines: [], unconfirmed: 2 }, /No confirmed news/],
      [{ ...without, status: "not_prepared" }, /Not prepared yet/],
      [{ ...without, status: "not_covered" }, /Not covered/],
    ]
    for (const [changes, message] of cases) {
      const { unmount } = show(having(changes))
      expect(await screen.findByText(message)).toBeInTheDocument()
      for (const [, other] of cases) {
        if (other !== message) expect(screen.queryByText(other)).not.toBeInTheDocument()
      }
      unmount()
    }
  })

  it("shows a failure as a failure, never as no news", async () => {
    show(() => Promise.reject(new ApiError("The filing news service is not available now", 502)))
    expect(await screen.findByRole("alert")).toHaveTextContent("not available now")
    expect(screen.queryByText(/No confirmed news/)).not.toBeInTheDocument()
  })

  it("renders filing text as text and a missing link as plain text", async () => {
    const line = { ...filingNews.lines[0]!, text: "<img src=x onerror=alert(1)>", url: null }
    const { container } = show(having({ lines: [line] }))
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeInTheDocument()
    expect(container.querySelector("img")).toBeNull()
    expect(screen.queryByRole("link")).not.toBeInTheDocument()
    expect(screen.queryByRole("button")).not.toBeInTheDocument()
  })

  it("is not there when the service is switched off", async () => {
    show(having({ ...without, status: "off" }))
    await waitFor(() => expect(screen.queryByText("New since the annual report")).not.toBeInTheDocument())
  })
})
