import { act, fireEvent, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { BLOCK_FIGURES } from "@/components/features/extended/block-figures"
import { ExtendedPage } from "@/components/features/extended/extended-page"
import { fullRows } from "@/components/features/extended/layout"
import { ApiError } from "@/lib/api/client"
import type { SymbolRepository } from "@/lib/api/repositories"
import { BLOCK_MEANINGS } from "@/lib/i18n/blocks"
import { failedRun, recommendation, symbolTrackRecord } from "@/test/fixtures"
import { inventoryFixture, REASONS, STATES, withMissing, type ExtendedState } from "@/test/inventory-fixtures"
import { fakeSymbolRepository, pending, renderWithProviders } from "@/test/render"
import { stockAgents } from "@/test/stock-fixtures"
import { RecommendationSchema, type AgentResult, type AgentRun, type Inventory } from "@/types/api"

const TITLES = [
  "מה החברה עושה?",
  "האם העסק טוב?",
  "האם היא צומחת?",
  "האם היא יקרה?",
  "מה יכול להשתבש?",
  "מה קורה עכשיו?",
  "מה ישנה את דעתנו?",
]

beforeEach(() => {
  jest.useFakeTimers({ advanceTimers: true, now: new Date("2026-12-25T12:00:00Z") })
})
afterEach(() => jest.useRealTimers())

interface Change {
  inventory?: (inventory: Inventory) => Inventory
  results?: (results: AgentResult[]) => void
  symbols?: Partial<SymbolRepository>
  runs?: AgentRun[]
}

function show(state: ExtendedState = "company", change: Change = {}) {
  const fixture = inventoryFixture(state)
  const inventory = change.inventory ? change.inventory(fixture.inventory) : fixture.inventory
  change.results?.(fixture.results)
  const stored = fixture.results.find((r) => r.agent_type === "recommendation")?.result
  const symbols = fakeSymbolRepository({
    getInventory: async () => inventory,
    getResults: async () => fixture.results,
    getRecommendation: async () =>
      RecommendationSchema.parse({
        ...recommendation,
        ...stored,
        symbol: inventory.symbol,
        run_date: inventory.run_date,
        explanation: null,
      }),
    getOutcomes: async () => symbolTrackRecord,
    ...change.symbols,
  })
  return {
    inventory,
    ...renderWithProviders(<ExtendedPage symbol={inventory.symbol} />, {
      symbols,
      agents: { getAll: async () => stockAgents },
      runs: { getAll: async () => change.runs ?? [], create: jest.fn() },
    }),
  }
}

async function loaded() {
  await screen.findByRole("group", { name: "סינון לפי סטטוס" })
}

function card(id: string): HTMLElement {
  const found = document.querySelector<HTMLElement>(`[data-block="${id}"]`)
  if (!found) throw new Error(`no block ${id}`)
  return found
}

const section = (title: string) => screen.getByRole("region", { name: title })

describe("the extended page", () => {
  it("has the seven questions in order, with every block under its own", async () => {
    const { inventory } = show()
    await loaded()
    const headings = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)
    expect(headings.filter((t) => TITLES.includes(t ?? ""))).toEqual(TITLES)
    const ids = TITLES.map((title) => [...section(title).querySelectorAll("[data-block]")].map((e) => e.getAttribute("data-block")))
    expect(ids.flat().sort()).toEqual(inventory.blocks.map((b) => b.id).sort())
    const questions = ["company", "business", "growth", "price", "risk", "now", "change_mind"]
    ids.forEach((inQuestion, i) => {
      for (const id of inQuestion) expect(inventory.blocks.find((b) => b.id === id)!.question).toBe(questions[i])
    })
  })

  it.each([
    ["moat.gross_margin", "קיים ומוצג", "יתרון תחרותי"],
    ["moat.intangibles", "שמור ולא מוצג", "יתרון תחרותי"],
    ["risk.risk_factors", "נמשך ולא נשמר", "סיכונים"],
  ])("gives %s its status in words, its agent and its data date", async (id, status, agent) => {
    show()
    await loaded()
    const block = card(id)
    expect(within(block).getByText(status)).toBeInTheDocument()
    expect(block).toHaveTextContent(agent)
    expect(block).toHaveTextContent("תאריך הנתונים: 24.12.2026")
  })

  it.each(REASONS)("says why a block is missing: %s", async (reason, text) => {
    show("company", {
      inventory: (i) => ({
        ...i,
        blocks: i.blocks.map((b) =>
          b.id === "risk.beta" ? { ...b, status: "missing", reason, reason_text: text, data_date: null } : b,
        ),
      }),
    })
    await loaded()
    const block = card("risk.beta")
    expect(within(block).getByText("חסר")).toBeInTheDocument()
    expect(within(block).getByText(text)).toBeInTheDocument()
    expect(block).toHaveTextContent("תאריך הנתונים: אין נתון")
    expect(block).toHaveTextContent("סיכונים")
    expect(block).not.toHaveTextContent("1.21")
    // Quiet: closed until asked for
    expect(block.closest("details")!.open).toBe(false)
  })

  it("gives every stored block that isn't shown a figure and a line on what it means", async () => {
    const { inventory } = show()
    await loaded()
    const hidden = inventory.blocks.filter((b) => b.status === "stored_not_shown")
    expect(hidden.length).toBeGreaterThan(20)
    for (const block of hidden) {
      const drawn = card(block.id)
      expect([block.id, BLOCK_MEANINGS[block.id]]).not.toContain(undefined)
      expect(drawn).toHaveTextContent(BLOCK_MEANINGS[block.id]!)
      // A figure, a chip, a bar or a table: never "no data" alone for a full result
      expect([block.id, drawn.querySelector("dd, li, table") !== null]).toEqual([block.id, true])
      expect([block.id, within(drawn).queryAllByText("אין נתון")]).toEqual([block.id, []])
    }
  })

  it("has a renderer for every block that holds data", () => {
    for (const state of STATES) {
      for (const block of inventoryFixture(state).inventory.blocks) {
        const notStored = ["broad_analysis.business_section", "growth.report_text", "risk.risk_factors"]
        if (notStored.includes(block.id) || block.id === `${block.agent}.view`) continue
        expect([block.id, BLOCK_FIGURES[block.id] !== undefined]).toEqual([block.id, true])
      }
    }
  })

  it("says אין נתון, not 0, for a figure stored as unknown", async () => {
    show("company", {
      results: (rows) => {
        const valuation = rows.find((r) => r.agent_type === "valuation")!.result
        valuation.ev_ebitda_value = 0
        valuation.discount_rate = 0
      },
    })
    await loaded()
    expect(card("valuation.methods")).toHaveTextContent("לפי מכפיל הענף (EV/EBITDA)אין נתון")
    expect(card("valuation.methods")).toHaveTextContent("1.70 טריליון")
    expect(card("valuation.assumptions")).toHaveTextContent("שיעור היווןאין נתון")
  })

  it("shows each agent's signal, confidence, weight, reasoning, gaps and rule violations", async () => {
    show("company", {
      results: (rows) => {
        Object.assign(rows.find((r) => r.agent_type === "moat")!.result, {
          reasoning: "Switching costs hold customers.",
          data_gaps: ["business_text"],
          contract_violations: ["bullish without a moat"],
        })
      },
    })
    await loaded()
    const view = card("moat.view")
    for (const text of ["חיובי", "90%", "משקל 15", "תרם +1.0", "נתונים חסרים: תיאור העסק מהדוחות"]) {
      expect(view).toHaveTextContent(text)
    }
    expect(view).toHaveTextContent("חריגות מהכללים (1)")
    expect(within(view).getByText("bullish without a moat").closest("[lang='en']")).not.toBeNull()
    const reasoning = within(view).getByText("Switching costs hold customers.")
    expect(reasoning.closest("details")!.open).toBe(false)
    expect(reasoning.closest("[lang='en']")).toHaveAttribute("dir", "ltr")
    expect(card("technicals.view")).toHaveTextContent("לא משפיע על הציון")
  })

  it("shows the call once", async () => {
    show()
    await loaded()
    const call = card("recommendation.call")
    expect(await within(call).findByRole("img", { name: "קריאה: קנייה (BUY)" })).toBeInTheDocument()
    expect(call).toHaveTextContent("סוכנים שדיווחו8")
  })

  it("puts no signal or confidence beside a figure, only the agent and the date", async () => {
    show()
    await loaded()
    for (const id of ["broad_analysis.name", "moat.intangibles", "recommendation.call"]) {
      // The last line of text; only the add or remove button comes after it (T-43)
      const meta = [...card(id).children].filter((e) => e.tagName !== "BUTTON").at(-1)
      expect(meta).toHaveTextContent(/^[^%]+תאריך הנתונים: 24\.12\.2026$/)
      expect(meta).not.toHaveTextContent(/חיובי|ניטרלי|שלילי|ביטחון/)
    }
  })

  it("shows a view the inventory calls missing as missing, never the stored row's words", async () => {
    const { inventory } = show("missing", {
      results: (rows) => {
        for (const row of rows) {
          if (["moat", "sentiment"].includes(row.agent_type)) row.result.reasoning = "Placeholder words of a run with no data"
        }
      },
    })
    await loaded()
    // Another view is drawn from its row, so the rows have arrived
    expect(await within(card("risk.view")).findByText("הנימוק של הסוכן")).toBeInTheDocument()
    const views = inventory.blocks.filter((b) => b.id === `${b.agent}.view` && b.status === "missing")
    expect(views.map((b) => b.id)).toEqual(["moat.view", "sentiment.view"])
    for (const view of views) {
      expect(card(view.id)).toHaveTextContent(view.reason_text!)
      expect(card(view.id)).not.toHaveTextContent("Placeholder words")
      expect(card(view.id)).not.toHaveTextContent("ביטחון")
      expect(within(card(view.id)).queryByText("הנימוק של הסוכן")).not.toBeInTheDocument()
    }
  })

  it("renders outside text as text", async () => {
    const hostile = '<img src=x onerror="alert(1)">'
    const { container } = show("company", {
      results: (rows) => {
        const broad = rows.find((r) => r.agent_type === "broad_analysis")!.result
        broad.evidence = { ...(broad.evidence as object), ceo: hostile, description: hostile }
        rows.find((r) => r.agent_type === "risk")!.result.risk_keywords = [hostile]
      },
    })
    await loaded()
    expect(within(card("broad_analysis.company_facts")).getByText(hostile)).toBeInTheDocument()
    expect(card("broad_analysis.company_facts")).toHaveTextContent("מקור באנגלית, מאת ספק הנתונים")
    expect(within(card("risk.keywords")).getByText(hostile)).toBeInTheDocument()
    expect(container.querySelector("img")).toBeNull()
  })

  it("keeps a model that doesn't fit closed, with a caution and no gain or loss colour", async () => {
    show("unfit")
    await loaded()
    const margin = card("valuation.margin_of_safety")
    const raw = margin.querySelector("details")!
    expect(raw.open).toBe(false)
    expect(raw).toHaveTextContent("+300.00%")
    expect(raw).toHaveTextContent("לבדיקה בלבד.")
    expect(margin).toHaveTextContent("מודל הערכת השווי לא מתאים")
    expect(card("valuation.view")).toHaveTextContent("מודל הערכת השווי לא מתאים")
    expect(section("האם היא יקרה?").querySelector(".text-ok, .text-bad")).toBeNull()
  })

  it("says for a fund why the company's blocks don't apply", async () => {
    show("fund", { symbols: { getRecommendation: () => Promise.reject(new ApiError("not found", 404)) } })
    await loaded()
    const block = card("moat.gross_margin")
    expect(within(block).getByText("לא רלוונטי לסוג ההשקעה הזה")).toBeInTheDocument()
    expect(card("technicals.trend")).toHaveTextContent("קיים ומוצג")
    // Said once above the closed list, not only inside it
    const business = section("האם העסק טוב?")
    const why = within(business).getAllByText("לא רלוונטי לסוג ההשקעה הזה")
    expect(why.filter((e) => e.closest("details") === business.querySelector("details"))).toHaveLength(1)
  })
})

