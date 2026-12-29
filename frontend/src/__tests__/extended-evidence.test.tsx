import { screen, within } from "@testing-library/react"

import { ExtendedPage } from "@/components/features/extended/extended-page"
import { formatLarge } from "@/lib/format"
import { webLink } from "@/lib/links"
import { symbolTrackRecord } from "@/test/fixtures"
import { HOSTILE_TITLE, inventoryFixture, withEvidence, withMissing } from "@/test/inventory-fixtures"
import { fakeSymbolRepository, renderWithProviders } from "@/test/render"
import { stockAgents } from "@/test/stock-fixtures"
import type { AgentResult, Inventory } from "@/types/api"

type State = "full" | "empty" | "old"

async function show(state: State = "full", change: (inventory: Inventory) => Inventory = (i) => i) {
  const fixture = inventoryFixture("company")
  const results = withEvidence(fixture.results, state)
  renderWithProviders(<ExtendedPage symbol="AAPL" />, {
    symbols: fakeSymbolRepository({
      getInventory: async () => change(fixture.inventory),
      getResults: async () => results,
      getOutcomes: async () => symbolTrackRecord,
    }),
    agents: { getAll: async () => stockAgents },
    runs: { getAll: async () => [], create: jest.fn() },
  })
  await screen.findByRole("group", { name: "סינון לפי סטטוס" })
  // The rows come with the results, which load on their own
  await within(card("moat.gross_margin")).findByText("ממוצע")
}

function card(id: string): HTMLElement {
  const found = document.querySelector<HTMLElement>(`[data-block="${id}"]`)
  if (!found) throw new Error(`no block ${id}`)
  return found
}

/** A table's rows as arrays of cell texts; closed disclosures are in the document too. */
const rows = (block: HTMLElement) =>
  [...block.querySelectorAll("tr")].map((tr) => [...tr.querySelectorAll("th, td")].map((c) => c.textContent))

const EVIDENCE_BLOCKS = [
  "financial_history.income_statement",
  "financial_history.balance_sheet",
  "financial_history.cash_flows",
  "financial_history.margins",
  "growth.estimates",
  "growth.documents",
  "earnings.surprises",
  "sentiment.headlines",
  "sentiment.insider_trades",
  "institutional.holders",
  "institutional.ownership_trend",
]

describe("figures by year", () => {
  it("runs five years left to right, with a gap for a year no statement covers", async () => {
    await show()
    const block = card("financial_history.income_statement")
    const table = block.querySelector("table")!
    expect(table).toHaveAttribute("dir", "ltr")
    expect(rows(block)[0]).toEqual(["מדד", "2022", "2023", "2024", "2025", "2026"])
    const revenue = rows(block).find((row) => row[0] === "הכנסות")!
    expect(revenue).toEqual(["הכנסות", "270.0 מיליארד", "300.0 מיליארד", "אין נתון", "360.0 מיליארד", "390.0 מיליארד"])

    const chart = within(block).getByRole("img", { name: /^הכנסות, 2022 עד 2026/, hidden: true })
    expect([...chart.querySelectorAll("[data-year]")].map((c) => c.getAttribute("data-year"))).toEqual(
      ["2022", "2023", "2024", "2025", "2026"],
    )
    expect(chart.querySelector('[data-year="2024"] [data-bar]')).toBeNull()
    expect(chart.querySelectorAll("[data-bar]")).toHaveLength(4)
  })

  it("draws a loss below the zero line, on the scale the block's money shares", async () => {
    await show()
    const block = card("financial_history.income_statement")
    const net = within(block).getByRole("img", { name: /^רווח נקי/, hidden: true })
    expect(net.querySelector('[data-year="2023"] [data-bar]')).toHaveAttribute("data-bar", "below")
    const revenue = within(block).getByRole("img", { name: /^הכנסות/, hidden: true })
    const height = (chart: HTMLElement) => parseFloat(chart.querySelector<HTMLElement>('[data-year="2026"] [data-bar]')!.style.height)
    expect(height(revenue) / height(net)).toBeCloseTo(390 / 104, 1)
  })

  it("keeps return on equity from flattening the margins", async () => {
    await show()
    const gross = within(card("financial_history.margins")).getByRole("img", { name: /^שולי רווח גולמי/, hidden: true })
    const bar = gross.querySelector<HTMLElement>('[data-year="2026"] [data-bar]')!
    expect(parseFloat(bar.style.height)).toBeGreaterThan(80)
  })

  it("shows every measure of the four blocks, and a missing cell as אין נתון", async () => {
    await show()
    const labels = (id: string) => rows(card(id)).slice(1).map((row) => row[0])
    expect(labels("financial_history.balance_sheet")).toEqual(["חוב", "מזומנים", "הון עצמי"])
    expect(labels("financial_history.cash_flows")).toEqual(["תזרים מפעילות", "השקעות ברכוש", "תזרים מזומנים חופשי (free cash flow)"])
    expect(labels("financial_history.margins")).toEqual([
      "שולי רווח גולמי",
      "שולי רווח תפעולי",
      "שולי רווח נקי",
      "תשואה על ההון",
    ])
    const cash = rows(card("financial_history.balance_sheet")).find((row) => row[0] === "מזומנים")!
    expect(cash[4]).toBe("אין נתון") // 2025
  })
})

