import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { ExtendedPage } from "@/components/features/extended/extended-page"
import { arrange, asIs, lines, neighbour, swap } from "@/components/features/stock-page/arrange"
import { StockPage } from "@/components/features/stock-page/stock-page"
import { ConfirmDialog } from "@/components/ui/confirm-dialog"
import { ApiError } from "@/lib/api/client"
import type { LayoutRepository, SymbolRepository } from "@/lib/api/repositories"
import { filingNews, symbolTrackRecord } from "@/test/fixtures"
import DEFAULT from "@/test/default-layout.json"
import { inventoryFixture, withMissing } from "@/test/inventory-fixtures"
import { fakeSymbolRepository, renderWithProviders } from "@/test/render"
import { stockAgents, stockFixture, type StockState } from "@/test/stock-fixtures"
import type { Inventory, Layout } from "@/types/api"

jest.mock("@/components/features/stocks/price-chart", () => ({
  PriceChart: () => <div data-testid="chart" />,
}))

beforeEach(() => {
  jest.useFakeTimers({ advanceTimers: true, now: new Date("2026-12-25T12:00:00Z") })
})
afterEach(() => jest.useRealTimers())

const BLOCKS = inventoryFixture("company").inventory.blocks
const without = (...ids: string[]) => DEFAULT.filter((id) => !ids.includes(id))
const user = () => userEvent.setup({ advanceTimers: jest.advanceTimersByTime })

/** A server's layout in memory; `hold` keeps each save waiting until it is released. */
function server(start: string[] | null = null, hold = false) {
  let stored = start
  const waiting: { blocks: string[]; release: (fail?: boolean) => void }[] = []
  const get = jest.fn(async (): Promise<Layout> => ({ blocks: stored ?? DEFAULT, is_default: stored === null }))
  const save = jest.fn(
    (blocks: string[]) =>
      new Promise<Layout>((resolve, reject) => {
        const release = (fail = false) => {
          if (fail) return reject(new ApiError("Database is down", 500))
          stored = blocks
          resolve({ blocks, is_default: false })
        }
        waiting.push({ blocks, release })
        if (!hold) release()
      }),
  )
  const reset = jest.fn(async () => {
    stored = null
  })
  const repository: LayoutRepository = { get, save, reset }
  return { repository, get, save, reset, waiting, stored: () => stored }
}

interface Options {
  state?: StockState
  layouts?: LayoutRepository
  inventory?: (inventory: Inventory) => Inventory
  symbols?: Partial<SymbolRepository>
}

function repositories({ state = "normal", inventory, symbols, layouts }: Options) {
  const stock = stockFixture(state)
  const stored = inventoryFixture(state === "fund" ? "fund" : "company").inventory
  const read = jest.fn(async () => (inventory ? inventory(stored) : stored))
  return {
    symbol: stock.symbol,
    getInventory: read,
    all: {
      layouts: layouts ?? server().repository,
      agents: { getAll: async () => stockAgents },
      symbols: fakeSymbolRepository({
        getExplanations: async () => stock.explanations,
        getInventory: read,
        getResults: async () => stock.results,
        getRecommendation: async () => {
          if (!stock.recommendation) throw new ApiError("none", 404)
          return stock.recommendation
        },
        getOutcomes: async () => symbolTrackRecord,
        getFilingNews: async () => ({ ...filingNews, status: "off" as const, lines: [] }),
        ...symbols,
      }),
    },
  }
}

async function regular(options: Options = {}) {
  const set = repositories(options)
  const view = renderWithProviders(<StockPage symbol={set.symbol} />, set.all)
  // The stored rows are on screen: a figure and the chart don't depend on the layout
  // A failed inventory is tried once more, a second later
  await screen.findByRole("region", { name: "מה קורה עכשיו?" }, { timeout: 3000 })
  await act(async () => {})
  return { ...view, getInventory: set.getInventory }
}

const region = (name: string) => screen.getByRole("region", { name })
const text = (name: string) => region(name).textContent!
const figures = (name: string) => [...region(name).querySelectorAll("dt")].map((e) => e.textContent)
const card = (id: string) => document.querySelector<HTMLElement>(`[data-block="${id}"]`)
const sentenceText = (id: string, state: StockState = "normal") =>
  stockFixture(state)
    .explanations.questions.flatMap((q) => q.sentences)
    .find((s) => s.id === id)!.text
