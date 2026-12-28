import { expect, test, type Page } from "@playwright/test"

import { symbolTrackRecord } from "../src/test/fixtures"
import { inventoryFixture, withEvidence, withMissing, type ExtendedState } from "../src/test/inventory-fixtures"
import { stockAgents } from "../src/test/stock-fixtures"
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
type State = ExtendedState | "missing" | "old"

/** Set EXTENDED_SHOTS to a directory to keep a screenshot of every state. */
async function shot(page: Page, name: string) {
  const directory = process.env.EXTENDED_SHOTS
  if (directory) await page.screenshot({ path: `${directory}/${name}-${page.viewportSize()!.width}.png`, fullPage: true })
}

async function open(page: Page, state: State): Promise<string> {
  const fixture = inventoryFixture(state === "missing" || state === "old" ? "company" : state)
  const results = withEvidence(fixture.results, state === "old" ? "old" : "full")
  const inventory =
    state === "missing"
      ? withMissing(fixture.inventory, [
          "moat.intangibles",
          "moat.keywords",
          "valuation.methods",
          "risk.beta",
          "risk.short_ratio",
          "sentiment.headlines",
        ])
      : fixture.inventory
  const symbol = inventory.symbol
  await page.clock.setFixedTime(new Date("2026-12-25T12:00:00Z"))
  await mockApi(page)
  const at = `${API}/symbols/${symbol}`
  // Registered after mockApi, so these win
  await page.route(`${API}/agents`, (route) => json(route, stockAgents))
  await page.route(`${at}/inventory`, (route) => json(route, inventory))
  await page.route(`${at}/results**`, (route) => {
    const agent = new URL(route.request().url()).searchParams.get("agent")
    return json(route, agent ? results.filter((r) => r.agent_type === agent) : results)
  })
  await page.route(`${at}/outcomes**`, (route) => json(route, symbolTrackRecord))
  if (state === "fund") await page.route(`${at}/recommendation`, (route) => json(route, { detail: "none" }, 404))
  await page.goto(`/symbols/${symbol}/extended`)
  await expect(page.getByRole("group", { name: "סינון לפי סטטוס" })).toBeVisible()
  await expect(page.getByRole("table", { name: "קריאות קודמות" })).toBeVisible()
  await page.waitForLoadState("networkidle")
  return symbol
}

/** Controls of the page lower than the 44px of the information pages. */
async function smallTargets(page: Page): Promise<string[]> {
  return page.locator("main").evaluate((main) =>
    [...main.querySelectorAll<HTMLElement>("a[href], button, summary, input, select, [tabindex='0']")]
      .filter((e) => e.checkVisibility() && e.getBoundingClientRect().height > 0)
      // The chart's own canvas and library controls are not targets of this page
      .filter((e) => !e.closest(".recharts-wrapper") && e.getAttribute("role") !== "region")
      .filter((e) => e.getBoundingClientRect().height < 43.5)
      .map((e) => `${e.tagName} ${e.textContent?.trim().slice(0, 40)} ${e.getBoundingClientRect().height}`),
  )
}

async function openEverything(page: Page) {
  for (const details of await page.locator("main details").all()) {
    await details.evaluate((d) => ((d as HTMLDetailsElement).open = true))
  }
}

for (const viewport of WIDTHS) {
  for (const state of ["company", "unfit", "fund", "missing", "old"] as const) {
    test(`${state} at ${viewport.width}px`, async ({ page }) => {
      await page.setViewportSize(viewport)
      await open(page, state)

      await expect(page.getByRole("heading", { level: 2 }).filter({ hasText: /\?$/ })).toHaveText(TITLES)
      // All open on a desktop, only the first on a phone
      const opened = await page.locator("main section[aria-labelledby^=question-] > details").evaluateAll((all) =>
        all.map((d) => (d as HTMLDetailsElement).open),
      )
      expect(opened).toEqual(TITLES.map((_, i) => viewport.width >= 1024 || i === 0))
      expect(await violations(page)).toEqual([])
      expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
      await shot(page, state)

      await openEverything(page)
      expect(await violations(page)).toEqual([])
      expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
      expect(await smallTargets(page)).toEqual([])
      await shot(page, `${state}-open`)
    })
  }

  test(`filtered by keyboard at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport)
    await open(page, "company")
    const filter = page.getByRole("group", { name: "סינון לפי סטטוס" })
    const hidden = filter.getByRole("button", { name: /שמור ולא מוצג/ })
    await hidden.focus()
    await page.keyboard.press("Enter")
    await expect(hidden).toHaveAttribute("aria-pressed", "true")
    await expect(page.getByRole("status").filter({ hasText: "בסטטוס ״שמור ולא מוצג״" })).toBeVisible()
    await expect(page.locator('[data-block="moat.gross_margin"]')).toHaveCount(0)
    await expect(page.locator('[data-block="moat.intangibles"]')).toBeVisible()
    expect(await violations(page)).toEqual([])
    expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
    await shot(page, "filtered")
  })

  test(`a failed load offers a retry and the way back at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport)
    await mockApi(page)
    await page.route(`${API}/symbols/AAPL/inventory`, (route) => json(route, { detail: "Backend unavailable" }, 502))
    await page.goto("/symbols/AAPL/extended")
    const alert = page.getByRole("alert").filter({ hasText: "רשימת המידע לא נטענה" })
    await expect(alert).toContainText("Backend unavailable")
    expect(await violations(page)).toEqual([])
    expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
    expect(await smallTargets(page)).toEqual([])
    await shot(page, "failed")

    await page.route(`${API}/symbols/AAPL/inventory`, (route) => json(route, inventoryFixture("company").inventory))
    await alert.getByRole("button", { name: "ניסיון חוזר" }).click()
    await expect(page.getByRole("group", { name: "סינון לפי סטטוס" })).toBeVisible()
  })
}

