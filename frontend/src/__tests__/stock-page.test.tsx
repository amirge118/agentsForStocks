import { screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { StockPage } from "@/components/features/stock-page/stock-page"
import { ApiError } from "@/lib/api/client"
import type { RunRepository, SymbolRepository } from "@/lib/api/repositories"
import { filingNews, symbolTrackRecord } from "@/test/fixtures"
import { fakeSymbolRepository, pending, renderWithProviders } from "@/test/render"
import { stockAgents, stockFixture, type StockFixture, type StockState } from "@/test/stock-fixtures"

// The chart has its own tests and needs a canvas
jest.mock("@/components/features/stocks/price-chart", () => ({
  PriceChart: () => <div data-testid="chart" />,
}))

const notFound = () => Promise.reject(new ApiError("not found", 404))
const offNews = async () => ({ ...filingNews, status: "off" as const, lines: [] })

function repository(fixture: StockFixture, overrides: Partial<SymbolRepository> = {}): SymbolRepository {
  const rec = fixture.recommendation
  return fakeSymbolRepository({
    getExplanations: async () => fixture.explanations,
    getResults: async () => fixture.results,
    getRecommendation: rec ? async () => rec : notFound,
    getOutcomes: async () => symbolTrackRecord,
    getFilingNews: offNews,
    ...overrides,
  })
}

function show(symbols: SymbolRepository, symbol = "AAPL", runs?: RunRepository) {
  return renderWithProviders(<StockPage symbol={symbol} />, {
    symbols,
    agents: { getAll: async () => stockAgents },
    ...(runs ? { runs } : {}),
  })
}

async function showState(state: StockState, overrides: Partial<SymbolRepository> = {}, change?: (f: StockFixture) => void) {
  const fixture = stockFixture(state)
  change?.(fixture)
  const view = show(repository(fixture, overrides), fixture.symbol)
  // The questions come with the explanations, their rows with the stored results
  await screen.findByRole("region", { name: "מה קורה עכשיו?" })
  await screen.findAllByText("מי אמר את זה")
  return view
}

const question = (name: string) => screen.getByRole("region", { name })
const TITLES = [
  "מה החברה עושה?",
  "האם העסק טוב?",
  "האם היא צומחת?",
  "האם היא יקרה?",
  "מה יכול להשתבש?",
  "מה קורה עכשיו?",
  "מה ישנה את דעתנו?",
]
const titles = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent).filter((t) => TITLES.includes(t ?? ""))

beforeEach(() => {
  // The fixtures are dated Thursday 24.12.2026: the next day nothing is stale
  jest.useFakeTimers({ advanceTimers: true, now: new Date("2026-12-25T12:00:00Z") })
})
afterEach(() => jest.useRealTimers())

describe("the title", () => {
  it("drops hidden direction characters from the provider's name", async () => {
    await showState("normal", {}, (fixture) => {
      const row = fixture.results.find((r) => r.agent_type === "broad_analysis")!
      row.result = { ...row.result, company_name: "Apple\u2069\u202e Inc." }
    })
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Apple Inc. AAPL")
  })
})

