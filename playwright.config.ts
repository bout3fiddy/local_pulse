import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/visual",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: "html",
  use: {
    baseURL: "http://localhost:8000",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "desktop-1920",
      use: { viewport: { width: 1920, height: 1080 } },
    },
    {
      name: "desktop-1440",
      use: { viewport: { width: 1440, height: 900 } },
    },
    {
      name: "tablet-landscape",
      use: { viewport: { width: 1024, height: 768 } },
    },
    {
      name: "tablet-portrait",
      use: { viewport: { width: 768, height: 1024 } },
    },
    {
      name: "mobile-portrait",
      use: { viewport: { width: 375, height: 667 } },
    },
    {
      name: "mobile-landscape",
      use: { viewport: { width: 667, height: 375 } },
    },
    {
      name: "ultrawide",
      use: { viewport: { width: 3440, height: 1440 } },
    },
  ],
  webServer: {
    command:
      "cd apps/frontend && uv run python -m uvicorn main:app --host 0.0.0.0 --port 8000",
    url: "http://localhost:8000/health",
    reuseExistingServer: !process.env.CI,
    timeout: 120 * 1000,
  },
});
