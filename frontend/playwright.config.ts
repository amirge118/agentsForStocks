import { defineConfig, devices } from "@playwright/test"

const PORT = 3100
// Test-only credentials for the dashboard's Basic auth (production build requires one)
export const E2E_USER = "e2e"
export const E2E_PASSWORD = "e2e-password"
// Port 9 (discard) is never served: any server-side proxy call fails fast with a 502
// instead of reaching a real backend (frontend/.env.local points at production)
export const E2E_BACKEND_URL = "http://127.0.0.1:9"

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: "retain-on-failure",
    httpCredentials: { username: E2E_USER, password: E2E_PASSWORD },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  // Runs the same standalone server the Docker image ships, bound to 0.0.0.0 like the
  // container; browser calls to the /api/backend proxy are mocked per test
  webServer: {
    command: `npm run build && HOSTNAME=0.0.0.0 PORT=${PORT} npm start`,
    url: `http://localhost:${PORT}`,
    // Never attach to an unrelated server on 3100 (it could proxy to a real backend);
    // opt in explicitly with E2E_REUSE_SERVER=1 for a server this config started
    reuseExistingServer: process.env.E2E_REUSE_SERVER === "1" && !process.env.CI,
    timeout: 180_000,
    env: {
      NEXT_TELEMETRY_DISABLED: "1",
      // Process env wins over .env.local, so a developer's real backend settings never leak in
      BACKEND_URL: E2E_BACKEND_URL,
      BACKEND_API_KEY: "",
      DASHBOARD_USER: E2E_USER,
      DASHBOARD_PASSWORD: E2E_PASSWORD,
    },
  },
})
