/** Arranging the regular page (T-43), against a server that keeps the layout in memory. */
import { expect, test, type Page } from "@playwright/test"

import DEFAULT from "../src/test/default-layout.json"
import { filingNews, recommendation, symbolTrackRecord } from "../src/test/fixtures"
import { inventoryFixture } from "../src/test/inventory-fixtures"
import { stockAgents } from "../src/test/stock-fixtures"
import { sidewaysOverflow, violations } from "./checks"
import { API, json, mockApi } from "./routes"

const WIDTHS = [
  { width: 1280, height: 800 },
  { width: 390, height: 844 },
]

/** Set ARRANGE_SHOTS to a directory to keep the screenshots. */
async function shot(page: Page, name: string, fullPage = true) {
  const directory = process.env.ARRANGE_SHOTS
  if (directory) await page.screenshot({ path: `${directory}/${name}-${page.viewportSize()!.width}.png`, fullPage })
}

async function serve(page: Page) {
  // Sentences, rows and statuses from one set of results, the backend's contract file
  const { explanations, results, inventory } = inventoryFixture("company")
  const stored = results.find((r) => r.agent_type === "recommendation")!.result
  const server = { saved: null as string[] | null, fail: false }
  const layout = () => ({ blocks: server.saved ?? DEFAULT, is_default: server.saved === null })
  await page.clock.setFixedTime(new Date("2026-12-25T12:00:00Z"))
  await mockApi(page)
  const at = `${API}/symbols/AAPL`
  await page.route(`${API}/agents`, (route) => json(route, stockAgents))
  await page.route(`${at}/explanations`, (route) => json(route, explanations))
  await page.route(`${at}/results**`, (route) => json(route, results))
  await page.route(`${at}/recommendation`, (route) =>
    json(route, {
      ...recommendation,
      ...stored,
      run_date: explanations.run_date,
      needs_review: [],
      compliance: { status: "pass", findings: [], original_reasoning: null },
      explanation: null,
    }),
  )
  await page.route(`${at}/outcomes**`, (route) => json(route, symbolTrackRecord))
  await page.route(`${at}/filing-news`, (route) => json(route, { ...filingNews, status: "off", lines: [] }))
  // The statuses follow the layout, as the backend's do
  await page.route(`${at}/inventory`, (route) =>
    json(route, {
      ...inventory,
      blocks: inventory.blocks.map((block) => {
        if ((block.drawing !== "card" && block.drawing !== "native") || block.status === "missing") return block
        return { ...block, status: layout().blocks.includes(block.id) ? "shown" : "stored_not_shown" }
      }),
    }),
  )
  await page.route(`${API}/layouts/stock`, (route) => {
    const method = route.request().method()
    if (method !== "GET" && server.fail) return json(route, { detail: "Database is down" }, 500)
    if (method === "PUT") server.saved = (route.request().postDataJSON() as { blocks: string[] }).blocks
    if (method === "DELETE") {
      server.saved = null
      return route.fulfill({ status: 204 })
    }
    return json(route, layout())
  })
  return server
}

/** Visible controls lower than 44px. */
const small = (page: Page, selector: string) =>
  page.locator(selector).evaluateAll((all) =>
    all
      .filter((e) => e.checkVisibility() && e.getBoundingClientRect().height < 43.5)
      .map((e) => `${e.tagName} ${e.textContent?.trim().slice(0, 40)}`),
  )

const risk = (page: Page) => page.getByRole("region", { name: "מה יכול להשתבש?" })
const order = (page: Page) =>
  risk(page)
    .locator("[data-line]")
    .evaluateAll((all) => all.map((e) => e.getAttribute("data-line")))

async function checks(page: Page) {
  expect(await violations(page)).toEqual([])
  expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
}