const BIDI = "\u202E"

describe("a card whose rows aren't on hand", () => {
  const FIGURE = "moat.gross_margin"
  const VIEW = "moat.view"

  function claimsNothing(element: HTMLElement) {
    expect(element).not.toHaveTextContent("אין נתון")
    expect(element).not.toHaveTextContent("במבנה לא צפוי")
  }

  it("is a placeholder while they load", async () => {
    show("company", { symbols: { getResults: () => pending() } })
    await loaded()
    for (const id of [FIGURE, VIEW]) {
      expect(card(id)).toHaveTextContent("טוען את הנתון")
      expect(card(id).querySelector("[aria-busy=true]")).not.toBeNull()
      claimsNothing(card(id))
    }
  })

  it("agrees with the alert when they failed to load", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime })
    const getResults = jest.fn(async (): Promise<AgentResult[]> => {
      throw new ApiError("Rows are down", 502)
    })
    show("company", { symbols: { getResults } })
    await loaded()
    // The score history reads the same endpoint and reports for itself: take the page's alert
    const alert = (await screen.findByText(/את תוצאות הסוכנים/)).closest<HTMLElement>("[role=alert]")!
    expect(alert).toHaveTextContent("Rows are down")
    for (const id of [FIGURE, VIEW]) {
      expect(card(id)).toHaveTextContent("הנתון לא נטען. אפשר לנסות שוב למעלה.")
      claimsNothing(card(id))
    }
    const calls = getResults.mock.calls.length
    await user.click(within(alert).getByRole("button", { name: "ניסיון חוזר" }))
    await waitFor(() => expect(getResults.mock.calls.length).toBeGreaterThan(calls))
  })

  it("says the agent's row wasn't among those loaded", async () => {
    show("company", {
      results: (rows) => {
        rows.splice(0, rows.length, ...rows.filter((r) => r.agent_type !== "moat"))
      },
    })
    await loaded()
    for (const id of [FIGURE, VIEW]) {
      expect(await within(card(id)).findByText("התוצאה של הסוכן הזה לא נמצאה בתוצאות שנטענו.")).toBeInTheDocument()
      claimsNothing(card(id))
    }
  })

  it("says a stored view has a bad shape only when it has one", async () => {
    show("company", {
      results: (rows) => {
        rows.find((r) => r.agent_type === "moat")!.result.confidence = "high"
      },
    })
    await loaded()
    expect(await within(card(VIEW)).findByText(/במבנה לא צפוי/)).toBeInTheDocument()
    expect(card(FIGURE)).not.toHaveTextContent("במבנה לא צפוי")
  })
})