describe("the call", () => {
  it("shows the name, the call as a word and arrow without colour, the score and the reason", async () => {
    await showState("normal")

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Apple Inc. AAPL")
    expect(screen.getByText("$212.40").parentElement).toHaveTextContent("נכון ל-24.12.2026")
    const call = screen.getByRole("region", { name: "הקריאה" })
    const word = await within(call).findByText("קנייה")
    expect(word.parentElement).toHaveTextContent("קנייה BUY")
    expect(word.parentElement!.querySelector("[data-icon=up]")).not.toBeNull()
    expect(call.innerHTML).not.toMatch(/text-(ok|bad)\b|bg-(ok|bad)/)
    expect(within(call).getByRole("meter")).toHaveAttribute("aria-valuenow", "24")
    expect(call).toHaveTextContent("ציון+24.0")
    expect(call).toHaveTextContent("ביטחון confidence64%")
    expect(call).toHaveTextContent("תאריך הנתונים24.12.2026")
    expect(call).toHaveTextContent("לפי הציון לבדו, שהוא +24.0, הקריאה היא קנייה.")
    expect(within(call).getByText(/ולא ייעוץ השקעות/)).toBeInTheDocument()
    // The rule's call carries no model text
    expect(within(call).queryByText(/Sound business/)).not.toBeInTheDocument()
    // Too few independent calls: counts, never a percent
    expect(await within(call).findByText(/מעט מדי לאחוז/)).toHaveTextContent(
      "צדקנו ב-1 מתוך 2 קריאות בלתי תלויות (3 שורות יומיות). מעט מדי לאחוז.",
    )
    expect(screen.queryByRole("note")).not.toBeInTheDocument()
  })

  it("dates a carried-over price by the day it was measured", async () => {
    await showState("normal", {}, (f) => {
      f.results.find((r) => r.agent_type === "market_scanner")!.result.reused_from = "2026-12-22"
    })
    expect(screen.getByText("$212.40").parentElement).toHaveTextContent("נכון ל-22.12.2026")
  })

  it("shows the score as the reason writes it, and one decimal without it", async () => {
    const near = await showState("normal", {}, (f) => {
      f.explanations.call.figures = [{ key: "score", value: 15.04, display: "+15.04" }]
    })
    const call = screen.getByRole("region", { name: "הקריאה" })
    expect(await within(call).findByRole("meter")).toHaveAttribute("aria-valuetext", expect.stringContaining("+15.04"))
    expect(call).toHaveTextContent("ציון+15.04")
    near.unmount()

    await showState("normal", {}, (f) => {
      f.explanations.call.figures = []
    })
    expect(await within(screen.getByRole("region", { name: "הקריאה" })).findByRole("meter")).toBeInTheDocument()
    expect(screen.getByRole("region", { name: "הקריאה" })).toHaveTextContent("ציון+24.0")
  })

  it("shows the newest of the latest review's lessons, not the first or the oldest", async () => {
    await showState("normal", {}, (f) => {
      const review = f.results.find((r) => r.agent_type === "outcome_review")!
      const [lesson] = review.result.lessons as { decision_date: string; text: string }[]
      review.result.lessons = [
        { ...lesson!, decision_date: "2026-07-01", text: "The oldest lesson." },
        { ...lesson!, decision_date: "2026-10-01", text: "The newest lesson." },
        { ...lesson!, decision_date: "2026-08-01", text: "A middle lesson." },
      ]
    })
    expect(await screen.findByText("The newest lesson.")).toBeInTheDocument()
    expect(screen.queryByText(/oldest lesson|middle lesson/)).not.toBeInTheDocument()
  })

  it("doesn't repeat the symbol as the company's name", async () => {
    await showState("normal", {}, (f) => {
      f.results.find((r) => r.agent_type === "broad_analysis")!.result.company_name = "aapl"
    })
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("AAPL")
  })

  it.each([
    ["the scan never ran", null, "סורק השוק עוד לא שמר תוצאה למניה הזאת."],
    ["the provider was silent", ["history"], "ספק הנתונים לא החזיר אותו."],
    ["nothing says why", [], "הסיבה לא ידועה."],
  ])("says why the price is missing when %s", async (_, gaps, why) => {
    await showState("normal", {}, (f) => {
      if (gaps === null) f.results = f.results.filter((r) => r.agent_type !== "market_scanner")
      else Object.assign(f.results.find((r) => r.agent_type === "market_scanner")!.result, { metrics: {}, data_gaps: gaps })
    })
    expect(await screen.findByText(why)).toBeInTheDocument()
  })

  it("says there is no stored price rather than dropping it", async () => {
    await showState("normal", {}, (f) => {
      f.results = f.results.filter((r) => r.agent_type !== "market_scanner")
    })
    expect(await screen.findByText("מחיר: אין נתון")).toBeInTheDocument()
  })

  it("adds the model's reasoning, marked as original English, when the call differs", async () => {
    await showState("differs")
    const call = screen.getByRole("region", { name: "הקריאה" })
    expect(await within(call).findByText("המודל בחר בקריאת החזקה. זה הנימוק שלו:", { exact: false })).toBeInTheDocument()
    const reasoning = within(call).getByText(/Strong record/)
    expect(reasoning).toHaveAttribute("lang", "en")
    expect(reasoning).toHaveAttribute("dir", "ltr")
  })

  it("shows a hit rate only when the API sends one, and says when nothing has settled", async () => {
    const enough = { ...symbolTrackRecord, overall: { ...symbolTrackRecord.overall, hit_rate: 0.6 } }
    const first = await showState("normal", { getOutcomes: async () => enough })
    const call = screen.getByRole("region", { name: "הקריאה" })
    expect(await within(call).findByText("60%")).toBeInTheDocument()
    expect(screen.queryByText(/מעט מדי/)).not.toBeInTheDocument()
    first.unmount()

    await showState("normal", { getOutcomes: async () => ({ ...symbolTrackRecord, calls: [], pending: 4 }) })
    expect(await screen.findByText(/עדיין אין קריאות שאפשר לשפוט/)).toHaveTextContent("ממתינות: 4.")
  })

  it("warns about old data, a wording review and analysts to check", async () => {
    jest.setSystemTime(new Date("2026-12-30T12:00:00Z"))
    await showState("normal", {}, (f) => {
      f.recommendation = {
        ...f.recommendation!,
        needs_review: ["analysts needing review: risk"],
        compliance: { status: "flag", findings: [], original_reasoning: null },
      }
    })
    await screen.findByText("analysts needing review: risk")
    const notes = screen.getAllByRole("note")
    expect(notes[0]).toHaveTextContent("הנתונים מ-24.12.2026, לפני 4 ימי מסחר")
    expect(notes).toHaveLength(3)
    expect(notes[2]).toHaveTextContent("בדיקת ניסוח: סומן")
  })

  it("keeps the reason on screen when there is no recommendation behind it", async () => {
    await showState("normal", { getRecommendation: notFound })
    const call = screen.getByRole("region", { name: "הקריאה" })
    expect(await within(call).findByText(/לפי הציון לבדו/)).toBeInTheDocument()
    expect(within(call).queryByRole("meter")).not.toBeInTheDocument()
    expect(within(call).queryByRole("alert")).not.toBeInTheDocument()
  })
})