/** A sentence without its closing figure, which the page wraps in an element of its own. */
const start = (id: string, state: StockState = "normal") => sentenceText(id, state).split(/[0-9{]/)[0]!.trim()

async function startArranging(by = user()) {
  await by.click(await screen.findByRole("button", { name: "סידור הדף" }))
  return by
}
const line = (id: string) => document.querySelector<HTMLElement>(`[data-line="${id}"]`)!
const press = (id: string, name: "הסר" | "הזזה למעלה" | "הזזה למטה") =>
  within(line(id)).getByRole("button", { name: new RegExp(`^${name}`) })
const listed = (name: string) =>
  [...region(name).querySelectorAll("[data-line]")].map((e) => e.getAttribute("data-line"))

describe("the drawing rules", () => {
  const questions = (state: StockState) => stockFixture(state).explanations.questions

  it.each(["normal", "missing", "unfit", "differs", "fund"] as const)(
    "leave every question of %s as it is under the default layout",
    (state) => {
      for (const question of questions(state)) {
        const drawn = arrange(question, DEFAULT, BLOCKS)
        expect(drawn.sentences).toEqual(asIs(question).sentences)
        expect([drawn.description, drawn.lesson, drawn.cards]).toEqual([true, true, []])
        expect(["moat", "recommendation", "technicals"].every(drawn.view)).toBe(true)
        for (const s of question.sentences) expect(drawn.has(s.id)).toBe(true)
      }
    },
  )

  it("take a removed block's sentences out of every question", () => {
    const all = questions("normal").flatMap((q) => arrange(q, without("earnings.next_report"), BLOCKS).sentences)
    expect(all.map((s) => s.id)).not.toContain("now.next_report")
    expect(all.map((s) => s.id)).not.toContain("change_mind.report")
    expect(all.map((s) => s.id)).toContain("change_mind.distance")
  })

  it("draw listed sentences in list order, each followed by the ones no listed block of it owns", () => {
    const now = questions("normal").find((q) => q.id === "change_mind")!
    // change_mind.report belongs to a block of "now": it stays behind the sentence it follows
    expect(arrange(now, DEFAULT, BLOCKS).sentences.map((s) => s.id)).toEqual(now.sentences.map((s) => s.id))
    const business = questions("normal").find((q) => q.id === "business")!
    const moved = swap(DEFAULT, "moat.gross_margin", "financial_history.fcf_growth")
    expect(arrange(business, moved, BLOCKS).sentences.map((s) => s.id)).toEqual([
      "business.cash_flow",
      "business.margin_swing",
      "business.gross_margin",
      "business.factors",
    ])
    const price = questions("unfit").find((q) => q.id === "price")!
    // price.model_unfit is owned by no block: first stays first, whatever is listed
    expect(arrange(price, without("fundamentals.multiples"), BLOCKS).sentences.map((s) => s.id)).toEqual([
      "price.model_unfit",
    ])
    expect(arrange(price, [], BLOCKS).sentences.map((s) => s.id)).toEqual(["price.model_unfit"])
  })

  it("never take a fixed block's sentence, such as the warning that the model fits badly", () => {
    const price = questions("normal").find((q) => q.id === "price")!
    const weak = { ...price.sentences[0]!, id: "price.weak_fit" }
    const warned = { ...price, sentences: [price.sentences[0]!, weak] }
    expect(arrange(warned, [], BLOCKS).sentences.map((s) => s.id)).toEqual(["price.weak_fit"])
  })

  it("give each question its added cards in list order, and no other", () => {
    const layout = [...DEFAULT, "risk.liquidity_trend", "moat.intangibles", "risk.short_ratio"]
    const risk = questions("normal").find((q) => q.id === "risk")!
    expect(arrange(risk, layout, BLOCKS).cards.map((b) => b.id)).toEqual(["risk.liquidity_trend", "risk.short_ratio"])
  })

  it("list each listed block once, and move it only among its own kind", () => {
    const layout = [...DEFAULT, "risk.short_ratio", "risk.keywords", "gone.block"]
    const risk = lines("risk", layout, BLOCKS)
    expect(risk.map((l) => [l.block.id, l.kind])).toEqual([
      ["risk.debt", "sentence"],
      ["risk.current_ratio", "sentence"],
      ["risk.beta", "sentence"],
      ["risk.view", "placed"],
      ["risk.short_ratio", "card"],
      ["risk.keywords", "card"],
    ])
    expect(neighbour(risk, "risk.beta", 1)).toBeUndefined()
    expect(neighbour(risk, "risk.short_ratio", -1)).toBeUndefined()
    expect(neighbour(risk, "risk.short_ratio", 1)).toBe("risk.keywords")
    expect(neighbour(risk, "risk.view", -1)).toBeUndefined()
  })
})

describe("the regular page under a layout", () => {
  it("is exactly as before under the default layout", async () => {
    // Before: a layout that was never saved is not applied at all
    const before = await regular()
    await screen.findByRole("button", { name: "סידור הדף" })
    const html = before.container.innerHTML
    before.unmount()

    // The same list, saved, so every rule runs
    const after = await regular({ layouts: server([...DEFAULT]).repository })
    await screen.findByRole("button", { name: "סידור הדף" })
    expect(after.container.innerHTML).toBe(html)
    expect(document.querySelector("[data-block]")).toBeNull()
  })

  it("drops a removed block's sentence and figure, and keeps the seven titles", async () => {
    await regular({ layouts: server(without("risk.debt")).repository })
    expect(text("מה יכול להשתבש?")).not.toContain(start("risk.debt"))
    expect(figures("מה יכול להשתבש?").join()).not.toContain("חוב להון")
    expect(figures("מה יכול להשתבש?")).toHaveLength(2)
  })

  it("keeps a slot two blocks feed while either is listed, on the listed one's figure", async () => {
    const one = await regular({ layouts: server(without("growth.latest_revenue")).repository })
    expect(figures("האם היא צומחת?").join()).toContain("CAGR")
    one.unmount()

    await regular({ layouts: server(without("growth.latest_revenue", "financial_history.revenue_growth")).repository })
    expect(figures("האם היא צומחת?")).toHaveLength(1)
    expect(figures("האם היא צומחת?").join()).not.toContain("CAGR")
  })

  it("says a listed block's figure is missing and never borrows the removed one's", async () => {
    // JPM's growth agent hasn't run: the trend stands in for the latest year
    await regular({ state: "missing", layouts: server(without("financial_history.revenue_growth")).repository })
    const slot = region("האם היא צומחת?").querySelector("dl > div")!
    expect(slot).toHaveTextContent("צמיחה בהכנסות")
    expect(slot).toHaveTextContent("אין נתון")
  })

  it("keeps the fixed blocks, the unowned sentences and every title under an empty layout", async () => {
    await regular({ state: "unfit", layouts: server([]).repository })
    expect(screen.getAllByRole("heading", { level: 2 }).filter((h) => h.textContent!.endsWith("?"))).toHaveLength(7)
    expect(text("האם היא יקרה?")).toContain(start("price.model_unfit", "unfit"))
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument()
    expect(screen.getByRole("region", { name: "הקריאה" })).toBeInTheDocument()
    expect(screen.queryByText("מי אמר את זה")).not.toBeInTheDocument()
  })

  it("removes the description, the lesson and an agent's row", async () => {
    const before = await regular()
    expect(within(region("מה החברה עושה?")).getByText("מקור באנגלית, מאת ספק הנתונים")).toBeInTheDocument()
    expect(within(region("האם העסק טוב?")).getByText("יתרון תחרותי")).toBeInTheDocument()
    expect(within(region("מה ישנה את דעתנו?")).getByText("הלקח האחרון מתוצאות העבר")).toBeInTheDocument()
    before.unmount()

    await regular({
      layouts: server(without("broad_analysis.description", "moat.view", "outcome_review.lessons")).repository,
    })
    expect(text("מה החברה עושה?")).not.toContain("מאת ספק הנתונים")
    expect(within(region("האם העסק טוב?")).queryByText("יתרון תחרותי")).not.toBeInTheDocument()
    expect(text("מה ישנה את דעתנו?")).not.toContain("הלקח האחרון")
  })

  it("draws an added card under its question, also a question that has only cards", async () => {
    await regular({ layouts: server(["risk.short_ratio", "recommendation.breakdown"]).repository })
    await waitFor(() => expect(card("risk.short_ratio")).not.toBeNull())
    expect(region("מה יכול להשתבש?")).toContainElement(card("risk.short_ratio"))
    expect(region("מה ישנה את דעתנו?")).toContainElement(card("recommendation.breakdown"))
    expect(within(card("risk.short_ratio")!).queryByRole("button", { name: /הסר|הוסף/ })).not.toBeInTheDocument()
  })

  it("draws a listed card that has no data, with its reason", async () => {
    await regular({
      layouts: server([...DEFAULT, "risk.short_ratio"]).repository,
      inventory: (i) => withMissing(i, ["risk.short_ratio"]),
    })
    await waitFor(() => expect(card("risk.short_ratio")).toHaveTextContent("ספק הנתונים לא החזיר אותו"))
  })

  it("draws only the cards of what is happening now on a fund", async () => {
    await regular({ state: "fund", layouts: server([...DEFAULT, "risk.short_ratio", "market_scanner.trading"]).repository })
    await waitFor(() => expect(card("market_scanner.trading")).not.toBeNull())
    expect(card("risk.short_ratio")).toBeNull()
    await startArranging()
    expect(screen.getAllByRole("list", { name: /^הפריטים בדף/ })).toHaveLength(1)
  })

  it("shows the default and says so when the layout can't be read, and offers no arranging", async () => {
    const layouts = server()
    layouts.get.mockRejectedValue(new ApiError("down", 502))
    await regular({ layouts: layouts.repository })
    expect(screen.getByText(/הסידור השמור לא נטען/)).toBeInTheDocument()
    expect(text("מה יכול להשתבש?")).toContain(start("risk.debt"))
    expect(screen.queryByRole("button", { name: "סידור הדף" })).not.toBeInTheDocument()
    expect(layouts.save).not.toHaveBeenCalled()
  })

  it("shows the default and says so when a saved layout can't be applied", async () => {
    await regular({
      layouts: server([]).repository,
      symbols: { getInventory: async () => Promise.reject(new ApiError("down", 502)) },
    })
    expect(await screen.findByText(/מוצג הדף בלי הסידור השמור/)).toBeInTheDocument()
    expect(text("מה יכול להשתבש?")).toContain(start("risk.debt"))
    expect(screen.queryByRole("button", { name: "סידור הדף" })).not.toBeInTheDocument()
  })
})

describe("arranging", () => {
  it("lists each question's blocks in layout order, with a note on one that draws nothing", async () => {
    await regular({
      state: "missing",
      layouts: server(swap(DEFAULT, "risk.debt", "risk.beta")).repository,
    })
    await startArranging()
    expect(screen.getByRole("button", { name: "סידור הדף" })).toHaveAttribute("aria-pressed", "true")
    expect(listed("מה יכול להשתבש?")).toEqual(["risk.beta", "risk.current_ratio", "risk.debt", "risk.view"])
    expect(press("risk.beta", "הזזה למעלה")).toBeDisabled()
    expect(press("risk.debt", "הזזה למטה")).toBeDisabled()
    expect(within(line("risk.view")).getAllByRole("button")).toHaveLength(1)
    expect(line("growth.latest_revenue")).toHaveTextContent("לא מציג כלום במניה הזאת")
    expect(line("risk.debt")).not.toHaveTextContent("לא מציג כלום")
  })

  it("moves by keyboard, keeps focus on the line and says where it went", async () => {
    const layouts = server()
    await regular({ layouts: layouts.repository })
    const by = await startArranging()
    press("risk.debt", "הזזה למטה").focus()
    await by.keyboard("{Enter}")
    await waitFor(() => expect(listed("מה יכול להשתבש?")[1]).toBe("risk.debt"))
    expect(press("risk.debt", "הזזה למטה")).toHaveFocus()
    expect(screen.getByText("״חוב מול הון״ הועבר למטה, מקום 2 מתוך 3.", { exact: false })).toHaveAttribute("role", "status")
    // At the end the pressed button is disabled: focus goes to the opposite one
    await by.keyboard("{Enter}")
    await waitFor(() => expect(press("risk.debt", "הזזה למעלה")).toHaveFocus())
    expect(press("risk.debt", "הזזה למטה")).toBeDisabled()
    expect(text("מה יכול להשתבש?").indexOf(start("risk.beta"))).toBeLessThan(
      text("מה יכול להשתבש?").indexOf(start("risk.debt")),
    )
  })

  it("moves focus to the next line's remove, then the previous, then the question", async () => {
    await regular({ layouts: server(["risk.debt", "risk.current_ratio", "risk.beta"]).repository })
    const by = await startArranging()
    press("risk.current_ratio", "הסר").focus()
    await by.keyboard("{Enter}")
    await waitFor(() => expect(press("risk.beta", "הסר")).toHaveFocus())
    await by.keyboard("{Enter}")
    await waitFor(() => expect(press("risk.debt", "הסר")).toHaveFocus())
    await by.keyboard("{Enter}")
    await waitFor(() => expect(within(region("מה יכול להשתבש?")).getByRole("heading", { level: 2 })).toHaveFocus())
  })
})

describe("saving", () => {
  it("shows the change at once, and takes it back with a message when the save fails", async () => {
    const layouts = server(null, true)
    await regular({ layouts: layouts.repository })
    const by = await startArranging()
    await by.click(press("risk.debt", "הסר"))
    await waitFor(() => expect(text("מה יכול להשתבש?")).not.toContain(start("risk.debt")))
    expect(layouts.save).toHaveBeenCalledTimes(1)
    // Nothing can be read back: only the confirmed list brings the block back
    layouts.get.mockRejectedValue(new ApiError("down", 502))
    await act(async () => layouts.waiting[0]!.release(true))
    await waitFor(() => expect(text("מה יכול להשתבש?")).toContain(start("risk.debt")))
    expect(line("risk.debt")).toBeInTheDocument()
    expect(screen.getAllByText("השינוי לא נשמר").length).toBeGreaterThan(0)
    expect(screen.queryByRole("button", { name: "חזרה לברירת המחדל" })).not.toBeInTheDocument()
  })

  it("sends one save at a time, the last with every press", async () => {
    const layouts = server(null, true)
    await regular({ layouts: layouts.repository })
    const by = await startArranging()
    await by.click(press("risk.debt", "הסר"))
    await by.click(press("risk.beta", "הסר"))
    await by.click(press("moat.gross_margin", "הסר"))
    await waitFor(() => expect(line("moat.gross_margin")).toBeNull())
    expect(layouts.save).toHaveBeenCalledTimes(1)
    await act(async () => layouts.waiting[0]!.release())
    await waitFor(() => expect(layouts.save).toHaveBeenCalledTimes(2))
    await act(async () => layouts.waiting[1]!.release())
    await waitFor(() => expect(layouts.stored()).toEqual(without("risk.debt", "risk.beta", "moat.gross_margin")))
    // The press the first save already carried sends nothing more
    expect(layouts.save).toHaveBeenCalledTimes(2)
    expect(line("risk.debt")).toBeNull()
  })

  it("resets only after the saves before it", async () => {
    const layouts = server(without("risk.beta"), true)
    await regular({ layouts: layouts.repository })
    const by = await startArranging()
    await by.click(press("risk.debt", "הסר"))
    await by.click(screen.getByRole("button", { name: "חזרה לברירת המחדל" }))
    await by.click(screen.getByRole("button", { name: "כן, לחזור" }))
    expect(layouts.reset).not.toHaveBeenCalled()
    await act(async () => layouts.waiting[0]!.release())
    await waitFor(() => expect(line("risk.beta")).toBeInTheDocument())
    expect(layouts.stored()).toBeNull()
  })

  it("isn't overwritten by a read that lands while a save is waiting", async () => {
    const layouts = server(null, true)
    const { queryClient } = await regular({ layouts: layouts.repository })
    const by = await startArranging()
    await by.click(press("risk.debt", "הסר"))
    await by.click(press("risk.beta", "הסר"))
    // As a return to the tab does: the server still has the old list
    await act(() => queryClient.refetchQueries({ queryKey: ["layouts", "stock"] }))
    expect(line("risk.debt")).toBeNull()
    await act(async () => layouts.waiting[0]!.release())
    await waitFor(() => expect(layouts.save).toHaveBeenCalledTimes(2))
    await act(async () => layouts.waiting[1]!.release())
    await waitFor(() => expect(layouts.stored()).toEqual(without("risk.debt", "risk.beta")))
  })

  it("applies a second quick move to the list the first one left", async () => {
    const layouts = server(null, true)
    await regular({ layouts: layouts.repository })
    await startArranging()
    const down = press("risk.debt", "הזזה למטה")
    // Both presses before the page has drawn the first
    act(() => {
      down.click()
      down.click()
    })
    await waitFor(() => expect(listed("מה יכול להשתבש?")).toEqual(["risk.current_ratio", "risk.beta", "risk.debt", "risk.view"]))
  })

  it("reads the inventory again after a save", async () => {
    const { getInventory } = await regular()
    const by = await startArranging()
    expect(getInventory).toHaveBeenCalledTimes(1)
    await by.click(press("risk.debt", "הסר"))
    await waitFor(() => expect(getInventory).toHaveBeenCalledTimes(2))
  })

  it("asks before going back to the default, then puts focus on the arrange button", async () => {
    const layouts = server(without("risk.debt"))
    await regular({ layouts: layouts.repository })
    const by = await startArranging()
    const reset = screen.getByRole("button", { name: "חזרה לברירת המחדל" })
    await by.click(reset)
    const dialog = screen.getByRole("dialog", { name: "לחזור לברירת המחדל?" })
    expect(within(dialog).getByRole("button", { name: "ביטול" })).toHaveFocus()
    await by.keyboard("{Escape}")
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    expect(reset).toHaveFocus()
    expect(layouts.reset).not.toHaveBeenCalled()

    await by.keyboard("{Enter}")
    await by.click(screen.getByRole("button", { name: "כן, לחזור" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "סידור הדף" })).toHaveFocus())
    expect(layouts.reset).toHaveBeenCalledTimes(1)
    expect(line("risk.debt")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "חזרה לברירת המחדל" })).not.toBeInTheDocument()
    expect(screen.getByText("הדף חזר לברירת המחדל.")).toHaveAttribute("role", "status")
  })

  it("keeps the dialog open with a message when the reset fails", async () => {
    const layouts = server(without("risk.debt"))
    layouts.reset.mockRejectedValue(new ApiError("down", 500))
    await regular({ layouts: layouts.repository })
    const by = await startArranging()
    await by.click(screen.getByRole("button", { name: "חזרה לברירת המחדל" }))
    await by.click(screen.getByRole("button", { name: "כן, לחזור" }))
    expect(await within(screen.getByRole("dialog")).findByRole("alert")).toHaveTextContent("נכשלה")
  })

  it("shows the default after a few seconds when the read hangs, and offers no saving", async () => {
    const layouts = server()
    layouts.get.mockReturnValue(new Promise<Layout>(() => undefined))
    const set = repositories({ layouts: layouts.repository })
    renderWithProviders(<StockPage symbol={set.symbol} />, set.all)
    await act(async () => {
      await jest.advanceTimersByTimeAsync(4_000)
    })
    expect(screen.queryByRole("region", { name: "מה קורה עכשיו?" })).not.toBeInTheDocument()
    await act(async () => {
      await jest.advanceTimersByTimeAsync(2_000)
    })
    expect(screen.getByText(/הסידור השמור לא נטען/)).toBeInTheDocument()
    expect(text("מה יכול להשתבש?")).toContain(start("risk.debt"))
    expect(screen.queryByRole("button", { name: "סידור הדף" })).not.toBeInTheDocument()
  })

  it("sends the next press while the inventory read after a save is still out", async () => {
    const layouts = server()
    const stored = inventoryFixture("company").inventory
    let reads = 0
    await regular({
      layouts: layouts.repository,
      symbols: { getInventory: () => (reads++ ? new Promise<Inventory>(() => undefined) : Promise.resolve(stored)) },
    })
    const by = await startArranging()
    await by.click(press("risk.debt", "הסר"))
    await waitFor(() => expect(reads).toBe(2))
    await by.click(press("risk.beta", "הסר"))
    await waitFor(() => expect(layouts.stored()).toEqual(without("risk.debt", "risk.beta")))
  })

  it("says what really happened when a save is refused, and says the same press again", async () => {
    const layouts = server(null, true)
    await regular({ layouts: layouts.repository })
    const by = await startArranging()
    const region = () => screen.getAllByRole("status").find((e) => e.matches("p.sr-only"))!
    for (const attempt of [0, 1]) {
      await by.click(press("risk.debt", "הסר"))
      await waitFor(() => expect(region()).toHaveTextContent("״חוב מול הון״ הוסר מהדף הרגיל."))
      await act(async () => layouts.waiting[attempt]!.release(true))
      await waitFor(() => expect(region()).toHaveTextContent("השינוי לא נשמר"))
      expect(region()).not.toHaveTextContent("הוסר")
      await waitFor(() => expect(line("risk.debt")).toBeInTheDocument())
    }
  })

  it("leaves focus alone once a press has been dealt with", async () => {
    const layouts = server()
    const { queryClient } = await regular({ layouts: layouts.repository })
    const by = await startArranging()
    await by.click(press("risk.debt", "הסר"))
    await waitFor(() => expect(press("risk.current_ratio", "הסר")).toHaveFocus())
    await act(async () => {})
    act(() => (document.activeElement as HTMLElement).blur())
    // A later change of the list, as from another tab
    await act(async () => queryClient.setQueryData(["layouts", "stock"], { blocks: without("risk.beta"), is_default: false }))
    await waitFor(() => expect(line("risk.beta")).toBeNull())
    expect(document.body).toHaveFocus()
  })

  it("puts focus on the message when the layout can't be read after a reset", async () => {
    const layouts = server(without("risk.debt"))
    await regular({ layouts: layouts.repository })
    const by = await startArranging()
    layouts.get.mockRejectedValue(new ApiError("down", 502))
    await by.click(screen.getByRole("button", { name: "חזרה לברירת המחדל" }))
    await by.click(screen.getByRole("button", { name: "כן, לחזור" }))
    // The read is tried once more, a second later
    await waitFor(() => expect(screen.getByText(/הסידור השמור לא נטען/)).toHaveFocus(), { timeout: 3000 })
  })

  it("treats a layout unread after a reset as unknown", async () => {
    const layouts = server(without("risk.debt"))
    await regular({ layouts: layouts.repository })
    const by = await startArranging()
    layouts.get.mockRejectedValue(new ApiError("down", 502))
    await by.click(screen.getByRole("button", { name: "חזרה לברירת המחדל" }))
    await by.click(screen.getByRole("button", { name: "כן, לחזור" }))
    expect(await screen.findByText(/הסידור השמור לא נטען/, {}, { timeout: 3000 })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "סידור הדף" })).not.toBeInTheDocument()
    expect(layouts.save).not.toHaveBeenCalled()
  })
})

