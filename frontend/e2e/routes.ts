import { expect, type Locator, type Page, type Route } from "@playwright/test"

import {
  agentResults,
  filingNews,
  llmCalls,
  llmProviders,
  llmUsage,
  overview,
  priceHistory,
  recommendation,
  runs,
  symbolTrackRecord,
  trackRecord,
} from "../src/test/fixtures"
import { inventoryFixture } from "../src/test/inventory-fixtures"
import { stockFixture } from "../src/test/stock-fixtures"

export const API = "**/api/backend"

/** A filled agents table, for the route checks; other tests keep the empty list. */
export const agents = ["technicals", "moat", "risk", "recommendation"].map((name) => ({
  name,
  description: `${name} agent`,
  depends_on: [],
  recommendation_weight: name === "recommendation" ? 0 : 15,
  refresh: { max_age_days: 0, on_new_report: false },
  profile: { provider: "anthropic", model: null, skills: [], use_llm: true },
}))

export async function json(route: Route, body: unknown, status = 200): Promise<void> {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  })
}

/** Every API call answered from the fixtures; returns the bodies of the started runs. */
export async function mockApi(page: Page): Promise<string[]> {
  const posted: string[] = []
  await page.route(`${API}/symbols`, (route) => json(route, overview))
  await page.route(`${API}/symbols/AAPL/recommendation`, (route) => json(route, recommendation))
  await page.route(`${API}/symbols/MSFT/recommendation`, (route) =>
    json(route, { detail: "No recommendation for MSFT yet" }, 404),
  )
  await page.route(`${API}/runs**`, (route) => json(route, runs))
  await page.route(`${API}/symbols/*/prices**`, (route) => json(route, priceHistory))
  await page.route(`${API}/symbols/AAPL/results**`, (route) => {
    const agent = new URL(route.request().url()).searchParams.get("agent")
    return json(route, agent ? agentResults.filter((r) => r.agent_type === agent) : agentResults)
  })
  await page.route(`${API}/symbols/AAPL/explanations`, (route) => json(route, stockFixture("normal").explanations))
  await page.route(`${API}/symbols/MSFT/explanations`, (route) =>
    json(route, { detail: "No analysis for MSFT yet" }, 404),
  )
  await page.route(`${API}/symbols/AAPL/inventory`, (route) => json(route, inventoryFixture("company").inventory))
  await page.route(`${API}/symbols/MSFT/inventory`, (route) => json(route, { detail: "No analysis for MSFT yet" }, 404))
  await page.route(`${API}/symbols/MSFT/results**`, (route) => json(route, []))
  await page.route(`${API}/agents`, (route) => json(route, []))
  await page.route(`${API}/layouts/stock`, (route) => json(route, { blocks: [], is_default: true }))
  // Registered after /runs** so it takes precedence for a run's LLM calls
  await page.route(`${API}/runs/*/llm-calls`, (route) => json(route, llmCalls))
  await page.route(`${API}/llm/usage**`, (route) => json(route, llmUsage))
  await page.route(`${API}/llm/providers`, (route) => json(route, llmProviders))
  await page.route(`${API}/outcomes/track-record**`, (route) => json(route, trackRecord))
  await page.route(`${API}/symbols/*/outcomes**`, (route) => json(route, symbolTrackRecord))
  // The card is off unless the backend says otherwise; the fixture turns it on
  await page.route(`${API}/symbols/*/filing-news`, (route) => json(route, filingNews))
  await page.route(`${API}/pipeline/runs`, async (route) => {
    posted.push(route.request().postData() ?? "")
    return json(
      route,
      { pipeline_run_id: "p1", run_date: "2026-10-23", symbols: ["AAPL", "MSFT"], agents: ["a"], force: false },
      202,
    )
  })
  return posted
}

/** Every route of the app, each with what shows once its data has loaded. */
export const ROUTES: [string, (page: Page) => Locator][] = [
  ["/", (page) => page.getByRole("link", { name: "AAPL" })],
  ["/watchlist", (page) => page.getByRole("link", { name: "AAPL" })],
  ["/symbols/AAPL", (page) => page.getByRole("region", { name: "מה קורה עכשיו?" }).getByText("מי אמר את זה")],
  ["/symbols/AAPL/extended", (page) => page.getByRole("table", { name: "קריאות קודמות" })],
  ["/symbols/MSFT", (page) => page.getByRole("heading", { name: "אין עדיין ניתוח למניה הזאת" })],
  ["/symbols/MSFT/extended", (page) => page.getByRole("heading", { name: "אין עדיין ניתוח למניה הזאת" })],
  ["/symbols/AAPL/story", (page) => page.getByRole("region", { name: "ההחלטה" }).getByText("BUY").first()],
  ["/agents", (page) => page.getByRole("table", { name: "סוכנים" })],
  ["/runs", (page) => page.getByRole("table", { name: "הרצות הסוכנים" })],
  ["/runs/r1", (page) => page.getByRole("list", { name: "פניות למודל" })],
  ["/track-record", (page) => page.getByRole("table", { name: "ביצועי עבר לפי סוכן" })],
  ["/usage", (page) => page.getByRole("table", { name: "שימוש במודלים" })],
  ["/no-such-page", (page) => page.getByRole("heading", { name: "הדף לא נמצא." })],
]

/** Open a route and wait until its data is on screen. */
export async function openRoute(page: Page, route: string, loaded: (page: Page) => Locator): Promise<void> {
  await page.goto(route)
  await expect(loaded(page), route).toBeVisible()
  await page.waitForLoadState("networkidle")
}
