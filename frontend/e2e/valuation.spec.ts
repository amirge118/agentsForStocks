import { expect, test } from "@playwright/test"

import { agentResults, recommendation } from "../src/test/fixtures"

test("an unfit valuation keeps its raw figures closed until asked, from the keyboard", async ({ page }) => {
  const unfit = agentResults
    .filter((r) => r.agent_type === "valuation")
    .map((r) => ({ ...r, result: { ...r.result, margin_of_safety: 31.53 } }))
  await page.route("**/api/backend/**", (route) => route.fulfill({ json: [] }))
  await page.route("**/api/backend/symbols/AAPL/recommendation", (route) => route.fulfill({ json: recommendation }))
  await page.route("**/api/backend/symbols/AAPL/results**", (route) => route.fulfill({ json: unfit }))
  await page.goto("/symbols/AAPL/story")

  await expect(page.getByText("The valuation model doesn't fit this company, so it gives no signal")).toBeVisible()
  await expect(page.getByText("+3153.00%")).toBeHidden()

  await page.getByText("Show the raw figures").focus()
  await page.keyboard.press("Enter")
  await expect(page.getByText("+3153.00%")).toBeVisible()
})
