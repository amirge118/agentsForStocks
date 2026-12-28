import { expect, test, type Locator } from "@playwright/test"

import { overview } from "../src/test/fixtures"
import { API, json, mockApi } from "./routes"

test.use({ viewport: { width: 390, height: 844 } })

/** Every mark a row can carry: a call held by the risk cap that also waits for a review. */
const flagged = overview.map((row) =>
  row.recommendation
    ? {
        ...row,
        recommendation: {
          ...row.recommendation,
          risk_override_applied: true,
          needs_review: ["the model was unavailable"],
          explanation: {
            code: "risk_cap",
            score_action: "BUY",
            against_score: true,
            analysts_reported: 9,
            text: "מגבלת הסיכון חוסמת קנייה.",
          },
        },
      }
    : row,
)

async function onScreen(target: Locator) {
  await expect(target).toBeInViewport({ ratio: 1 })
}

test.beforeEach(async ({ page }) => {
  await mockApi(page)
  await page.route(`${API}/symbols`, (route) => json(route, flagged))
  await page.goto("/watchlist")
})

test("a row with every mark keeps its score and its actions on a phone", async ({ page }) => {
  const row = page.getByRole("row").filter({ has: page.getByRole("link", { name: "AAPL" }) })
  await expect(row.getByText(/למה\?/)).toBeVisible()

  await onScreen(row.getByRole("cell").filter({ hasText: /^[+-]\d+\.\d$/ }))
  await onScreen(row.getByRole("button", { name: "פעולות עבור AAPL" }))
})

test("asking to remove keeps both answers on screen and focus on the safe one", async ({ page }) => {
  const actions = page.getByRole("button", { name: "פעולות עבור AAPL" })
  await actions.click()
  await page.getByRole("menuitem", { name: "הסרה…" }).click()

  const keep = page.getByRole("button", { name: "להשאיר" })
  await onScreen(keep)
  await onScreen(page.getByRole("button", { name: "הסרה של AAPL" }))
  await expect(keep).toBeFocused()

  // What the question covers is out of reach: not just hidden behind it
  const covered = page.getByRole("link", { name: "AAPL", includeHidden: true })
  await expect(covered).toBeHidden()
  await covered.evaluate((link: HTMLElement) => link.focus())
  await expect(keep).toBeFocused()

  await keep.press("Escape")
  await expect(keep).toBeHidden()
  await expect(actions).toBeFocused()
  await expect(covered).toBeVisible()

  await actions.click()
  await page.getByRole("menuitem", { name: "הסרה…" }).click()
  await keep.press("Enter")
  await expect(actions).toBeFocused()
})
