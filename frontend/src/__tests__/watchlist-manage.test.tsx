import { act, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { AddSymbolForm } from "@/components/features/dashboard/add-symbol-form"
import { ScoreSparkline } from "@/components/features/dashboard/score-sparkline"
import { WatchlistTable } from "@/components/features/dashboard/watchlist-table"
import { ApiError } from "@/lib/api/client"
import type { SymbolRepository, WatchlistRepository } from "@/lib/api/repositories"
import { agentResults, overview } from "@/test/fixtures"
import { renderWithProviders } from "@/test/render"

function symbols(over: Partial<SymbolRepository> = {}): SymbolRepository {
  return {
    getAll: async () => overview,
    getRecommendation: jest.fn(),
    getExplanations: jest.fn(),
    getInventory: jest.fn(),
    getResults: async () => [],
    getPrices: jest.fn(),
    getOutcomes: jest.fn(),
    getFilingNews: jest.fn(),
    ...over,
  }
}

function watchlist(over: Partial<WatchlistRepository> = {}): WatchlistRepository {
  const item = (symbol: string) => ({ symbol, position: 0, added_at: "2026-10-27T00:00:00Z" })
  return {
    getAll: jest.fn(),
    add: jest.fn(async (symbol: string) => item(symbol)),
    remove: jest.fn(async () => undefined),
    reorder: jest.fn(async (list: string[]) => list.map(item)),
    ...over,
  }
}

describe("AddSymbolForm", () => {
  it("upper-cases the ticker, adds it, clears the input and refreshes the list", async () => {
    const repo = watchlist()
    const { queryClient } = renderWithProviders(<AddSymbolForm />, { watchlist: repo, symbols: symbols() })
    const invalidate = jest.spyOn(queryClient, "invalidateQueries")

    const input = screen.getByLabelText("סימול המניה")
    await userEvent.type(input, " nvda ")
    await userEvent.click(screen.getByRole("button", { name: "הוספה" }))

    await waitFor(() => expect(repo.add).toHaveBeenCalledWith("NVDA"))
    expect(await screen.findByText("המניה NVDA נוספה")).toBeInTheDocument()
    expect(input).toHaveValue("")
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["symbols"] })
  })

  it("refuses a malformed ticker without calling the API", async () => {
    const repo = watchlist()
    renderWithProviders(<AddSymbolForm />, { watchlist: repo })

    await userEvent.type(screen.getByLabelText("סימול המניה"), "BAD$")
    await userEvent.click(screen.getByRole("button", { name: "הוספה" }))

    expect(screen.getByText("רק אותיות באנגלית, ספרות ונקודה, עד 10 תווים.")).toBeInTheDocument()
    expect(repo.add).not.toHaveBeenCalled()
  })

  it("shows the backend's reason when the add fails", async () => {
    const repo = watchlist({ add: () => Promise.reject(new ApiError("AAPL is already on the watchlist", 409)) })
    renderWithProviders(<AddSymbolForm />, { watchlist: repo })

    await userEvent.type(screen.getByLabelText("סימול המניה"), "AAPL")
    await userEvent.click(screen.getByRole("button", { name: "הוספה" }))

    expect(await screen.findByText("לא הצלחנו להוסיף את המניה")).toBeInTheDocument()
    expect(screen.getByText("AAPL is already on the watchlist")).toBeInTheDocument()
    expect(screen.getByLabelText("סימול המניה")).toHaveValue("AAPL")
  })
})

