import { defineConfig, devices } from '@playwright/test';

// WebKit runs last, from freshly seeded data. `E2E_SKIP_WEBKIT=1` leaves it out (scripts/e2e-webkit-docker.sh runs it in Linux).
const webkitProjects = [
  { name: 'seed-3', testMatch: /seed\.setup\.ts/, dependencies: ['firefox'] },
  { name: 'webkit', use: { ...devices['Desktop Safari'] }, testIgnore: /seed\.setup\.ts/, dependencies: ['seed-3'] },
];

export default defineConfig({
  testDir: './tests',
  timeout: 30_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: '../playwright-report' }]],
  outputDir: '../test-results',
  use: {
    baseURL: process.env['WEB_BASE'] ?? 'http://localhost:4200',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  // Each browser starts from freshly seeded data: seed-1 -> chromium -> seed-2 -> firefox -> seed-3 -> webkit.
  projects: [
    { name: 'seed-1', testMatch: /seed\.setup\.ts/ },
    { name: 'chromium', use: { ...devices['Desktop Chrome'] }, testIgnore: /seed\.setup\.ts/, dependencies: ['seed-1'] },
    { name: 'seed-2', testMatch: /seed\.setup\.ts/, dependencies: ['chromium'] },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] }, testIgnore: /seed\.setup\.ts/, dependencies: ['seed-2'] },
    ...(process.env['E2E_SKIP_WEBKIT'] === '1' ? [] : webkitProjects),
  ],
});
