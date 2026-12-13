const { defineConfig } = require('@playwright/test');

module.exports = defineConfig({
  testDir: './tests/mobile',
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:4173',
    viewport: { width: 390, height: 876 },
    browserName: 'chromium',
  },
  webServer: {
    command: 'python -m http.server 4173 --directory docs',
    url: 'http://127.0.0.1:4173',
    reuseExistingServer: !process.env.CI,
    timeout: 30000,
  },
});
