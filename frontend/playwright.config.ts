import { defineConfig, devices } from "@playwright/test";

const url = process.env.CUSTODIAN_TEST_URL ?? "http://127.0.0.1:3000";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  timeout: 60000,
  expect: { timeout: 15000 },
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: url,
    channel: process.env.CUSTODIAN_TEST_BROWSER || undefined,
    acceptDownloads: true,
    trace: "retain-on-failure",
  },
  webServer: process.env.CUSTODIAN_TEST_URL
    ? undefined
    : {
        command: "npm run dev -- --hostname 127.0.0.1",
        url,
        reuseExistingServer: !process.env.CI,
        timeout: 120000,
      },
});
