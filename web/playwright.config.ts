import { defineConfig, devices } from "@playwright/test";

// reuseExistingServer means a Compose stack already on 3000 gets tested instead of this worktree,
// which reports a false green. Override the port to force Playwright to start its own server.
const port = process.env.PLAYWRIGHT_PORT ?? "3000";
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  retries: 0,
  reporter: "line",
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "on",
  },
  webServer: {
    command: "npm run dev",
    url: baseURL,
    // `next dev` reads PORT; see node_modules/next/dist/docs/01-app/03-api-reference/06-cli/next.md
    env: { PORT: port },
    reuseExistingServer: true,
    timeout: 120_000,
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