describe("estimates, quarters and lists", () => {
  it("lists estimates with their analysts and quarters against them", async () => {
    await show()
    expect(rows(card("growth.estimates")).slice(1)).toEqual([
      ["2027", "450.0 מיליארד", "7.50", "30"],
      ["2028", "500.0 מיליארד", "אין נתון", "12"],
    ])
    const quarters = rows(card("earnings.surprises"))
    expect(quarters[1]).toEqual(["30.10.2026", "1.60", "1.50", "+6.70%"])
    expect(quarters[4]).toEqual(["30.01.2026", "1.30", "אין נתון", "אין נתון"])
  })

  it("keeps the latest ten headlines, three in view and the rest on demand, each dated", async () => {
    await show()
    const block = card("sentiment.headlines")
    const items = block.querySelectorAll("li")
    expect(items).toHaveLength(10)
    expect(block.querySelector("details")!.querySelectorAll("li")).toHaveLength(7)
    expect(block).toHaveTextContent("עוד 7 שורות")
    expect(items[1]).toHaveTextContent("Headline number 1")
    expect(items[1]).toHaveTextContent("20.12.2026")
    expect(block).not.toHaveTextContent("Headline number 10")
  })

  it("renders a hostile headline as harmless text, isolated, with no link", async () => {
    await show()
    const item = card("sentiment.headlines").querySelector("li")!
    expect(item).toHaveTextContent(HOSTILE_TITLE)
    expect(item).toHaveTextContent("<script>Wire</script>")
    expect(item).toHaveTextContent("javascript:alert(1)")
    expect(item.querySelector("img, script, b, a")).toBeNull()
    expect([...item.querySelectorAll("bdi")].some((b) => b.textContent === HOSTILE_TITLE)).toBe(true)
  })

  it("opens only a web link, shows its host and keeps the opener out", async () => {
    await show()
    const link = card("sentiment.headlines").querySelectorAll("a")[0]!
    expect(link).toHaveAttribute("href", "https://news.example.com/1")
    expect(link).toHaveAttribute("rel", "noopener noreferrer")
    expect(link).toHaveAttribute("target", "_blank")
    expect(link).toHaveTextContent("news.example.com, נפתח בלשונית חדשה")
  })

  it("names the insiders, holders, filings and documents, and who the words are from", async () => {
    await show()
    const trades = card("sentiment.insider_trades")
    expect(trades).toHaveTextContent("John Placeholder")
    expect(trades).toHaveTextContent("תפקיד: Officer")
    expect(trades).toHaveTextContent("תפקיד: אין נתון")
    expect(trades).toHaveTextContent("פעולה: מכירה")
    expect(trades).toHaveTextContent("מניות: 25,000")
    expect(trades).toHaveTextContent("שווי: 5.2 מיליון")
    expect(trades).toHaveTextContent("שווי: אין נתון")
    expect(card("institutional.holders")).toHaveTextContent("Example Capital")
    expect(card("institutional.holders")).toHaveTextContent("מניות: 1.3 מיליארד")
    expect(card("institutional.holders")).toHaveTextContent("שינוי במניות: -10 מיליון")
    expect(card("institutional.ownership_trend")).toHaveTextContent("תאריך: 30.09.2026")
    expect(card("growth.documents")).toHaveTextContent("Earnings call transcript")
    for (const id of ["sentiment.headlines", "sentiment.insider_trades", "institutional.holders"]) {
      expect(card(id)).toHaveTextContent("מקור באנגלית, מאת ספק הנתונים")
    }
  })
})