for (const viewport of WIDTHS) {
  test(`stored evidence by keyboard at ${viewport.width}px`, async ({ page }) => {
    const dialogs: string[] = []
    page.on("dialog", (dialog) => {
      dialogs.push(dialog.message())
      void dialog.dismiss()
    })
    await page.setViewportSize(viewport)
    await open(page, "company")
    await openEverything(page)
    await page.locator("main details details").evaluateAll((all) => all.forEach((d) => ((d as HTMLDetailsElement).open = false)))

    const income = page.locator('[data-block="financial_history.income_statement"]')
    await income.getByText("הטבלה המלאה").focus()
    await page.keyboard.press("Enter")
    const table = income.getByRole("table")
    await expect(table).toBeVisible()
    // The oldest year is drawn left of the newest, in the table and in the chart
    const x = async (locator: ReturnType<Page["locator"]>) => (await locator.boundingBox())!.x
    expect(await x(table.getByRole("columnheader", { name: "2022" }))).toBeLessThan(
      await x(table.getByRole("columnheader", { name: "2026" })),
    )
    const chart = income.getByRole("img", { name: /^הכנסות/ })
    expect(await x(chart.locator('[data-year="2022"]'))).toBeLessThan(await x(chart.locator('[data-year="2026"]')))
    expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
    expect(await violations(page)).toEqual([])
    // The names of the measures stay in view beside whichever years are scrolled to
    const name = table.getByRole("rowheader", { name: "הכנסות" })
    await expect(name).toBeInViewport({ ratio: 1 })
    // A year's figures end where its heading ends
    const end = async (locator: ReturnType<Page["locator"]>) =>
      locator.evaluate((cell) => {
        const range = document.createRange()
        range.selectNodeContents(cell)
        return range.getBoundingClientRect().right
      })
    const newest = table.getByRole("row", { name: /^הכנסות/ }).getByRole("cell").last()
    expect(Math.abs((await end(newest)) - (await end(table.getByRole("columnheader", { name: "2026" }))))).toBeLessThan(4)
    await income.screenshot(snap("table"))

    const headlines = page.locator('[data-block="sentiment.headlines"]')
    await expect(headlines.locator("img, script")).toHaveCount(0)
    await expect(headlines.getByRole("link").first()).toHaveAttribute("rel", "noopener noreferrer")
    for (const link of await headlines.locator("a").all()) {
      expect(await link.getAttribute("href")).toMatch(/^https:\/\//)
    }
    expect(dialogs).toEqual([])

    function snap(name: string) {
      const directory = process.env.EXTENDED_SHOTS
      return directory ? { path: `${directory}/${name}-${viewport.width}.png` } : {}
    }
    for (const id of [
      "financial_history.margins",
      "growth.estimates",
      "earnings.surprises",
      "sentiment.headlines",
      "sentiment.insider_trades",
      "institutional.holders",
    ]) {
      await page.locator(`[data-block="${id}"]`).screenshot(snap(id))
    }
  })

  test(`cards waiting for the rows, then without them, at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport)
    await mockApi(page)
    const fail: (() => void)[] = []
    let released = false
    await page.route(`${API}/symbols/AAPL/results**`, async (route) => {
      if (!released) await new Promise<void>((resolve) => fail.push(resolve))
      await json(route, { detail: "Rows are down" }, 502)
    })
    await page.goto("/symbols/AAPL/extended")
    const card = page.locator('[data-block="broad_analysis.profile"]')
    await expect(card.locator("[aria-busy=true]")).toBeVisible()
    await expect(card).not.toContainText("אין נתון")
    expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
    await shot(page, "rows-loading")

    released = true
    fail.forEach((release) => release())
    await expect(card).toContainText("הנתון לא נטען", { timeout: 20_000 })
    await expect(card).not.toContainText("אין נתון")
    await expect(page.getByRole("alert").filter({ hasText: "תוצאות הסוכנים" })).toBeVisible()
    expect(await violations(page)).toEqual([])
    expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
    await shot(page, "rows-failed")
  })
}

test("on a phone, a question opens from the list and by keyboard", async ({ page }) => {
  await page.setViewportSize(WIDTHS[1]!)
  await open(page, "company")
  const questions = page.locator("main section[aria-labelledby^=question-] > details")
  await page.getByRole("link", { name: "מה יכול להשתבש?" }).focus()
  await page.keyboard.press("Enter")
  await expect(questions.nth(4)).toHaveAttribute("open", "")
  await expect(questions.nth(4).locator("summary").first()).toBeFocused()
  await expect(questions.nth(4).locator("summary").first()).toBeInViewport()
  await expect(page).toHaveURL(/\/extended$/)
  await page.keyboard.press("Enter")
  await expect(questions.nth(4)).not.toHaveAttribute("open", "")
  await shot(page, "questions-closed")
})

test("reached from the regular page and back, by keyboard", async ({ page }) => {
  await mockApi(page)
  await page.goto("/symbols/AAPL")
  await page.getByRole("link", { name: "מורחב" }).focus()
  await page.keyboard.press("Enter")
  await expect(page).toHaveURL(/\/symbols\/AAPL\/extended$/)
  await expect(page.getByRole("link", { name: "מורחב" })).toHaveAttribute("aria-current", "page")
  const view = page.locator('[data-block="moat.view"]')
  await view.locator("summary").focus()
  await page.keyboard.press("Enter")
  await expect(view.locator("details")).toHaveAttribute("open", "")
  await page.getByRole("link", { name: "חזרה לדף המניה" }).focus()
  await page.keyboard.press("Enter")
  await expect(page).toHaveURL(/\/symbols\/AAPL$/)
})
