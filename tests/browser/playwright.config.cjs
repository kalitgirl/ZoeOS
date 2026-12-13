const path = require('node:path');
const {defineConfig} = require('playwright/test');

// Optional installed Chromium/Chrome binary; never apply to WebKit.
const chromiumLaunch = process.env.ZOEOS_BROWSER_EXECUTABLE
  ? {launchOptions: {executablePath: process.env.ZOEOS_BROWSER_EXECUTABLE}}
  : {};

module.exports = defineConfig({
  testDir: __dirname,
  testMatch: 'painted-room.spec.cjs',
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: 0,
  timeout: 60_000,
  expect: {timeout: 15_000},
  outputDir: path.join(__dirname, 'artifacts/results'),
  reporter: [
    ['list'],
    ['html', {outputFolder: path.join(__dirname, 'artifacts/report'), open: 'never'}],
    ['json', {outputFile: path.join(__dirname, 'artifacts/results.json')}],
  ],
  use: {
    baseURL: 'http://127.0.0.1:8876',
    reducedMotion: 'no-preference',
    serviceWorkers: 'block',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'on',
  },
  projects: [
    {name: 'desktop-chromium', use: {browserName: 'chromium', ...chromiumLaunch, viewport: {width: 1440, height: 1000}}},
    {name: 'phone-chromium', use: {browserName: 'chromium', ...chromiumLaunch, viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true}},
    {name: 'phone-webkit', use: {browserName: 'webkit', viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true}},
  ],
  webServer: {
    command: 'python tests/browser/serve.py',
    cwd: path.resolve(__dirname, '../..'),
    url: 'http://127.0.0.1:8876/api/health',
    reuseExistingServer: false,
    timeout: 30_000,
    stdout: 'ignore',
    stderr: 'pipe',
    gracefulShutdown: {signal: 'SIGTERM', timeout: 5000},
  },
});
