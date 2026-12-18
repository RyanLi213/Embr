import { defineConfig, devices } from "@playwright/test";

const WEB_URL = "http://localhost:3000";
const API_URL = "http://localhost:8000";

/**
 * End-to-end tests: a real browser loads the real web app, which calls the
 * real API, which talks to the real database. The database must already be
 * running (`pnpm db:up`); Playwright starts the API and the web app itself.
 */
export default defineConfig({
  testDir: "./e2e",
  // Gets a Clerk testing token once, so the sign-in test can sign in
  globalSetup: "./e2e/global-setup.ts",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,

  // locally the dev server compiles the pages while tests run, very slow when several tests start at once, give each test more time
  // CI keeps normal limits, its pages are built before tests are run
  timeout: process.env.CI ? 30_000: 90_000,
  expect: { timeout: process.env.CI ? 5_000: 15_000},

  // In CI, also write an HTML report; ci.yml saves it when a test fails
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: WEB_URL,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "uv run uvicorn embr_api.main:app --port 8000",
      cwd: "../api",
      env: {
        // Ask Embr's AI is played by canned replies, so tests never make paid calls
        EMBR_AI_MODE: "fake",
        // Repeated runs on a laptop share one database, so the daily limit must never be hit
        EMBR_DAILY_QUESTION_LIMIT: "1000",
        // Tracing off, even if apps/api/.env has Langfuse's keys
        EMBR_LANGFUSE_PROJECT_ID: "",
      },
      // Ready to test once it runs (the database is started before the tests)
      url: `${API_URL}/v1/health/live`,
      // Never reuse an API that's already running: it would use the real AI. On a laptop,
      // stop the API before running these tests (Playwright says so if it's running)
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      // CI tests a production build, so every page is built before the tests
      // start; locally the dev server builds each page on its first visit
      command: process.env.CI ? "pnpm build && pnpm start" : "pnpm dev",
      // Make crashes in the CI log point to our source files, not built ones
      env: process.env.CI ? { NODE_OPTIONS: "--enable-source-maps" } : undefined,
      url: WEB_URL,
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
  ],
});
