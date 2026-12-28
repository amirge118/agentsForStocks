import { expect, test } from "@playwright/test"

import { overview, recommendation } from "../src/test/fixtures"
import { sidewaysOverflow, violations } from "./checks"
import { agents, API, json, mockApi, openRoute, ROUTES } from "./routes"

const WIDTHS = [
  { width: 1280, height: 800 },
  { width: 390, height: 844 },
]

for (const viewport of WIDTHS) {
  for (const [route, loaded] of ROUTES) {
    test(`${route} at ${viewport.width}px: Hebrew, right to left, accessible, no sideways scroll`, async ({ page }) => {
      await page.setViewportSize(viewport)
      // The story fades its acts in on scroll; contrast is measured on the settled page
      await page.emulateMedia({ reducedMotion: "reduce" })
      await mockApi(page)
      // Registered after mockApi, so this wins: the agents table is checked with rows in it
      await page.route(`${API}/agents`, (r) => json(r, agents))
      await openRoute(page, route, loaded)

      await expect(page.locator("html")).toHaveAttribute("dir", "rtl")
      await expect(page.locator("html")).toHaveAttribute("lang", "he")
      expect(await violations(page)).toEqual([])
      expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0)
    })
  }
}

// The route checks above use a BUY; each call has its own colours
for (const [action, signal] of [["SELL", "bearish"], ["HOLD", "neutral"]] as const) {
  test(`a ${action} call is readable wherever it shows`, async ({ page }) => {
    const rec = { ...recommendation, action, signal }
    await page.emulateMedia({ reducedMotion: "reduce" })
    await mockApi(page)
    await page.route(`${API}/symbols`, (route) =>
      json(route, overview.map((row) => (row.symbol === "AAPL" ? { ...row, recommendation: rec } : row))),
    )
    await page.route(`${API}/symbols/AAPL/recommendation`, (route) => json(route, rec))

    for (const [route, loaded] of ROUTES.filter(([route]) => route === "/" || route.startsWith("/symbols/AAPL"))) {
      await openRoute(page, route, loaded)
      await expect(page.getByText(action, { exact: true }).first()).toBeVisible()
      expect(await violations(page), route).toEqual([])
    }
  })
}

test("loading, error and empty states are accessible too", async ({ page }) => {
  await mockApi(page)
  // Registered after mockApi, so these win
  await page.route(`${API}/symbols`, () => undefined) // never answers: the skeletons stay
  await page.goto("/")
  await expect(page.getByRole("status", { name: "טוען את רשימת המעקב" })).toBeVisible()
  expect(await violations(page)).toEqual([])

  await page.route(`${API}/symbols`, (route) => json(route, { detail: "Backend unavailable" }, 502))
  await page.reload()
  await expect(page.getByText("לא הצלחנו לטעון את רשימת המעקב")).toBeVisible()
  expect(await violations(page)).toEqual([])

  await page.route(`${API}/symbols`, (route) => json(route, []))
  await page.reload()
  await expect(page.getByText("רשימת המעקב ריקה.")).toBeVisible()
  expect(await violations(page)).toEqual([])
})

test("figures keep their minus on the left, and time runs left to right", async ({ page }) => {
  await mockApi(page)
  await page.goto("/symbols/AAPL/details")
  const figure = page.getByRole("table", { name: "פירוט לפי סוכן" }).locator("bdi", { hasText: "-6.0" })
  await expect(figure).toHaveAttribute("dir", "ltr")
  await expect(page.getByRole("group", { name: /^ציון מ:/ })).toHaveCSS("direction", "ltr")
  await page.goto("/symbols/AAPL")
  await expect(page.getByTestId("price-chart")).toHaveCSS("direction", "ltr")
})

test("the first tab stop skips to the content", async ({ page }) => {
  await mockApi(page)
  await openRoute(page, "/", ROUTES[0]![1])
  await page.keyboard.press("Tab")
  await expect(page.getByRole("link", { name: "דילוג לתוכן" })).toBeFocused()
})
