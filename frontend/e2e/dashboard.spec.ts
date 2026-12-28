import { expect, test, type Page } from "@playwright/test"

import { overview } from "../src/test/fixtures"
import { API, json, mockApi, openRoute, ROUTES } from "./routes"

test("watchlist links through to the recommendation detail", async ({ page }) => {
  await mockApi(page)
  await page.goto("/")

  await expect(page.getByRole("link", { name: "AAPL" })).toBeVisible()
  await expect(page.getByText("עוד לא נותח")).toBeVisible()

  await page.getByRole("link", { name: "AAPL" }).click()
  await expect(page).toHaveURL(/\/symbols\/AAPL$/)
  await page.getByRole("link", { name: "פרטי הסוכנים" }).click()
  await expect(page).toHaveURL(/\/symbols\/AAPL\/details$/)
  await expect(page.getByText("Wide moat and accelerating services growth")).toBeVisible()
  await expect(page.getByRole("table", { name: "פירוט לפי סוכן" })).toBeVisible()
  await expect(page.getByRole("table", { name: "הרצות הסוכנים" })).toContainText("provider down")
})

test("the agents' details show the verdict, the charts and one panel per analyst", async ({ page }) => {
  await mockApi(page)
  await page.goto("/symbols/AAPL/details")

  await expect(page.getByRole("img", { name: "קריאה: קנייה (BUY)" })).toBeVisible()
  await expect(page.getByRole("meter", { name: "ציון משוקלל" })).toHaveAttribute("aria-valuenow", "42.5")
  await expect(page.getByRole("img", { name: "חיובי: 1, ניטרלי: 0, שלילי: 1" })).toBeVisible()
  await expect(page.getByRole("group", { name: /^תרומות: יתרון תחרותי \+12\.0, סיכונים -6\.0/ })).toBeVisible()
  await expect(page.getByRole("article", { name: "ניתוח: הערכת שווי" })).toContainText("+12.00%")
  await expect(page.getByRole("group", { name: /^ציון מ: -20\.0/ })).toBeVisible()
})

test("hovering a score contribution highlights its row without an outline", async ({ page }) => {
  await mockApi(page)
  await page.goto("/symbols/AAPL/details")
  const chart = page.getByRole("group", { name: /^תרומות/ })
  await chart.locator(".recharts-surface").hover()

  // recharts' own default is a light grey stroke, which is not one of our tokens
  await expect(chart.locator(".recharts-tooltip-cursor")).toHaveAttribute("stroke", "none")
})

test("the stock page's price chart keeps its range in the address", async ({ page }) => {
  await mockApi(page)
  await page.goto("/symbols/AAPL")
  await expect(page.getByTestId("price-chart").locator("canvas").first()).toBeVisible()
  await expect(page.getByText("$235.00")).toBeVisible()

  await page.getByRole("button", { name: "שנה", exact: true }).click()
  await expect(page).toHaveURL(/\/symbols\/AAPL\?range=1Y$/)
  await expect(page.getByRole("button", { name: "שנה", exact: true })).toHaveAttribute("aria-pressed", "true")
})

test("symbol without a recommendation explains what to do", async ({ page }) => {
  await mockApi(page)
  await page.goto("/symbols/msft")
  await expect(page.getByRole("heading", { name: "אין עדיין ניתוח למניה הזאת" })).toBeVisible()
  await expect(page.getByRole("button", { name: "הרצת ניתוח" })).toBeVisible()
})

test("starting an analysis confirms with a toast", async ({ page }) => {
  const posted = await mockApi(page)
  await page.goto("/")
  // The button is server-rendered: wait for client data (proves React hydrated) before clicking
  await expect(page.getByRole("link", { name: "AAPL" })).toBeVisible()
  await page.getByRole("button", { name: "הרצת ניתוח" }).click()

  // Radix also copies toast text into an aria-live announcer, so scope to the visible toast list
  const notifications = page.getByRole("region", { name: /התראות/ })
  await expect(notifications.getByText("הניתוח התחיל")).toBeVisible()
  expect(JSON.parse(posted[0] ?? "{}")).toEqual({ symbols: null, agents: null, force: false })
})

test("dashboard requires the password", async ({ browser, baseURL }) => {
  const anonymous = await browser.newContext({ httpCredentials: undefined })
  const resp = await anonymous.request.get(`${baseURL}/`)
  expect(resp.status()).toBe(401)
  expect(resp.headers()["www-authenticate"]).toContain("Basic")
  const proxied = await anonymous.request.get(`${baseURL}/api/backend/symbols`)
  expect(proxied.status()).toBe(401)  // the backend proxy is protected too
  await anonymous.close()
})