describe("evidence that isn't there", () => {
  it("says it was looked for and not found when a list is empty", async () => {
    await show("empty")
    expect(card("sentiment.insider_trades")).toHaveTextContent("לא נמצאו.")
    for (const id of EVIDENCE_BLOCKS) {
      expect(card(id)).not.toHaveTextContent("הנתונים יופיעו אחרי שהסוכן ינתח את המניה מחדש")
      expect(card(id).querySelector("table, li")).toBeNull()
    }
    expect(card("sentiment.headlines")).toHaveTextContent("אין נתון")
  })

  it("says a result stored before the evidence was kept will have it after the agent's next analysis", async () => {
    await show("old")
    for (const id of EVIDENCE_BLOCKS) {
      expect([id, card(id).textContent?.includes("הנתונים יופיעו אחרי שהסוכן ינתח את המניה מחדש.")]).toEqual([id, true])
      expect(card(id)).not.toHaveTextContent("לא נמצאו")
      expect(card(id).querySelector("table, li")).toBeNull()
    }
  })

  it("says the same on a block the inventory reports as not collected since the field was added", async () => {
    await show("full", (inventory) => {
      const missing = withMissing(inventory, ["financial_history.margins", "moat.keywords"])
      return {
        ...missing,
        blocks: missing.blocks.map((b) =>
          b.id === "financial_history.margins" ? { ...b, reason: "not_run_since_added" } : b,
        ),
      }
    })
    expect(card("financial_history.margins")).toHaveTextContent("הנתונים יופיעו אחרי שהסוכן ינתח את המניה מחדש.")
    expect(card("moat.keywords")).not.toHaveTextContent("הנתונים יופיעו אחרי שהסוכן ינתח את המניה מחדש.")
  })
})

describe("evidence cards follow the page's rules", () => {
  it.each([
    ["loading", () => new Promise<never>(() => {}), "טוען את הנתון"],
    ["failed", () => Promise.reject(new Error("down")), "הנתון לא נטען"],
  ])("says neither none nor later while the rows are %s", async (_, getResults, text) => {
    const fixture = inventoryFixture("company")
    renderWithProviders(<ExtendedPage symbol="AAPL" />, {
      symbols: fakeSymbolRepository({ getInventory: async () => fixture.inventory, getResults }),
      agents: { getAll: async () => stockAgents },
      runs: { getAll: async () => [], create: jest.fn() },
    })
    await screen.findByRole("group", { name: "סינון לפי סטטוס" })
    for (const id of EVIDENCE_BLOCKS) {
      expect(await within(card(id)).findByText(new RegExp(text))).toBeInTheDocument()
      expect(card(id)).not.toHaveTextContent("אין נתון")
      expect(card(id)).not.toHaveTextContent("אחרי שהסוכן ינתח")
    }
  })

  it("strips format characters from the names and headlines of the lists", async () => {
    const fixture = inventoryFixture("company")
    const results = withEvidence(fixture.results, "full")
    const evidence = (agent: string) =>
      results.find((r) => r.agent_type === agent)!.result.evidence as Record<string, Record<string, unknown>[]>
    evidence("sentiment").headlines![0]!.title = "Sales \u202Efell"
    evidence("sentiment").headlines![0]!.date = "2027-01-01"
    evidence("institutional").holders![0]!.name = "Van\u202Eguard"
    renderWithProviders(<ExtendedPage symbol="AAPL" />, {
      symbols: fakeSymbolRepository({
        getInventory: async () => fixture.inventory,
        getResults: async () => results,
      }),
      agents: { getAll: async () => stockAgents },
      runs: { getAll: async () => [], create: jest.fn() },
    })
    await screen.findByRole("group", { name: "סינון לפי סטטוס" })
    await within(card("sentiment.headlines")).findByText("Sales fell")
    expect(card("institutional.holders")).toHaveTextContent("Vanguard")
    expect(document.body.textContent).not.toContain("\u202E")
  })

  it("says a holder added shares with a plus, and marks our own document names as not the provider's", async () => {
    const fixture = inventoryFixture("company")
    const results = withEvidence(fixture.results, "full")
    const evidence = results.find((r) => r.agent_type === "institutional")!.result.evidence as Record<
      string,
      Record<string, unknown>[]
    >
    evidence.holders![0]!.change = 2_500_000
    renderWithProviders(<ExtendedPage symbol="AAPL" />, {
      symbols: fakeSymbolRepository({
        getInventory: async () => fixture.inventory,
        getResults: async () => results,
      }),
      agents: { getAll: async () => stockAgents },
      runs: { getAll: async () => [], create: jest.fn() },
    })
    await screen.findByRole("group", { name: "סינון לפי סטטוס" })
    expect(await within(card("institutional.holders")).findByText("+2.5")).toBeInTheDocument()
    expect(card("growth.documents")).toHaveTextContent("מקור באנגלית")
    expect(card("growth.documents")).not.toHaveTextContent("ספק הנתונים")
  })
})

