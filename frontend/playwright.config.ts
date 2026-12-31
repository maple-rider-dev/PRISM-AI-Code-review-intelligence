import { defineConfig } from '@playwright/test'

/** Runs the real web app, API, worker and database with a simulated GitHub and model. */
export default defineConfig({
  testDir: 'e2e',
  // One database and one simulated user, so tests must not run at the same time.
  workers: 1,
  forbidOnly: !!process.env.CI,
  timeout: 30_000,
  use: {
    baseURL: 'http://localhost:5173',
    channel: 'chrome',
    trace: 'retain-on-failure',
  },
  webServer: [
    {
      command: 'uv run python -m tests.e2e_server',
      cwd: '../backend',
      url: 'http://127.0.0.1:8001/api/health/ready',
      timeout: 60_000,
      env: { PRISM_LOG_LEVEL: 'WARNING' },
    },
    {
      command: 'npm run dev',
      url: 'http://localhost:5173',
      env: { PRISM_API_URL: 'http://127.0.0.1:8001' },
    },
  ],
})