describe("what the figures draw", () => {
  const set = (agent: string, values: Record<string, unknown>) => (rows: AgentResult[]) => {
    Object.assign(rows.find((r) => r.agent_type === agent)!.result, values)
  }

  it("shows a stored 0 share of intangibles as 0, not as unknown", async () => {
    show("company", { results: set("moat", { intangibles_pct: 0 }) })
    await loaded()
    expect(await within(card("moat.intangibles")).findByText("0.0%")).toBeInTheDocument()
  })

  it("draws debt to equity on the debt item and the current ratio on its own", async () => {
    show("company", { results: set("risk", { debt_to_equity: 2.25, current_ratio: 1.75 }) })
    await loaded()
    expect(await within(card("risk.debt")).findByText("2.25")).toBeInTheDocument()
    expect(within(card("risk.current_ratio")).getByText("1.75")).toBeInTheDocument()
  })

  it("draws the net change of holdings, with its sign, apart from the concentration", async () => {
    show("company", { results: set("institutional", { net_share_change: 1234, top5_concentration: 0.5 }) })
    await loaded()
    expect(await within(card("institutional.ownership")).findByText("+1,234")).toBeInTheDocument()
    expect(card("institutional.ownership")).toHaveTextContent("שינוי נטו במניות+1,234")
  })

  it("keeps direction controls out of figures, reasoning, problems and compliance", async () => {
    show("company", {
      results: (rows) => {
        set("broad_analysis", { company_name: `Acme${BIDI}Corp` })(rows)
        // Drawn straight into the page, so only the reading of the stored value guards it
        set("moat", { moat_keywords: [`net${BIDI}work`] })(rows)
        set("moat", {
          reasoning: `Why${BIDI}so`,
          needs_review: [`Check${BIDI}this`],
          contract_violations: [`Broke${BIDI}rule`],
          compliance: {
            status: "flag",
            findings: [{ rule: `odd${BIDI}rule`, phrase: `sure${BIDI}thing`, severity: "flag" }],
            original_reasoning: null,
          },
          disclaimer: `Read${BIDI}me`,
        })(rows)
      },
    })
    await loaded()
    await within(card("moat.view")).findByText("Whyso")
    const view = card("moat.view")
    for (const clean of ["Checkthis", "Brokerule", "surething", "oddrule", "Readme"]) {
      expect(view).toHaveTextContent(clean)
    }
    expect(card("broad_analysis.name")).toHaveTextContent("AcmeCorp")
    expect(card("moat.keywords")).toHaveTextContent("network")
    expect(document.body.innerHTML).not.toContain(BIDI)
  })

  it("credits our own strings to no one outside", async () => {
    show()
    await loaded()
    await within(card("moat.gross_margin")).findByText("ממוצע")
    for (const id of ["sentiment.insiders", "sentiment.news", "fundamentals.factors", "risk.liquidity_trend"]) {
      expect(card(id)).toHaveTextContent("מקור באנגלית")
      expect(card(id)).not.toHaveTextContent("ספק הנתונים")
    }
  })

  it.each([
    ["valuation.margin_of_safety", "margin of safety"],
    ["moat.keywords", "moat"],
    ["financial_history.fcf_growth", "free cash flow"],
    ["financial_history.fcf_growth", "CAGR"],
    ["financial_history.revenue_growth", "CAGR"],
    ["risk.beta", "beta"],
    ["risk.current_ratio", "current ratio"],
    ["risk.debt", "debt/equity"],
    ["outcome_review.lessons", "alpha"],
    ["outcome_review.lessons", "benchmark"],
    ["sentiment.news", "confidence"],
    ["valuation.rule", "confidence"],
    ["moat.view", "confidence"],
  ])("keeps the English term beside the Hebrew on %s: %s", async (id, english) => {
    show()
    await loaded()
    await within(card("moat.gross_margin")).findByText("ממוצע")
    expect(within(card(id)).getAllByText(english).length).toBeGreaterThan(0)
  })

  it("takes the newest row that holds a lesson, not a newer one with none", async () => {
    show("company", {
      results: (rows) => {
        const review = rows.find((r) => r.agent_type === "outcome_review")!
        rows.unshift({ ...review, run_id: "newer", result: { ...review.result, lessons: [] } })
        const stored = review.result.lessons as Record<string, unknown>[]
        stored[0]!.text = "The older row's lesson"
      },
    })
    await loaded()
    expect(await within(card("outcome_review.lessons")).findByText("The older row's lesson")).toBeInTheDocument()
  })

  it("warns when the run is days old", async () => {
    show("company", { inventory: (inventory) => ({ ...inventory, run_date: "2026-12-01" }) })
    await loaded()
    expect(screen.getByText(/ייתכן שהמחיר והחדשות השתנו/)).toBeInTheDocument()
  })

  it("doesn't warn about a fresh run", async () => {
    show()
    await loaded()
    expect(screen.queryByText(/ייתכן שהמחיר והחדשות השתנו/)).not.toBeInTheDocument()
  })

  it.each(["metaKey", "ctrlKey", "shiftKey", "button"])("leaves a click with %s to the browser", async (key) => {
    show()
    await loaded()
    const link = screen.getByRole("link", { name: "מה יכול להשתבש?" })
    const event = new MouseEvent("click", { bubbles: true, cancelable: true, [key]: key === "button" ? 1 : true })
    let taken = true
    // Read what the page did, then stop jsdom from following the address
    window.addEventListener("click", (e) => {
      taken = e.defaultPrevented
      e.preventDefault()
    }, { once: true })
    fireEvent(link, event)
    expect(taken).toBe(false)
  })
})