describe("WatchlistTable controls", () => {
  it("moves a symbol and disables the moves past either end", async () => {
    const repo = watchlist()
    renderWithProviders(<WatchlistTable />, { symbols: symbols(), watchlist: repo })

    expect(await screen.findByRole("button", { name: "העברת AAPL למעלה" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "העברת MSFT למטה" })).toBeDisabled()
    await userEvent.click(screen.getByRole("button", { name: "העברת AAPL למטה" }))
    await waitFor(() => expect(repo.reorder).toHaveBeenCalledWith(["MSFT", "AAPL"]))
  })

  it("asks before removing, and Keep cancels", async () => {
    const repo = watchlist()
    renderWithProviders(<WatchlistTable />, { symbols: symbols(), watchlist: repo })

    await userEvent.click(await screen.findByRole("button", { name: "הסרה של AAPL" }))
    const keep = screen.getByRole("button", { name: "להשאיר" })
    await waitFor(() => expect(keep).toHaveFocus())
    await userEvent.click(keep)
    expect(repo.remove).not.toHaveBeenCalled()
    expect(screen.getByRole("button", { name: "הסרה של AAPL" })).toHaveFocus()

    await userEvent.click(screen.getByRole("button", { name: "הסרה של AAPL" }))
    const row = screen.getByRole("row", { name: /AAPL/ })
    await userEvent.click(within(row).getByRole("button", { name: "הסרה של AAPL" }))
    await waitFor(() => expect(repo.remove).toHaveBeenCalledWith("AAPL"))
  })

  it("closes the remove question on Escape and gives focus back", async () => {
    const repo = watchlist()
    renderWithProviders(<WatchlistTable />, { symbols: symbols(), watchlist: repo })

    await userEvent.click(await screen.findByRole("button", { name: "הסרה של AAPL" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "להשאיר" })).toHaveFocus())
    await userEvent.keyboard("{Escape}")

    expect(screen.queryByRole("button", { name: "להשאיר" })).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "הסרה של AAPL" })).toHaveFocus()
    expect(repo.remove).not.toHaveBeenCalled()
  })

  it("toasts when a reorder fails", async () => {
    const repo = watchlist({ reorder: () => Promise.reject(new Error("set mismatch")) })
    renderWithProviders(<WatchlistTable />, { symbols: symbols(), watchlist: repo })

    await userEvent.click(await screen.findByRole("button", { name: "העברת MSFT למעלה" }))
    expect(await screen.findByText("לא הצלחנו לשנות את הסדר")).toBeInTheDocument()
  })

  it("explains an empty watchlist", async () => {
    renderWithProviders(<WatchlistTable />, { symbols: symbols({ getAll: async () => [] }) })
    expect(await screen.findByText(/רשימת המעקב ריקה/)).toHaveAttribute("role", "status")
  })
})

describe("WatchlistTable on a phone and by drag", () => {
  it("folds the controls into one menu per row", async () => {
    const repo = watchlist()
    renderWithProviders(<WatchlistTable />, { symbols: symbols(), watchlist: repo })

    await userEvent.click(await screen.findByRole("button", { name: "פעולות עבור AAPL" }))
    expect(screen.getByRole("menuitem", { name: "למעלה" })).toHaveAttribute("aria-disabled", "true")
    await userEvent.click(screen.getByRole("menuitem", { name: "למטה" }))
    await waitFor(() => expect(repo.reorder).toHaveBeenCalledWith(["MSFT", "AAPL"]))

    await userEvent.click(screen.getByRole("button", { name: "פעולות עבור MSFT" }))
    await userEvent.click(screen.getByRole("menuitem", { name: "הסרה…" }))
    await userEvent.click(screen.getByRole("button", { name: "הסרה של MSFT" }))
    await waitFor(() => expect(repo.remove).toHaveBeenCalledWith("MSFT"))
  })

  it("gives every row a drag handle that the keyboard can lift", async () => {
    renderWithProviders(<WatchlistTable />, { symbols: symbols(), watchlist: watchlist() })
    const handle = await screen.findByRole("button", { name: "שינוי המיקום של AAPL" })
    expect(handle).toHaveAttribute("aria-roledescription", "פריט שאפשר לסדר")
    expect(screen.getByRole("button", { name: "שינוי המיקום של MSFT" })).toBeInTheDocument()
  })

  it("moves the rows at once and puts them back when the reorder fails", async () => {
    let fail!: (error: Error) => void
    const repo = watchlist({ reorder: () => new Promise((_, reject) => (fail = reject)) })
    renderWithProviders(<WatchlistTable />, { symbols: symbols(), watchlist: repo })

    await userEvent.click(await screen.findByRole("button", { name: "העברת MSFT למעלה" }))
    const order = () => screen.getAllByRole("link").map((a) => a.textContent)
    await waitFor(() => expect(order()).toEqual(["MSFT", "AAPL"]))

    await act(async () => fail(new Error("set mismatch")))
    expect(await screen.findByText("לא הצלחנו לשנות את הסדר")).toBeInTheDocument()
    await waitFor(() => expect(order()).toEqual(["AAPL", "MSFT"]))
  })
})

describe("ScoreSparkline", () => {
  it("summarises the score trend for screen readers", async () => {
    const history = agentResults.filter((r) => r.agent_type === "recommendation")
    renderWithProviders(<ScoreSparkline symbol="AAPL" />, { symbols: symbols({ getResults: async () => history }) })
    expect(await screen.findByRole("img")).toHaveAccessibleName("מגמת הציון ב-3 הרצות, מ: -20.0, עד: +42.5")
  })

  it("says so when there are fewer than two runs", async () => {
    const one = agentResults.slice(0, 1)
    renderWithProviders(<ScoreSparkline symbol="AAPL" />, { symbols: symbols({ getResults: async () => one }) })
    expect(await screen.findByText("אין מספיק הרצות")).toBeInTheDocument()
  })
})
