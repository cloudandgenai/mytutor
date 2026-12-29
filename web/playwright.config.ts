import { defineConfig, devices } from '@playwright/test';

// The real server with an empty, temporary database.
const env = { PYTHONUTF8: '1', MYTUTOR__SERVER__PORT: '8123', MYTUTOR__SERVER__OPEN_BROWSER: 'false', MYTUTOR__PATHS__BOOKS: 'web/test-results/books', MYTUTOR__PATHS__DATABASE: `web/test-results/e2e-${Date.now()}.db` };

export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  workers: 2,
  expect: { timeout: 8_000 },
  use: { actionTimeout: 8_000, navigationTimeout: 15_000, baseURL: 'http://localhost:8123', channel: 'chrome' } /* the installed browser */,
  webServer: { command: '.venv\\Scripts\\python -m mytutor.main', cwd: '..', env, url: 'http://localhost:8123/api/status', timeout: 60_000 },
  projects: [
    { name: 'laptop', use: { ...devices['Desktop Chrome'], viewport: { width: 1366, height: 768 } }, testIgnore: /speech/ },
    { name: 'phone', use: { ...devices['Pixel 7'] }, testIgnore: /speech/ },
    { name: 'speech', use: { ...devices['Desktop Chrome'] }, testMatch: /speech/ },
  ],
});