describe("the seven questions", () => {
  it("come in order, each with its sentences, figures from them and who said it", async () => {
    await showState("normal")
    expect(titles()).toEqual(TITLES)

    const company = question("מה החברה עושה?")
    expect(company).toHaveTextContent("החברה Apple Inc. פועלת בענף Consumer Electronics")
    expect(company).toHaveTextContent("1.80 טריליון דולר")
    expect(within(company).getByText(/designs phones/)).toHaveAttribute("lang", "en")

    // The Hebrew unit follows the number, outside its left-to-right box
    const cap = company.querySelector("dl dd")!
    expect(cap).toHaveTextContent("1.80 טריליון דולר")
    expect(cap.querySelector("bdi")).toHaveTextContent(/^1\.80$/)

    const price = question("האם היא יקרה?")
    const figures = price.querySelectorAll("dl > div")
    expect([...figures].map((f) => f.textContent)).toEqual([
      "מרווח ביטחון margin of safety+12.0%",
      "צמיחה שהמחיר מניח implied growth+11.0%",
    ])
    // A tone is a word and a shape, not only a colour
    const bad = within(price).getByText("לרעה:", { exact: false }).closest("li")!
    expect(bad.querySelector("[data-icon=bad]")).not.toBeNull()

    expect(question("מה יכול להשתבש?").querySelectorAll("dl > div")).toHaveLength(3)
  })

  it("lists the agents by weight, and only the caller escapes the no-weight label", async () => {
    await showState("normal")
    const business = question("האם העסק טוב?")
    await userEvent.click(within(business).getByText("מי אמר את זה"))
    const rows = within(business.querySelector("details")!).getAllByRole("listitem")
    expect(rows.map((r) => r.querySelector("strong")!.textContent)).toEqual([
      "היסטוריה פיננסית",
      "יתרון תחרותי",
      "מדדים פיננסיים",
    ])
    expect(rows[0]).toHaveTextContent("חיוביביטחון 72%משקל 20חושב ב-24.12.2026")
    expect(rows[2]).toHaveTextContent("לא משפיע על הציון")
    expect(within(rows[0]!).getByText(/Revenue and cash flow rose/)).toHaveAttribute("lang", "en")

    const change = question("מה ישנה את דעתנו?")
    const [caller, review] = within(change.querySelector("details")!).getAllByRole("listitem", { hidden: true })
    expect(caller).toHaveTextContent("מסכם את הסוכנים וקובע את הקריאה")
    expect(caller).not.toHaveTextContent("לא משפיע על הציון")
    expect(review).toHaveTextContent("לא משפיע על הציון")
  })

  it("shows the latest lesson under 'what would change our mind', and no empty section", async () => {
    const first = await showState("normal")
    expect(within(question("מה ישנה את דעתנו?")).getByText(/The last call was early/)).toHaveAttribute("dir", "ltr")
    first.unmount()

    await showState("normal", {}, (f) => {
      f.explanations.questions[6]!.sentences = []
      f.results = f.results.filter((r) => r.agent_type !== "outcome_review")
    })
    expect(titles()).toEqual(TITLES.slice(0, 6))
  })

  const figures = (title: string) => [...question(title).querySelectorAll("dl > div")].map((d) => d.textContent)

  it("says what would change the call, with the distance to the limit and the days to the report", async () => {
    await showState("normal")
    const change = question("מה ישנה את דעתנו?")
    expect(change).toHaveTextContent("הציון רחוק 9.0 נקודות מהסף לקנייה, +15.")
    expect(change).toHaveTextContent("הקריאה לפי הציון לבדו תשתנה להחזקה: ההיסטוריה הפיננסית והיתרון התחרותי.")
    expect(figures("מה ישנה את דעתנו?")).toEqual([
      "מרחק מהסף distance to limit9.0 נקודות",
      "ימים עד הדוח days to report34 ימים",
    ])
  })

  it("leaves out a figure that doesn't exist, instead of calling it unknown", async () => {
    await showState("normal", {}, (f) => {
      // Exactly on a limit, on the day of the report: neither sentence carries its number
      for (const sentence of f.explanations.questions[6]!.sentences)
        sentence.figures = sentence.figures.filter((x) => x.key !== "distance" && x.key !== "days")
    })
    expect(figures("מה ישנה את דעתנו?")).toEqual([])
  })

  it("shows the beats as a count out of the reports", async () => {
    await showState("normal")
    expect(figures("האם היא צומחת?")[1]).toBe("דוחות מעל התחזית beats3 מתוך 4")
  })

  it("names every bearish agent, the heaviest first, or says there is none", async () => {
    const first = await showState("normal")
    expect(question("מה יכול להשתבש?")).toHaveTextContent("אין סוכן עם סימן שלילי.")
    first.unmount()

    await showState("normal", {}, (f) => {
      for (const row of f.results)
        if (["technicals", "risk", "valuation", "recommendation"].includes(row.agent_type)) row.result.signal = "bearish"
    })
    const list = within(question("מה יכול להשתבש?")).getByRole("list", { name: "סוכנים עם סימן שלילי" })
    expect(within(list).getAllByRole("listitem").map((li) => li.querySelector("strong")!.textContent)).toEqual([
      "הערכת שווי",
      "סיכונים",
      "ניתוח טכני",
    ])
  })

  it("orders rows and warnings by the weights the registry reports, not by a fixed list", async () => {
    const heavier: Record<string, number> = { moat: 30, technicals: 25 }
    const fixture = stockFixture("normal")
    for (const row of fixture.results)
      if (["technicals", "valuation"].includes(row.agent_type)) row.result.signal = "bearish"
    renderWithProviders(<StockPage symbol="AAPL" />, {
      symbols: repository(fixture),
      agents: {
        getAll: async () => stockAgents.map((a) => ({ ...a, recommendation_weight: heavier[a.name] ?? a.recommendation_weight })),
      },
    })
    await screen.findAllByText("מי אמר את זה")
    const business = question("האם העסק טוב?")
    await waitFor(() =>
      expect([...business.querySelectorAll("details strong")].map((e) => e.textContent)[0]).toBe("יתרון תחרותי"),
    )
    expect([...question("מה יכול להשתבש?").querySelectorAll("ul[aria-labelledby] strong")].map((e) => e.textContent)).toEqual([
      "ניתוח טכני",
      "הערכת שווי",
    ])
  })

  it("treats provider and model text as text, never as markup", async () => {
    await showState("normal", {}, (f) => {
      const broad = f.results.find((r) => r.agent_type === "broad_analysis")!
      broad.result.evidence = { description: "<img src=x onerror=alert(1)>" }
    })
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument()
    expect(document.querySelector("img")).toBeNull()
  })
})