describe("the status filter", () => {
  const counts = (inventory: Inventory, status: string) => inventory.blocks.filter((b) => b.status === status).length

  it("counts each status, filters by keyboard and announces what is left", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime })
    const { inventory } = show()
    await loaded()
    const group = screen.getByRole("group", { name: "סינון לפי סטטוס" })
    const buttons = within(group).getAllByRole("button")
    const statuses = ["shown", "stored_not_shown", "fetched_not_stored", "missing"]
    buttons.forEach((button, i) => expect(button).toHaveTextContent(String(counts(inventory, statuses[i]!))))
    const announced = () => screen.getByText(/^מוצגים/)
    expect(announced()).toHaveAttribute("role", "status")
    expect(announced()).toHaveTextContent(`מוצגים כל ${inventory.blocks.length} פריטי המידע.`)

    buttons[2]!.focus()
    await user.keyboard("{Enter}")
    expect(buttons[2]).toHaveAttribute("aria-pressed", "true")
    expect(announced()).toHaveTextContent(
      `מוצגים ${counts(inventory, "fetched_not_stored")} מתוך ${inventory.blocks.length} פריטי מידע, בסטטוס ״נמשך ולא נשמר״.`,
    )
    expect(document.querySelectorAll("[data-block]")).toHaveLength(counts(inventory, "fetched_not_stored"))
    // Asked for, so open
    expect(card("risk.risk_factors").closest("details")!.open).toBe(true)
    expect(section("האם היא יקרה?")).toHaveTextContent("אין בשאלה הזאת פריטי מידע בסטטוס הזה.")

    await user.keyboard(" ")
    expect(buttons[2]).toHaveAttribute("aria-pressed", "false")
    expect(document.querySelectorAll("[data-block]")).toHaveLength(inventory.blocks.length)
  })

  it("shows only the missing blocks when asked", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime })
    show("company", { inventory: (i) => withMissing(i, ["risk.beta", "moat.intangibles"]) })
    await loaded()
    await user.click(screen.getByRole("button", { name: /^חסר/ }))
    expect([...document.querySelectorAll("[data-block]")].map((e) => e.getAttribute("data-block"))).toEqual([
      "moat.intangibles",
      "risk.beta",
    ])
  })
})