test("token usage page and a run's prompts", async ({ page }) => {
  await mockApi(page)
  await page.goto("/runs")
  await page.getByRole("link", { name: "1,850 / 96" }).click()
  await expect(page).toHaveURL(/\/runs\/r1$/)
  const calls = page.getByRole("list", { name: "פניות למודל" })
  await expect(calls).toContainText("claude-haiku-4-5")
  await calls.getByText("הוראות המערכת").click()
  await expect(calls.getByText(/five years of financial statements/)).toBeVisible()

  await page.getByRole("link", { name: "טוקנים ועלות" }).click()
  await expect(page.getByRole("table", { name: "שימוש במודלים" })).toContainText("19,800")
  await expect(page.getByLabel("סיכומים")).toContainText("$0.0288")
  const providers = page.getByRole("list", { name: "ספקי המודלים" })
  await expect(providers.getByRole("listitem", { name: "gemini" })).toContainText("מקום 1 בשרשרת")
})

/** A watchlist that remembers adds, moves and removes; returns the calls it saw. */
async function mockWatchlist(page: Page): Promise<string[]> {
  let list = overview.map((o) => o.symbol)
  const calls: string[] = []
  // Registered after mockApi, so these win for /symbols and /watchlist
  await page.route(`${API}/symbols`, (route) => json(route, list.map((symbol) => ({ symbol, recommendation: null }))))
  await page.route(`${API}/watchlist**`, async (route) => {
    const request = route.request()
    calls.push(`${request.method()} ${new URL(request.url()).pathname}`)
    expect(request.headers()["content-type"]).toBe("application/json")
    if (request.method() === "POST") {
      const { symbol } = request.postDataJSON() as { symbol: string }
      list = [...list, symbol]
      return json(route, { symbol, position: list.length - 1, added_at: "2026-10-27T00:00:00Z" }, 201)
    }
    if (request.method() === "PUT") {
      list = (request.postDataJSON() as { symbols: string[] }).symbols
      return json(route, list.map((symbol, position) => ({ symbol, position, added_at: "2026-10-27T00:00:00Z" })))
    }
    list = list.filter((s) => !request.url().endsWith(`/${s}`))
    return route.fulfill({ status: 204 })
  })
  return calls
}

test("adding, reordering and removing watchlist symbols", async ({ page }) => {
  await mockApi(page)
  const calls = await mockWatchlist(page)
  await page.goto("/")

  await page.getByLabel("סימול המניה").fill("nvda")
  await page.getByRole("button", { name: "הוספה", exact: true }).click()
  await expect(page.getByText("המניה NVDA נוספה", { exact: true })).toBeVisible()
  await expect(page.getByRole("link", { name: "NVDA" })).toBeVisible()

  await page.getByRole("button", { name: "העברת NVDA למעלה" }).click()
  await expect(page.locator("tbody tr").nth(1)).toContainText("NVDA")

  await page.getByRole("button", { name: "הסרה של AAPL" }).click()
  await page.getByRole("row", { name: /AAPL/ }).getByRole("button", { name: "הסרה של AAPL" }).click()
  await expect(page.getByRole("link", { name: "AAPL" })).toHaveCount(0)
  expect(calls).toEqual(["POST /api/backend/watchlist", "PUT /api/backend/watchlist/order", "DELETE /api/backend/watchlist/AAPL"])
})

test("the analysis reads as a story that ends on the verdict", async ({ page }) => {
  await mockApi(page)
  await page.goto("/symbols/AAPL")
  await page.getByRole("link", { name: "קריאה כסיפור" }).click()

  await expect(page).toHaveURL(/\/symbols\/AAPL\/story$/)
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("קנייה, מכירה או החזקה של AAPL?")
  await expect(page.getByRole("region", { name: /סוכן \d מתוך 5/ })).toHaveCount(5)
  const verdict = page.getByRole("region", { name: "ההחלטה" })
  await verdict.scrollIntoViewIfNeeded()
  await expect(verdict).toContainText("קנייה BUY")
  await expect(verdict).toContainText("+42.5")
})

test("track record page and a symbol's past calls", async ({ page }) => {
  await mockApi(page)
  await page.goto("/")
  // Track record is a tab of the Agents section
  await page.getByRole("navigation", { name: "ראשי" }).getByRole("link", { name: "סוכנים", exact: true }).click()
  await expect(page).toHaveURL(/\/agents$/)
  const tabs = page.getByRole("navigation", { name: "סוכנים" })
  await tabs.getByRole("link", { name: "ביצועי עבר" }).click()
  await expect(page).toHaveURL(/\/track-record$/)
  await expect(tabs.getByRole("link", { name: "ביצועי עבר" })).toHaveAttribute("aria-current", "page")
  const table = page.getByRole("table", { name: "ביצועי עבר לפי סוכן" })
  await expect(table).toContainText("הקריאה הסופית")
  await expect(table).toContainText("+1.23%")
  await expect(page.getByRole("table", { name: "דיוק לפי רמת ביטחון" })).toBeVisible()

  await page.goto("/symbols/AAPL/details")
  const calls = page.getByRole("table", { name: "קריאות קודמות" })
  await expect(calls).toContainText("30.09.2026")
  await expect(calls).toContainText("לא נספרה")
  await expect(calls).toContainText("טעינו")
  await expect(page.getByText(/צדקנו ב-1 מתוך 2 קריאות בלתי תלויות \(3 שורות יומיות\)/)).toBeVisible()
})