describe("missing and unfit data", () => {
  it("says אין נתון with the reason, keeps the labels and renders the other questions", async () => {
    await showState("missing")
    const business = question("האם העסק טוב?")
    expect(business).toHaveTextContent("אין נתון על הרווח הגולמי, כי חסרים: היחסים הפיננסיים.")
    expect([...business.querySelectorAll("dl dd")].map((d) => d.textContent)).toEqual(["אין נתון", "אין נתון"])

    const growth = question("האם היא צומחת?")
    expect(growth).toHaveTextContent("אין נתון: הניתוח של הצמיחה עוד לא רץ.")
    // The multi-year rate stands in for the latest year's, under its own name
    expect([...growth.querySelectorAll("dl > div")].map((d) => d.textContent)).toEqual([
      "צמיחה שנתית ממוצעת CAGR+5.0%",
      "דוחות מעל התחזית beatsאין נתון",
    ])
    await userEvent.click(within(growth).getByText("מי אמר את זה"))
    expect(within(growth).getAllByText("עוד לא רץ")).toHaveLength(2)
    expect(question("מה החברה עושה?")).toHaveTextContent("תיאור החברה: אין נתון.")
  })

  it("gives no margin of safety when the model doesn't fit", async () => {
    await showState("unfit")
    const price = question("האם היא יקרה?")
    expect(price).toHaveTextContent("מודל הערכת השווי לא מתאים")
    expect([...price.querySelectorAll("dl.content-start > div")].map((d) => d.textContent)).toEqual([
      "מרווח ביטחון margin of safetyהמודל לא מתאים",
    ])
  })
})

