const base = require('./playwright.config.cjs');

module.exports = {
  ...base,
  testMatch: 'chat-attachments.spec.cjs',
  use: {
    ...base.use,
    video: 'off',
    ...(process.env.ZOEOS_BROWSER_EXECUTABLE
      ? {launchOptions: {executablePath: process.env.ZOEOS_BROWSER_EXECUTABLE}}
      : {}),
  },
  projects: [
    {name: 'attachments-desktop', use: {browserName: 'chromium', viewport: {width: 1440, height: 1000}}},
    {name: 'attachments-phone', use: {browserName: 'chromium', viewport: {width: 320, height: 640}, isMobile: true, hasTouch: true}},
  ],
};
