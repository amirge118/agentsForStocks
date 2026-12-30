import { expect, test, type Page } from "@playwright/test"

import { filingNews, symbolTrackRecord } from "../src/test/fixtures"
import { stockAgents, stockFixture, type StockState } from "../src/test/stock-fixtures"
import { sidewaysOverflow, violations } from "./checks"
import { API, json, mockApi } from "./routes"

const TITLES = [
  "מה החברה עושה?",
  "האם העסק טוב?",
  "האם היא צומחת?",
  "האם היא יקרה?",
  "מה יכול להשתבש?",
  "מה קורה עכשיו?",
  "מה ישנה את דעתנו?",
]

const WIDTHS = [
  { width: 1280, height: 800 },
  { width: 390, height: 844 },
]

/** One state of the stock page, on a Friday: Thursday's data isn't stale yet. */
async function open(page: Page, state: StockState): Promise<string> {
  const { symbol, explanations, results, recommendation } = stockFixture(state)
  await page.clock.setFixedTime(new Date("2026-12-25T12:00:00Z"))
  await mockApi(page)
  const at = `${API}/symbols/${symbol}`
  // Registered after mockApi, so these win
  await page.route(`${API}/agents`, (route) => json(route, stockAgents))
  await page.route(`${at}/explanations`, (route) => json(route, explanations))
  await page.route(`${at}/results**`, (route) => {
    const agent = new URL(route.request().url()).searchParams.get("agent")
    return json(route, agent ? results.filter((r) => r.agent_type === agent) : results)
  })
  await page.route(`${at}/recommendation`, (route) =>
    recommendation ? json(route, recommendation) : json(route, { detail: "none" }, 404),
  )
  await page.route(`${at}/outcomes**`, (route) => json(route, symbolTrackRecord))
  await page.route(`${at}/filing-news`, (route) => json(route, { ...filingNews, symbol, status: "off", lines: [] }))
  await page.goto(`/symbols/${symbol}`)
  await expect(page.getByRole("region", { name: "מה קורה עכשיו?" })).toContainText("נוטה כלפי מעלה")
  await expect(page.getByText("מי אמר את זה").first()).toBeVisible()
  await expect(page.getByTestId("price-chart").locator("canvas").first()).toBeVisible()
  return symbol
}

test("a very long word from a provider or a model stays on a phone's screen", async ({ page }) => {
  const word = "w".repeat(200)
  await page.setViewportSize({ width: 390, height: 844 })
  const { symbol, results } = stockFixture("normal")
  await open(page, "normal")
  await page.route(`${API}/symbols/${symbol}/results**`, (route) =>
    json(
      route,
      results.map((row) => {
        const evidence = row.result.evidence as object | null | undefined
        return { ...row, result: { ...row.result, reasoning: word, evidence: evidence && { ...evidence, description: word } } }
      }),
    ),
  )
  await page.reload()
  await page.getByText("מי אמר את זה").first().click()
  const words = page.getByText(word)
  await expect(words.first()).toBeVisible()
  expect(await words.count()).toBeGreaterThan(1) // the description and an agent's reasoning
  expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
})

const questions = (page: Page) =>
  page.getByRole("heading", { level: 2 }).filter({ hasText: new RegExp(TITLES.map((t) => t.replace("?", "\\?")).join("|")) })