/** Shows the page with the stored evidence changed first. */
async function showWith(change: (of: (agent: string) => Record<string, unknown>) => void) {
  const fixture = inventoryFixture("company")
  // A copy: the fixture's evidence is shared between tests
  const results: AgentResult[] = JSON.parse(JSON.stringify(withEvidence(fixture.results, "full")))
  change((agent) => results.find((r) => r.agent_type === agent)!.result)
  renderWithProviders(<ExtendedPage symbol="AAPL" />, {
    symbols: fakeSymbolRepository({
      getInventory: async () => fixture.inventory,
      getResults: async () => results,
      getOutcomes: async () => symbolTrackRecord,
    }),
    agents: { getAll: async () => stockAgents },
    runs: { getAll: async () => [], create: jest.fn() },
  })
  await screen.findByRole("group", { name: "סינון לפי סטטוס" })
  await within(card("moat.gross_margin")).findByText("ממוצע")
}

describe("what the stored rows are drawn as", () => {
  it("names both of Yahoo's periods in Hebrew, the current year first", async () => {
    await showWith((of) => {
      // providers/yahoo_statements.py names a period, not a year
      ;(of("growth").evidence as Record<string, unknown>).estimates = [
        { period: "next fiscal year", revenue_avg: 500e9, eps_avg: 8, analysts: 28 },
        { period: "current fiscal year", revenue_avg: 450e9, eps_avg: 7.5, analysts: 30 },
      ]
    })
    expect(rows(card("growth.estimates")).slice(1).map((row) => row[0])).toEqual([
      "שנת הכספים הנוכחית",
      "שנת הכספים הבאה",
    ])
  })

  it("puts the newest headline first, however they were stored", async () => {
    await showWith((of) => {
      ;(of("sentiment").evidence as Record<string, unknown>).headlines = [
        { title: "Older", publisher: "Wire", date: "2026-12-01" },
        { title: "Newest", publisher: "Wire", date: "2026-12-20" },
        { title: "Middle", publisher: "Wire", date: "2026-12-10" },
      ]
    })
    const titles = [...card("sentiment.headlines").querySelectorAll("li p[id] bdi")].map((b) => b.textContent)
    expect(titles).toEqual(["Newest", "Middle", "Older"])
  })

  it.each([
    ["a value of the wrong type", { years: "nope", estimates: 3, documents: {}, quarters: "nope", headlines: {}, insider_trades: 0, holders: "nope", ownership_trend: true }],
    ["evidence that is no object", "nope"],
  ])("says the shape is unexpected, not that it will appear later, for %s", async (_, evidence) => {
    await showWith((of) => {
      for (const agent of ["financial_history", "growth", "earnings", "sentiment", "institutional"]) {
        of(agent).evidence = evidence
      }
    })
    for (const id of EVIDENCE_BLOCKS) {
      expect([id, card(id).textContent?.includes("במבנה לא צפוי")]).toEqual([id, true])
      expect(card(id)).not.toHaveTextContent("אחרי שהסוכן ינתח")
      expect(card(id).querySelector("table, li")).toBeNull()
    }
  })

  it("names each row of the estimates and quarters tables", async () => {
    await show()
    const names = (id: string) =>
      within(card(id)).getAllByRole("rowheader", { hidden: true }).map((cell) => cell.textContent)
    expect(names("growth.estimates")).toEqual(["2027", "2028"])
    expect(names("earnings.surprises")).toEqual(["30.10.2026", "30.07.2026", "30.04.2026", "30.01.2026"])
  })

  it("marks a zero on the chart, and leaves a gap bare", async () => {
    await showWith((of) => {
      const years = (of("financial_history").evidence as { years: Record<string, unknown>[] }).years
      years.find((row) => row.year === "2025")!.revenue = 0
    })
    const chart = within(card("financial_history.income_statement")).getByRole("img", { name: /^הכנסות/, hidden: true })
    expect(chart.querySelector('[data-year="2025"] [data-bar]')).toHaveAttribute("data-bar", "zero")
    expect(chart.querySelector('[data-year="2025"] [data-bar]')).toHaveClass("h-1")
    expect(chart.querySelector('[data-year="2024"] [data-bar]')).toBeNull()
  })

  it("names no currency for a figure from the company's statements, only for market figures", async () => {
    await show()
    for (const id of [
      "financial_history.income_statement",
      "financial_history.balance_sheet",
      "financial_history.cash_flows",
      "growth.estimates",
      "earnings.surprises",
      "valuation.scenarios",
      "valuation.methods",
      "valuation.assumptions",
    ]) {
      expect(card(id)).toHaveTextContent("במטבע הדוחות של החברה")
      expect([id, /\$|דולר/.test(card(id).textContent!)]).toEqual([id, false])
    }
    expect(card("valuation.intrinsic_value")).toHaveTextContent("השווי המוערך במטבע הדוחות של החברה. שווי השוק בדולרים.")
    expect(card("valuation.intrinsic_value").textContent!.match(/(טריליון|מיליארד) דולר/g)).toHaveLength(1)
    // Neither source of insider trades records a currency
    expect(card("sentiment.insider_trades")).not.toHaveTextContent("דולר")
    expect(card("broad_analysis.profile")).toHaveTextContent("דולר")
  })
})