for (const viewport of WIDTHS) {
  test(`add, reload, move by keyboard, remove, reset at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport)
    const server = await serve(page)

    // Add on the extended page, by keyboard
    await page.goto("/symbols/AAPL/extended")
    await page.getByRole("link", { name: "מה יכול להשתבש?" }).click()
    const card = page.locator('[data-block="risk.short_ratio"]')
    const button = card.locator("[data-act]")
    await expect(button).toHaveText("הוסף לדף הרגיל")
    await button.focus()
    await page.keyboard.press("Enter")
    await expect(button).toHaveText("הסר")
    await expect(button).toBeFocused()
    await expect(page.getByRole("status").filter({ hasText: "נוסף לדף הרגיל" })).toBeAttached()
    await expect.poll(() => server.saved).toContain("risk.short_ratio")
    expect(await small(page, "main [data-act]")).toEqual([])
    await checks(page)
    await card.scrollIntoViewIfNeeded()
    await shot(page, "extended-added", false)

    // It is on the regular page, and after a reload too
    await page.goto("/symbols/AAPL")
    await expect(risk(page).locator('[data-block="risk.short_ratio"]')).toBeVisible()
    await expect(page.getByRole("region", { name: "הקריאה" })).toContainText("למה הקריאה הזאת")
    // The status and the value come from the same results
    await expect(risk(page).locator('[data-block="risk.short_ratio"]')).not.toContainText("אין נתון")
    await page.reload()
    await expect(risk(page).locator('[data-block="risk.short_ratio"]')).toBeVisible()
    await checks(page)
    await shot(page, "regular-added")

    // Arrange by keyboard
    const toggle = page.getByRole("button", { name: "סידור הדף" })
    await toggle.focus()
    await page.keyboard.press("Enter")
    await expect(toggle).toHaveAttribute("aria-pressed", "true")
    const down = risk(page).getByRole("button", { name: "הזזה למטה: חוב מול הון" })
    await down.focus()
    await page.keyboard.press("Enter")
    await expect.poll(() => order(page)).toEqual([
      "risk.current_ratio",
      "risk.debt",
      "risk.beta",
      "risk.view",
      "risk.short_ratio",
    ])
    await expect(down).toBeFocused()
    await expect.poll(() => server.saved?.indexOf("risk.current_ratio")).toBeLessThan(server.saved!.indexOf("risk.debt"))
    // To the end: the button is disabled, and the focus goes to the opposite one
    await page.keyboard.press("Enter")
    await expect(risk(page).getByRole("button", { name: "הזזה למעלה: חוב מול הון" })).toBeFocused()
    await expect(down).toBeDisabled()
    expect(await small(page, "main [data-line] button")).toEqual([])
    await checks(page)
    await shot(page, "arranging")

    // Remove
    const remove = risk(page).locator('[data-line="risk.beta"] [data-act="remove"]')
    await remove.focus()
    await page.keyboard.press("Enter")
    await expect(risk(page).locator('[data-line="risk.beta"]')).toHaveCount(0)
    await expect(risk(page).locator('[data-line="risk.debt"] [data-act="remove"]')).toBeFocused()
    await expect(risk(page).locator("dt").filter({ hasText: "ביטא" })).toHaveCount(0)
    await expect.poll(() => server.saved).not.toContain("risk.beta")

    // A refused save brings the block back, with a message
    server.fail = true
    await risk(page).locator('[data-line="risk.debt"] [data-act="remove"]').click()
    await expect(page.getByText("השינוי לא נשמר").first()).toBeVisible()
    await expect(risk(page).locator('[data-line="risk.debt"]')).toHaveCount(1)
    await shot(page, "save-failed", false)
    server.fail = false

    // Reset, with a confirmation
    const reset = page.getByRole("button", { name: "חזרה לברירת המחדל" })
    await reset.focus()
    await page.keyboard.press("Enter")
    const dialog = page.getByRole("dialog", { name: "לחזור לברירת המחדל?" })
    await expect(dialog.getByRole("button", { name: "ביטול" })).toBeFocused()
    expect(await small(page, "dialog button")).toEqual([])
    await checks(page)
    await shot(page, "reset-dialog", false)
    await page.keyboard.press("Escape")
    await expect(dialog).toHaveCount(0)
    await expect(reset).toBeFocused()
    // A refused reset keeps the dialog, with the focus still in it
    server.fail = true
    await page.keyboard.press("Enter")
    await page.keyboard.press("Tab")
    await page.keyboard.press("Enter")
    await expect(dialog.getByRole("alert")).toBeVisible()
    await expect(dialog.getByRole("button", { name: "ביטול" })).toBeFocused()
    server.fail = false
    await page.keyboard.press("Tab")
    await page.keyboard.press("Enter")
    await expect(dialog).toHaveCount(0)
    await expect(toggle).toBeFocused()
    await expect.poll(() => server.saved).toBeNull()
    await expect(risk(page).locator('[data-block="risk.short_ratio"]')).toHaveCount(0)
    await expect(reset).toHaveCount(0)
    await checks(page)
  })

  test(`a layout that can't be read shows the default and says so at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport)
    await serve(page)
    await page.route(`${API}/layouts/stock`, (route) => json(route, { detail: "Backend unavailable" }, 502))
    await page.goto("/symbols/AAPL")
    await expect(page.getByText("הסידור השמור לא נטען")).toBeVisible()
    await expect(risk(page)).toContainText("מי אמר את זה")
    await expect(page.getByRole("button", { name: "סידור הדף" })).toHaveCount(0)
    await checks(page)
    await shot(page, "layout-unknown", false)
  })
}