describe("a fund", () => {
  it("shows only what is happening now, and the reason once", async () => {
    await showState("fund", { getFilingNews: async () => filingNews })
    expect(titles()).toEqual(["מה קורה עכשיו?"])
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^FUND$/)
    expect(screen.getAllByText(/לקרן אין קריאה/)).toHaveLength(1)
    expect(screen.queryByText(/לא רלוונטית לקרן/)).not.toBeInTheDocument()
    expect(screen.queryByRole("meter")).not.toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "קריאה כסיפור" })).not.toBeInTheDocument()
    expect(screen.queryByText("מה חדש מאז הדוח השנתי")).not.toBeInTheDocument()
    const now = question("מה קורה עכשיו?")
    expect(now.querySelectorAll("dl > div")).toHaveLength(1)
    await userEvent.click(within(now).getByText("מי אמר את זה"))
    expect(within(now.querySelector("details")!).getAllByRole("listitem")).toHaveLength(3)
  })
})

describe("a fund with old company rows", () => {
  it("leaves the company agents out of who said it", async () => {
    const old = stockFixture("normal").results.filter((r) => ["earnings", "institutional"].includes(r.agent_type))
    expect(old).toHaveLength(2)
    await showState("fund", {}, (fixture) => fixture.results.push(...old))
    const now = question("מה קורה עכשיו?")
    await userEvent.click(within(now).getByText("מי אמר את זה"))
    const said = within(now.querySelector("details")!)
    expect(said.getAllByRole("listitem")).toHaveLength(3)
    expect(now.querySelector("details")).not.toHaveTextContent("דוחות מול תחזיות")
    expect(now.querySelector("details")).not.toHaveTextContent("גופים מוסדיים")
  })
})