describe("webLink and formatLarge", () => {
  it.each([
    "javascript:alert(1)",
    "JAVASCRIPT:alert(1)",
    " javascript:alert(1)",
    "data:text/html,x",
    "//evil.example/a",
    "/relative",
    "ftp://files.example.com/a",
    "file://host.example/etc",
    "https://bank.example@evil.example/a",
    "",
    null,
  ])("refuses %p", (value) => expect(webLink(value)).toBeNull())

  it("reads the host from the address itself", () => {
    expect(webLink("https://www.example.com:8443/a?b=1")?.host).toBe("www.example.com")
    expect(webLink("https://\u0430pple.example/")?.host).toMatch(/^xn--/)
  })

  it.each([
    [3.42e12, "3.42", "טריליון"],
    [999.96e9, "1.00", "טריליון"],
    [-11e9, "-11.0", "מיליארד"],
    [999.6e6, "1.0", "מיליארד"],
    [5.2e6, "5.2", "מיליון"],
    [25e6, "25", "מיליון"],
    [25_000, "25,000", null],
    [-0.4, "0", null],
    [-999_999.6, "-1.0", "מיליון"],
    [999_999.4, "999,999", null],
  ])("reads %p in Hebrew units", (n, number, unit) => expect(formatLarge(n)).toEqual({ number, unit }))
})
