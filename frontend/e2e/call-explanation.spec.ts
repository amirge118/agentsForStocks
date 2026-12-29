import { expect, test, type Page } from "@playwright/test"

import { recommendation } from "../src/test/fixtures"
import { inventoryFixture } from "../src/test/inventory-fixtures"
import type { Recommendation } from "../src/types/api"

const RISK_CAP: Recommendation = {
  ...recommendation,
  action: "HOLD",
  signal: "neutral",
  weighted_score: 69,
  risk_override_applied: true,
  explanation: {
    code: "risk_cap",
    score_action: "BUY",
    against_score: false,
    analysts_reported: 7,
    text: "לפי הציון לבדו, שהוא +69.0, הקריאה היא קנייה. הקריאה בפועל היא החזקה, כי הסוכן שבודק סיכונים נתן סימן שלילי בביטחון גבוה.",
  },
}

const MODEL: Recommendation = {
  ...recommendation,
  symbol: "JPM",
  action: "SELL",
  signal: "bearish",
  weighted_score: 9.75,
  reasoning: "Credit losses are rising faster than income.",
  explanation: {
    code: "model",
    score_action: "HOLD",
    against_score: true,
    analysts_reported: 7,
    text: "לפי הציון לבדו, שהוא +9.8, הקריאה היא החזקה. הקריאה בפועל הולכת נגד כיוון הציון. המודל בחר בקריאת מכירה. זה הנימוק שלו:",
  },
}

async function mockApi(page: Page): Promise<void> {
  const list = [RISK_CAP, MODEL]
  await page.route("**/api/backend/**", (route) => route.fulfill({ json: [] }))
  await page.route("**/api/backend/symbols", (route) =>
    route.fulfill({ json: list.map((rec) => ({ symbol: rec.symbol, recommendation: rec })) }),
  )
  const { inventory, results } = inventoryFixture("company")
  for (const rec of list) {
    await page.route(`**/api/backend/symbols/${rec.symbol}/inventory`, (route) =>
      route.fulfill({ json: { ...inventory, symbol: rec.symbol } }),
    )
    await page.route(`**/api/backend/symbols/${rec.symbol}/results**`, (route) => route.fulfill({ json: results }))
    await page.route(`**/api/backend/symbols/${rec.symbol}/recommendation`, (route) => route.fulfill({ json: rec }))
  }
}

for (const rec of [RISK_CAP, MODEL]) {
  test(`a ${rec.weighted_score} ${rec.action} says why on the extended page and in the story`, async ({ page }) => {
    await mockApi(page)
    for (const path of [`/symbols/${rec.symbol}/extended`, `/symbols/${rec.symbol}/story`]) {
      await page.goto(path)
      await expect(page.getByText(rec.explanation!.text)).toBeVisible()
      await expect(page.getByText(rec.reasoning).first()).toBeVisible()
      // One explanation of the cap, not two
      await expect(page.getByText(/תקרת סיכון: סימן שלילי/)).toHaveCount(0)
    }
  })
}

test("a negative score inside the Hebrew sentence keeps its minus on the left", async ({ page }) => {
  const text = "לפי הציון לבדו, שהוא -12.4, הקריאה היא החזקה. זו גם הקריאה בפועל."
  const rec = { ...RISK_CAP, action: "HOLD", weighted_score: -12.4, explanation: { ...RISK_CAP.explanation, code: "rule", text } }
  await mockApi(page)
  await page.route("**/api/backend/symbols/AAPL/recommendation", (route) => route.fulfill({ json: rec }))
  await page.goto("/symbols/AAPL/extended")

  const [minus, digit] = await page.getByText(text).evaluate((paragraph) => {
    const walker = document.createTreeWalker(paragraph, NodeFilter.SHOW_TEXT)
    while (walker.nextNode()) {
      const node = walker.currentNode as Text
      const at = node.data.indexOf("-12.4")
      if (at < 0) continue
      return [at, at + 1].map((start) => {
        const range = document.createRange()
        range.setStart(node, start)
        range.setEnd(node, start + 1)
        return range.getBoundingClientRect().left
      })
    }
    return []
  })
  expect(minus).toBeLessThan(digit!)
})

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true })

  test("a watchlist marker opens by tap and by keyboard", async ({ page }) => {
    await mockApi(page)
    await page.goto("/")

    await page.getByText("למה? תקרת סיכון").tap()
    await expect(page.getByText(RISK_CAP.explanation!.text)).toBeVisible()

    const model = page.getByRole("group").filter({ hasText: "למה? החלטת המודל" })
    await model.locator("summary").focus()
    await page.keyboard.press("Enter")
    await expect(model).toContainText(MODEL.explanation!.text)
    await expect(model.getByText(MODEL.reasoning)).toBeVisible()

  })
})

for (const width of [390, 640, 700, 768, 800, 900, 1024, 1279, 1280, 1440]) {
  test(`at ${width}px a marker adds no sideways scroll and is 24px high`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await mockApi(page)
    await page.goto("/")
    const markers = page.locator("details")
    await expect(markers).toHaveCount(2)
    // The table's own scroll wrapper: the page itself never scrolls sideways
    const overflow = () =>
      page.locator("table").evaluate((table) => table.parentElement!.scrollWidth - table.parentElement!.clientWidth)

    await markers.evaluateAll((all) => all.forEach((el) => ((el as HTMLElement).style.display = "none")))
    const without = await overflow()
    await markers.evaluateAll((all) => all.forEach((el) => ((el as HTMLElement).style.display = "")))

    for (const summary of await page.locator("summary").all()) {
      expect((await summary.boundingBox())!.height).toBeGreaterThanOrEqual(24)
    }
    expect(await overflow()).toBeLessThanOrEqual(without)
    for (const summary of await page.locator("summary").all()) await summary.click()
    expect(await overflow()).toBeLessThanOrEqual(without)
  })
}