describe("page states", () => {
  it("is busy while loading", () => {
    show(repository(stockFixture("normal"), { getExplanations: () => pending() }))
    expect(screen.getByRole("status", { name: "טוען את ניתוח המניה" })).toHaveAttribute("aria-busy", "true")
  })

  it("offers to run the analysis when there is none", async () => {
    const create = jest.fn(() => pending<never>())
    show(
      repository(stockFixture("normal"), { getExplanations: notFound, getResults: async () => [] }),
      "MSFT",
      { getAll: jest.fn(), create },
    )
    expect(await screen.findByRole("heading", { name: "אין עדיין ניתוח למניה הזאת" })).toBeInTheDocument()
    // Nothing to miss yet: the header doesn't report a missing price
    expect(screen.queryByText("מחיר: אין נתון")).not.toBeInTheDocument()
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^MSFT$/)
    expect(screen.getByTestId("chart")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "מורחב" })).toHaveAttribute("href", "/symbols/MSFT/extended")
    expect(screen.getByRole("link", { name: "רגיל" })).toHaveAttribute("aria-current", "page")
    expect(screen.queryByRole("region", { name: "מה קורה עכשיו?" })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "הרצת ניתוח" }))
    expect(create).toHaveBeenCalledWith({ symbols: ["MSFT"], agents: null, force: false })
  })

  it("says what failed and tries again", async () => {
    const fixture = stockFixture("normal")
    let calls = 0
    const getExplanations = jest.fn(async () => {
      if ((calls += 1) <= 2) throw new ApiError("Backend unavailable", 502)
      return fixture.explanations
    })
    show(repository(fixture, { getExplanations }))
    const alert = await screen.findByRole("alert", undefined, { timeout: 5000 })
    expect(alert).toHaveTextContent("הטעינה נכשלה")
    expect(alert).toHaveTextContent("Backend unavailable")
    await userEvent.click(within(alert).getByRole("button", { name: "ניסיון חוזר" }))
    expect(await screen.findByRole("region", { name: "הקריאה" })).toBeInTheDocument()
  })

  it("keeps the sentences when the stored results don't load, and claims nothing about them", async () => {
    show(repository(stockFixture("normal"), { getResults: () => Promise.reject(new ApiError("boom", 500)) }))
    expect(await screen.findByText(/boom/)).toBeInTheDocument()
    expect(question("מה החברה עושה?")).toHaveTextContent("פועלת בענף")
    expect(screen.queryByText("אין סוכן עם סימן שלילי.")).not.toBeInTheDocument()
    expect(screen.queryByText(/תיאור החברה/)).not.toBeInTheDocument()
    expect(screen.queryByText("מי אמר את זה")).not.toBeInTheDocument()
  })

  it("keeps the filing news after the questions, and drops it when off", async () => {
    await showState("normal", { getFilingNews: async () => filingNews })
    const news = await screen.findByText("מה חדש מאז הדוח השנתי")
    const last = question("מה ישנה את דעתנו?")
    await waitFor(() => expect(last.compareDocumentPosition(news) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy())
  })
})

describe("figures of a model that doesn't fit, and a missing description", () => {
  it("keeps the raw figures closed and without gain or loss colour", async () => {
    await showState("unfit")
    const price = question("האם היא יקרה?")
    const summary = await within(price).findByText("להציג את המספרים הגולמיים")
    const raw = summary.closest("details")!
    expect(raw.open).toBe(false)
    expect(raw).toHaveTextContent("+140.00%")
    expect(raw).toHaveTextContent("לבדיקה בלבד. פער כזה מעיד על קלט או הנחה שגויים, ולא על מציאה.")
    expect(summary).toHaveClass("min-h-11")
    expect(raw.querySelector(".text-ok, .text-bad, .bg-ok, .bg-bad")).toBeNull()
  })

  it("has no raw figures for a model that fits", async () => {
    await showState("normal")
    expect(screen.queryByText("להציג את המספרים הגולמיים")).not.toBeInTheDocument()
  })

  it.each([
    ["stored before evidence was collected", null, "הוא יופיע אחרי הריצה הבאה"],
    ["that the provider didn't answer", { description: null }, "ספק הנתונים לא החזיר אותו"],
  ])("explains a description %s", async (_, evidence, why) => {
    await showState("normal", {}, (f) => {
      f.results.find((r) => r.agent_type === "broad_analysis")!.result.evidence = evidence
    })
    expect(question("מה החברה עושה?")).toHaveTextContent(`תיאור החברה: אין נתון. ${why}.`)
  })
})
