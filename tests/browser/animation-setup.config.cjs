const path = require('node:path');
const base = require('./playwright.config.cjs');

const artifacts = process.env.ZOEOS_SETUP_ARTIFACTS || path.join(__dirname, 'artifacts', 'animation-setup');

module.exports = {
  ...base,
  testMatch: 'animation-setup.spec.cjs',
  outputDir: path.join(artifacts, 'results'),
  reporter: [
    ['list'],
    ['html', {outputFolder: path.join(artifacts, 'report'), open: 'never'}],
    ['json', {outputFile: path.join(artifacts, 'results.json')}],
  ],
  use: {
    ...base.use,
    video: 'off',
    ...(process.env.ZOEOS_BROWSER_EXECUTABLE
      ? {launchOptions: {executablePath: process.env.ZOEOS_BROWSER_EXECUTABLE}}
      : {}),
  },
  projects: [
    {name: 'animation-setup-desktop', use: {browserName: 'chromium', viewport: {width: 1440, height: 1000}}},
    {name: 'animation-setup-phone', use: {browserName: 'chromium', viewport: {width: 320, height: 640}, isMobile: true, hasTouch: true}},
  ],
};