describe("the questions as disclosures", () => {
  const user = () => userEvent.setup({ advanceTimers: jest.advanceTimersByTime })
  const disclosure = (title: string) => section(title).querySelector("details")!
  const openTitles = () => TITLES.filter((title) => disclosure(title).open)

  function narrow(matches: boolean) {
    window.matchMedia = jest.fn().mockReturnValue({ matches }) as unknown as typeof window.matchMedia
  }
  afterEach(() => {
    delete (window as { matchMedia?: unknown }).matchMedia
  })

  it("are all open on a wide screen, each summary holding its heading and count", async () => {
    narrow(false)
    const { inventory } = show()
    await loaded()
    expect(openTitles()).toEqual(TITLES)
    const summary = disclosure("האם העסק טוב?").querySelector("summary")!
    expect(within(summary).getByRole("heading", { level: 2 })).toHaveTextContent("האם העסק טוב?")
    const count = inventory.blocks.filter((b) => b.question === "business").length
    expect(summary).toHaveTextContent(`${count} פריטי מידע`)
  })

  it("start with only the first open on a narrow screen", async () => {
    narrow(true)
    show()
    await loaded()
    expect(openTitles()).toEqual([TITLES[0]])
    expect(window.matchMedia).toHaveBeenCalledWith("(max-width: 1023px)")
  })

  it("open when followed from the list, without touching the address", async () => {
    narrow(true)
    show()
    await loaded()
    await user().click(screen.getByRole("link", { name: "מה יכול להשתבש?" }))
    expect(openTitles()).toEqual([TITLES[0], "מה יכול להשתבש?"])
    expect(disclosure("מה יכול להשתבש?").querySelector("summary")).toHaveFocus()
    expect(window.location.hash).toBe("")
  })

  it("open for a filter that matches inside, and go back when it is cleared", async () => {
    narrow(true)
    const { inventory } = show()
    await loaded()
    const button = screen.getByRole("button", { name: /נמשך ולא נשמר/ })
    await user().click(button)
    const matching = new Set(inventory.blocks.filter((b) => b.status === "fetched_not_stored").map((b) => b.question))
    expect(matching.size).toBe(3)
    expect(openTitles()).toEqual(["מה החברה עושה?", "האם היא צומחת?", "מה יכול להשתבש?"])
    await user().click(button)
    await waitFor(() => expect(openTitles()).toEqual([TITLES[0]]))
  })

  it("give a whole row to a wide card and to one that would sit alone", () => {
    const { blocks } = inventoryFixture("company").inventory
    const list = (...ids: string[]) => ids.map((id) => blocks.find((b) => b.id === id)!)
    const [name, profile, description, facts] = [
      "broad_analysis.name",
      "broad_analysis.profile",
      "broad_analysis.description",
      "broad_analysis.company_facts",
    ]
    expect([...fullRows(list(name!, profile!, description!, facts!))]).toEqual([description, facts])
    // The card before a wide one would be alone too
    expect([...fullRows(list(name!, description!))]).toEqual([name, description])
    expect([...fullRows(list(name!, profile!))]).toEqual([])
  })
})

