import { expect, test } from "@playwright/test"

// Guard (T-10): the e2e server must never reach a real backend. Browser-side mocks do not
// cover the server-side proxy, so this uses the raw request client (no page.route) and
// expects the pinned unroutable BACKEND_URL to answer 502 instead of data.
test.describe("e2e never reaches the production API", () => {
  for (const path of ["watchlist", "health"]) {
    test(`proxy /api/backend/${path} hits the unreachable backend`, async ({ request }) => {
      const response = await request.get(`/api/backend/${path}`)
      expect(response.status(), "proxy must fail with 502, never return backend data").toBe(502)
      expect(await response.json()).toEqual({ detail: "Backend unavailable" })
    })
  }
})
