import { defineConfig, devices } from '@playwright/test'

// Requires the backend on :8000 (freshly seeded) and the frontend on :5173.
// Set PW_CHROME_PATH to use an installed Chrome instead of `npx playwright install chromium`.
const executablePath = process.env.PW_CHROME_PATH

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: process.env.PW_BASE_URL ?? 'http://localhost:5173',
    launchOptions: executablePath ? { executablePath, args: ['--no-sandbox'] } : {},
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1366, height: 860 } } },
    { name: 'mobile', use: { ...devices['Pixel 7'] } },
  ],
})