test("on a phone, each row's actions are in one menu", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await mockApi(page)
  const calls = await mockWatchlist(page)
  await page.goto("/")

  await expect(page.getByRole("button", { name: "העברת MSFT למעלה" })).toBeHidden()
  await page.getByRole("button", { name: "פעולות עבור MSFT" }).click()
  await page.getByRole("menuitem", { name: "למעלה" }).click()
  await expect(page.locator("tbody tr").first()).toContainText("MSFT")
  expect(calls).toEqual(["PUT /api/backend/watchlist/order"])
})

test("a row can be dragged into place with the keyboard", async ({ page }) => {
  await mockApi(page)
  const calls = await mockWatchlist(page)
  await page.goto("/")

  const handle = page.getByRole("button", { name: "שינוי המיקום של AAPL" })
  const announced = page.locator('[id^="DndLiveRegion"]')
  await handle.focus()
  // Each key waits for the drag to take it (the handle is pressed, then the screen reader hears the move)
  await page.keyboard.press("Space")
  await expect(handle).toHaveAttribute("aria-pressed", "true")
  // The rows are measured once this is announced; an arrow before that is lost
  await expect(announced).toContainText("המניה AAPL נמצאת עכשיו במקום 1 מתוך 2.")
  await page.keyboard.press("ArrowDown")
  await expect(announced).toContainText("המניה AAPL נמצאת עכשיו במקום 2 מתוך 2.")
  await page.keyboard.press("Space")
  await expect(page.locator("tbody tr").first()).toContainText("MSFT")
  expect(calls).toEqual(["PUT /api/backend/watchlist/order"])
})

test("the story keeps a running score beside the act being read", async ({ page }) => {
  await mockApi(page)
  await page.goto("/symbols/AAPL/story")
  const total = page.getByRole("complementary", { name: "ציון מצטבר" }).locator("[aria-live]")

  await page.getByRole("region", { name: /^סיכונים,/ }).evaluate((el) => el.scrollIntoView({ block: "center" }))
  await expect(total).toHaveText("-6.0")

  await page.getByRole("region", { name: "ההחלטה" }).evaluate((el) => el.scrollIntoView({ block: "center" }))
  await expect(total).toHaveText("+6.0")
})

test("no route asks for the portfolio", async ({ page }) => {
  const requested: string[] = []
  page.on("request", (request) => requested.push(new URL(request.url()).pathname))
  await mockApi(page)

  for (const [route, loaded] of ROUTES) {
    await openRoute(page, route, loaded)
    expect(requested.filter((path) => path.includes("portfolio")), route).toEqual([])
  }
  expect(requested).toContain("/api/backend/symbols") // the recorder sees the API calls
})

test("the watchlist is the home page", async ({ page }) => {
  await mockApi(page)
  await page.goto("/")
  await expect(page.getByRole("link", { name: "המניות שלי" })).toHaveAttribute("aria-current", "page")
  await expect(page.getByRole("link", { name: "AAPL" })).toBeVisible()
  await expect(page.getByRole("button", { name: "הרצת ניתוח" })).toBeVisible()
})

test("an old watchlist link lands on the home page", async ({ page }) => {
  await mockApi(page)
  await page.goto("/watchlist")
  await expect(page).toHaveURL(/:\d+\/$/)
  await expect(page.getByRole("link", { name: "AAPL" })).toBeVisible()
})

test("the stock page lists what was filed since the annual report, on a phone too", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await mockApi(page)
  await page.goto("/symbols/AAPL")

  const facts = page.getByRole("list", { name: "עובדות חדשות" })
  await expect(facts.getByRole("listitem")).toHaveCount(5)
  await facts.getByText("ציטוט מהדוח").first().click()
  await expect(facts.getByText("words of the filing 1")).toBeVisible()
  await page.getByRole("button", { name: "להציג את כולן (6)" }).click()
  await expect(facts.getByRole("listitem")).toHaveCount(6)
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)
})

test("the home page says when the watchlist can't load, and when it is empty", async ({ page }) => {
  await mockApi(page)
  // Registered after mockApi, so these win for /symbols
  await page.route(`${API}/symbols`, (route) => json(route, { detail: "Backend unavailable" }, 502))
  await page.goto("/")
  await expect(page.getByText("לא הצלחנו לטעון את רשימת המעקב: Backend unavailable")).toBeVisible()

  await page.route(`${API}/symbols`, (route) => json(route, []))
  await page.reload()
  await expect(page.getByText("רשימת המעקב ריקה.")).toBeVisible()
  await expect(page.getByLabel("סימול המניה")).toBeVisible()
})