describe("the confirmation dialog while its action runs", () => {
  const dialog = (props: { busy?: boolean; failed?: string }, onCancel: () => void) => (
    <ConfirmDialog title="t" body="b" confirm="yes" cancel="no" onConfirm={jest.fn()} onCancel={onCancel} {...props} />
  )

  it("holds both buttons, keeps focus and ignores Escape", () => {
    const onCancel = jest.fn()
    const view = render(dialog({}, onCancel))
    view.rerender(dialog({ busy: true }, onCancel))
    expect(screen.getByRole("button", { name: "yes" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "no" })).toBeDisabled()
    expect(screen.getByRole("dialog")).toHaveFocus()
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" })
    expect(onCancel).not.toHaveBeenCalled()
    // Escape as the browser reports it
    fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }))
    expect(onCancel).not.toHaveBeenCalled()
  })

  it("puts focus back on cancel when the action fails", () => {
    const view = render(dialog({}, jest.fn()))
    view.rerender(dialog({ busy: true }, jest.fn()))
    view.rerender(dialog({ failed: "no luck" }, jest.fn()))
    expect(screen.getByRole("button", { name: "no" })).toHaveFocus()
  })
})

describe("adding and removing on the extended page", () => {
  async function extended(layouts: LayoutRepository, inventory?: Options["inventory"]) {
    const set = repositories({ layouts, inventory })
    renderWithProviders(<ExtendedPage symbol={set.symbol} />, set.all)
    await screen.findByRole("group", { name: "סינון לפי סטטוס" })
    return set
  }
  const button = (id: string) => card(id)!.querySelector<HTMLButtonElement>("[data-act]")

  /** The server's statuses follow its layout. */
  const following = (layouts: ReturnType<typeof server>) => (inventory: Inventory) => ({
    ...inventory,
    blocks: inventory.blocks.map((b) => {
      if (b.drawing !== "card" && b.drawing !== "native") return b
      if (b.status === "missing") return b
      const on = (layouts.stored() ?? DEFAULT).includes(b.id)
      return { ...b, status: on ? ("shown" as const) : ("stored_not_shown" as const) }
    }),
  })

  it("offers remove on a listed block, add on a stored one, and nothing on the rest", async () => {
    await extended(server().repository, (i) => withMissing(i, ["risk.short_ratio"]))
    await waitFor(() => expect(button("risk.debt")).toHaveTextContent("הסר"))
    expect(button("risk.keywords")).toHaveTextContent("הוסף לדף הרגיל")
    for (const id of ["recommendation.call", "broad_analysis.name", "risk.risk_factors", "risk.short_ratio"]) {
      expect(button(id)).toBeNull()
    }
  })

  it("is one button that changes its words and keeps the focus", async () => {
    const layouts = server()
    const { getInventory } = await extended(layouts.repository, following(layouts))
    const by = user()
    await waitFor(() => expect(button("risk.keywords")).not.toBeNull())
    const pressed = button("risk.keywords")!
    pressed.focus()
    await by.keyboard("{Enter}")
    await waitFor(() => expect(pressed).toHaveTextContent("הסר"))
    expect(pressed).toHaveFocus()
    expect(screen.getByText(/נוסף לדף הרגיל/)).toHaveAttribute("role", "status")
    await waitFor(() => expect(getInventory).toHaveBeenCalledTimes(2))
    expect(layouts.stored()).toEqual([...DEFAULT, "risk.keywords"])
    await by.keyboard("{Enter}")
    await waitFor(() => expect(pressed).toHaveTextContent("הוסף לדף הרגיל"))
    expect(pressed).toHaveFocus()
    expect(screen.getByText(/הוסר מהדף הרגיל/)).toBeInTheDocument()
  })

  it("puts focus on the card's title when its button goes", async () => {
    // A block the server still calls shown after it is removed, like a view under a model's call
    await extended(server().repository)
    const by = user()
    await waitFor(() => expect(button("recommendation.view")).not.toBeNull())
    button("recommendation.view")!.focus()
    await by.keyboard("{Enter}")
    await waitFor(() => expect(button("recommendation.view")).toBeNull())
    expect(within(card("recommendation.view")!).getByRole("heading", { level: 3 })).toHaveFocus()
  })

  it("leaves focus alone on a later render, once the card's title has had it", async () => {
    const layouts = server()
    const set = repositories({ layouts: layouts.repository })
    const { queryClient } = renderWithProviders(<ExtendedPage symbol={set.symbol} />, set.all)
    await screen.findByRole("group", { name: "סינון לפי סטטוס" })
    await waitFor(() => expect(button("recommendation.view")).not.toBeNull())
    button("recommendation.view")!.focus()
    await user().keyboard("{Enter}")
    const title = () => within(card("recommendation.view")!).getByRole("heading", { level: 3 })
    await waitFor(() => expect(title()).toHaveFocus())
    await act(async () => {})
    act(() => title().blur())
    const later = without("recommendation.view", "risk.beta")
    await act(async () => queryClient.setQueryData(["layouts", "stock"], { blocks: later, is_default: false }))
    await waitFor(() => expect(button("risk.beta")).toBeNull())
    expect(document.body).toHaveFocus()
  })

  it("never offers to add back a card that has no data, even while the removal is saving", async () => {
    const layouts = server([...DEFAULT, "risk.short_ratio"], true)
    await extended(layouts.repository, (i) => withMissing(i, ["risk.short_ratio"]))
    await waitFor(() => expect(button("risk.short_ratio")).toHaveTextContent("הסר"))
    await user().click(button("risk.short_ratio")!)
    await waitFor(() => expect(layouts.save).toHaveBeenCalled())
    expect(button("risk.short_ratio")).toBeNull()
  })

  it("keeps a pressed card in a filtered list until the filter changes", async () => {
    const layouts = server()
    const { getInventory } = await extended(layouts.repository, following(layouts))
    const by = user()
    const filter = screen.getByRole("group", { name: "סינון לפי סטטוס" })
    const hidden = within(filter).getByRole("button", { name: /שמור ולא מוצג/ })
    await by.click(hidden)
    const pressed = button("risk.keywords")!
    await by.click(pressed)
    await waitFor(() => expect(getInventory).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(card("risk.keywords")).toHaveTextContent("קיים ומוצג"))
    expect(pressed).toHaveFocus()
    await by.click(hidden)
    await by.click(hidden)
    expect(card("risk.keywords")).toBeNull()
  })

  it("has no button at all while the layout is unknown", async () => {
    const layouts = server()
    layouts.get.mockRejectedValue(new ApiError("down", 502))
    await extended(layouts.repository)
    expect(await screen.findByText(/הסידור השמור לא נטען/, {}, { timeout: 3000 })).toBeInTheDocument()
    expect(document.querySelector("[data-act]")).toBeNull()
  })
})