describe("the extended page without an inventory", () => {
  it("is busy while loading", () => {
    show("company", { symbols: { getInventory: () => pending() } })
    expect(screen.getByRole("status", { name: "טוען את המידע על המניה" })).toHaveAttribute("aria-busy", "true")
  })

  it("offers a retry and the way back when it fails", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime })
    const fixture = inventoryFixture("company")
    const getInventory = jest
      .fn()
      .mockRejectedValueOnce(new ApiError("Backend unavailable", 502))
      .mockRejectedValueOnce(new ApiError("Backend unavailable", 502))
      .mockResolvedValue(fixture.inventory)
    show("company", { symbols: { getInventory } })
    const alert = await screen.findByRole("alert", undefined, { timeout: 5000 })
    expect(alert).toHaveTextContent("רשימת המידע לא נטענה")
    expect(alert).toHaveTextContent("Backend unavailable")
    expect(within(alert).getByRole("link", { name: "חזרה לדף המניה" })).toHaveAttribute("href", "/symbols/AAPL")
    await user.click(within(alert).getByRole("button", { name: "ניסיון חוזר" }))
    await loaded()
  })

  it("offers to run the analysis for a stock never analysed", async () => {
    show("company", {
      symbols: { getInventory: () => Promise.reject(new ApiError("none", 404)), getResults: async () => [] },
    })
    expect(await screen.findByRole("heading", { name: "אין עדיין ניתוח למניה הזאת" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "הרצת ניתוח" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "חזרה לדף המניה" })).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument())
  })
})

