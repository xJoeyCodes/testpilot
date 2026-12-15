import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 150_000,
  expect: { timeout: 12_000 },
  workers: 1,
  use: {
    baseURL: process.env.TESTPILOT_FRONTEND_URL ?? "http://localhost:3000",
    launchOptions: { executablePath: process.env.TESTPILOT_CHROME },
  },
});