for (const viewport of WIDTHS) {
  for (const [state, titles] of [
    ["normal", TITLES],
    ["unfit", TITLES],
    ["fund", ["מה קורה עכשיו?"]],
  ] as const) {
    test(`${stockFixture(state).symbol} (${state}) at ${viewport.width}px`, async ({ page }) => {
      await page.setViewportSize(viewport)
      await open(page, state)

      await expect(questions(page)).toHaveText([...titles])
      expect(await violations(page)).toEqual([])
      // Every disclosure open: the widest and busiest the page gets
      for (const summary of await page.getByText("מי אמר את זה").all()) await summary.click()
      for (const summary of await page.getByText("להציג את המספרים הגולמיים").all()) await summary.click()
      expect(await violations(page)).toEqual([])
      expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
    })
  }

  test(`the call and its reason are on the first screen at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport)
    await open(page, "normal")
    const reason = page.getByText("זו גם הקריאה בפועל.", { exact: false })
    const box = (await reason.boundingBox())!
    expect(box.y + box.height).toBeLessThanOrEqual(viewport.height)
  })
}

test("only the price chart calls a provider, and the call is quick", async ({ page }) => {
  const requested: string[] = []
  page.on("request", (request) => {
    const { pathname } = new URL(request.url())
    if (pathname.startsWith("/api/")) requested.push(pathname.replace("/api/backend", ""))
  })
  await open(page, "normal")
  await page.waitForLoadState("networkidle")
  expect([...new Set(requested)].sort()).toEqual([
    "/agents",
    // The saved layout and the inventory it is applied with: the database only (T-43)
    "/layouts/stock",
    "/symbols/AAPL/explanations",
    "/symbols/AAPL/filing-news",
    "/symbols/AAPL/inventory",
    "/symbols/AAPL/outcomes",
    "/symbols/AAPL/prices",
    "/symbols/AAPL/recommendation",
    "/symbols/AAPL/results",
  ])
})

test("who said it opens by keyboard, and the extended view is a tab away", async ({ page }) => {
  await open(page, "normal")
  const business = page.getByRole("region", { name: "האם העסק טוב?" })
  await business.locator("summary").focus()
  await page.keyboard.press("Enter")
  await expect(business.getByText("Switching costs hold customers.", { exact: false })).toBeVisible()
  await page.getByRole("link", { name: "מורחב" }).click()
  await expect(page).toHaveURL(/\/symbols\/AAPL\/extended$/)
  await page.getByRole("link", { name: "רגיל" }).click()
  await expect(page).toHaveURL(/\/symbols\/AAPL$/)
})

test("a stock never analysed offers the run, and a failed load says so", async ({ page }) => {
  await mockApi(page)
  await page.goto("/symbols/MSFT")
  await expect(page.getByRole("button", { name: "הרצת ניתוח" })).toBeVisible()
  expect(await violations(page)).toEqual([])

  await page.route(`${API}/symbols/MSFT/explanations`, (route) => json(route, { detail: "Backend unavailable" }, 502))
  await page.reload()
  await expect(page.getByRole("alert").filter({ hasText: "הטעינה נכשלה" })).toContainText("Backend unavailable")
  expect(await violations(page)).toEqual([])
})

test("the range buttons read number first, in Hebrew order", async ({ page }) => {
  await open(page, "normal")
  for (const name of ["3 חודשים", "6 חודשים"]) {
    // Where the glyphs land, not the string: a left-to-right parent shows "חודשים 3"
    const [digit, word] = await page.getByRole("button", { name }).evaluate((button) => {
      const node = button.firstChild!
      const left = (from: number, to: number) => {
        const range = document.createRange()
        range.setStart(node, from)
        range.setEnd(node, to)
        return range.getBoundingClientRect().left
      }
      return [left(0, 1), left(2, node.textContent!.length)]
    })
    expect(digit, name).toBeGreaterThan(word!)
  }
})

test("a negative number in a question sentence keeps its minus on the left", async ({ page }) => {
  const { explanations } = stockFixture("normal")
  const change = explanations.questions.find((q) => q.id === "change_mind")!
  const sentence = change.sentences[0]!
  // One number arrives as a figure, one is already written into the sentence
  sentence.text = "הציון רחוק מהסף למכירה, {limit}. הסף השני הוא -12."
  sentence.figures = [{ key: "limit", value: -15, display: "-15", unit: null }]
  await open(page, "normal")
  await page.route(`${API}/symbols/AAPL/explanations`, (route) => json(route, explanations))
  await page.reload()

  const region = page.getByRole("region", { name: "מה ישנה את דעתנו?" })
  await expect(region).toContainText("הסף השני")
  for (const number of ["-15", "-12"]) {
    // Where the glyphs land: without isolation the minus is drawn to the right of the digits
    const [minus, digit] = await region.evaluate((section, wanted) => {
      const walker = document.createTreeWalker(section, NodeFilter.SHOW_TEXT)
      while (walker.nextNode()) {
        const node = walker.currentNode as Text
        const at = node.data.indexOf(wanted)
        if (at < 0) continue
        return [at, at + 1].map((start) => {
          const range = document.createRange()
          range.setStart(node, start)
          range.setEnd(node, start + 1)
          return range.getBoundingClientRect().left
        })
      }
      return []
    }, number)
    expect(minus, number).toBeLessThan(digit!)
  }
})