describe("the follow-ups from the reviews", () => {
  it("strips format characters from a run's error", async () => {
    show("company", { runs: [{ ...failedRun, error: "provider \u202Edown" }] })
    await loaded()
    expect(await screen.findByText("provider down")).toBeInTheDocument()
  })

  it("keeps focus on the page when retrying the results takes the button away", async () => {
    const getResults = jest.fn().mockRejectedValueOnce(new Error("down")).mockImplementation(pending)
    show("company", { symbols: { getResults } })
    await loaded()
    const alert = (await screen.findByText(/את תוצאות הסוכנים/)).closest<HTMLElement>("[role=alert]")!
    await userEvent.click(within(alert).getByRole("button", { name: "ניסיון חוזר" }))
    await waitFor(() => expect(alert).not.toBeInTheDocument())
    expect(screen.getByRole("group", { name: "סינון לפי סטטוס" })).toHaveFocus()
  })

  it("keeps focus on the page when retrying the inventory takes the button away", async () => {
    const getInventory = jest.fn().mockRejectedValue(new Error("down"))
    show("company", { symbols: { getInventory } })
    const button = await screen.findByRole("button", { name: "ניסיון חוזר" }, { timeout: 10_000 })
    getInventory.mockImplementation(pending)
    await userEvent.click(button)
    await waitFor(() => expect(button).not.toBeInTheDocument())
    expect(document.body).not.toHaveFocus()
    expect(document.activeElement).toContainElement(screen.getByRole("status", { name: /./ }))
  })

  it("keeps the old rows on screen when a refetch fails", async () => {
    const rows = inventoryFixture("company").results
    const getResults = jest.fn().mockResolvedValue(rows)
    const { queryClient } = show("company", { symbols: { getResults } })
    await loaded()
    await within(card("moat.gross_margin")).findByText("ממוצע")
    getResults.mockRejectedValue(new Error("down"))
    await act(() => queryClient.refetchQueries())
    expect(await screen.findByText(/את תוצאות הסוכנים/)).toBeInTheDocument()
    expect(card("moat.gross_margin")).toHaveTextContent("ממוצע")
    expect(card("moat.gross_margin")).not.toHaveTextContent("הנתון לא נטען")
  })

  it("lets a long word the app has no translation for wrap", async () => {
    const long = (name: string) => `${name}${"x".repeat(60)}`
    show("company", {
      results: (rows) => {
        const of = (agent: string) => rows.find((r) => r.agent_type === agent)!.result
        of("moat").data_gaps = [long("gap")]
        of("market_scanner").risk_level = long("risk")
        ;(of("sentiment").insider as Record<string, unknown>).signal = long("insider")
        const fundamentals = of("fundamentals")
        ;(fundamentals.factors as Record<string, unknown>[])[0]!.name = long("factor")
        fundamentals.evidence = { ...(fundamentals.evidence as object), majority: long("majority") }
        of("outcome_review").lessons = [
          { decision_date: "2026-09-30", signal: "BUY", alpha: 0.01, benchmark: long("benchmark"), text: "Waited." },
        ]
      },
    })
    await loaded()
    for (const [id, name] of [
      ["moat.view", "gap"],
      ["market_scanner.observations", "risk"],
      ["sentiment.insiders", "insider"],
      ["fundamentals.factors", "factor"],
      ["fundamentals.vote", "majority"],
      ["outcome_review.lessons", "benchmark"],
    ] as const) {
      const word = await within(card(id)).findByText(new RegExp(long(name)))
      expect([name, word.closest(".wrap-anywhere") !== null]).toEqual([name, true])
    }
  })
})
