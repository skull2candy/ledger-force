import { defineConfig, devices } from "@playwright/test";

const useSystemChrome =
  process.env.PLAYWRIGHT_USE_SYSTEM_CHROME === "1" ||
  (process.platform === "win32" && !process.env.CI);

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  retries: process.env.CI ? 2 : 0,
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "on-first-retry",
  },
  webServer: process.env.E2E_SKIP_WEBSERVER
    ? undefined
    : {
        command: "npm --workspace=@ledgerforge/web run dev -- -p 3000",
        url: "http://localhost:3000/login",
        reuseExistingServer: true,
        timeout: 90_000,
      },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        ...(useSystemChrome ? { channel: "chrome" } : {}),
      },
    },
  ],
});