test("Escape pressed twice during a reset doesn't close the dialog", async ({ page }) => {
  const server = await serve(page)
  server.saved = DEFAULT.filter((id) => id !== "risk.debt")
  let answer: ((status: number) => void) | undefined
  await page.route(`${API}/layouts/stock`, async (route) => {
    if (route.request().method() !== "DELETE") return route.fallback()
    const status = await new Promise<number>((resolve) => (answer = resolve))
    if (status !== 204) return json(route, { detail: "Database is down" }, status)
    server.saved = null
    return route.fulfill({ status })
  })
  await page.goto("/symbols/AAPL")
  await page.getByRole("button", { name: "סידור הדף" }).click()
  await page.getByRole("button", { name: "חזרה לברירת המחדל" }).click()
  const dialog = page.getByRole("dialog", { name: "לחזור לברירת המחדל?" })
  const confirm = dialog.getByRole("button", { name: "כן, לחזור" })
  await confirm.focus()
  await page.keyboard.press("Enter")
  await expect(confirm).toBeDisabled()
  await page.keyboard.press("Escape")
  await page.keyboard.press("Escape")
  await expect.poll(() => answer).toBeDefined()
  await expect(dialog).toBeVisible()
  answer!(500)
  answer = undefined
  await expect(dialog.getByRole("alert")).toBeVisible()
  await expect(dialog.getByRole("button", { name: "ביטול" })).toBeFocused()
  // And the retry works
  await confirm.click()
  await expect.poll(() => answer).toBeDefined()
  answer!(204)
  await expect(dialog).toHaveCount(0)
  await expect.poll(() => server.saved).toBeNull()
})

test("after a retry of the inventory the focused element is outlined", async ({ page }) => {
  await serve(page)
  await page.route(`${API}/symbols/AAPL/inventory`, (route) => json(route, { detail: "Backend unavailable" }, 502))
  await page.goto("/symbols/AAPL/extended")
  const retry = page.getByRole("alert").getByRole("button", { name: "ניסיון חוזר" })
  await retry.focus()
  await page.route(`${API}/symbols/AAPL/inventory`, (route) => json(route, inventoryFixture("company").inventory))
  await page.keyboard.press("Enter")
  await expect(page.getByRole("group", { name: "סינון לפי סטטוס" })).toBeVisible()
  const outline = () =>
    page.evaluate(() => {
      const style = getComputedStyle(document.activeElement!)
      return [document.activeElement !== document.body, style.outlineStyle, parseFloat(style.outlineWidth)]
    })
  expect(await outline()).toEqual([true, "solid", 2])
})
