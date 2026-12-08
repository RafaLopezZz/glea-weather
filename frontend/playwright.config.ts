import { defineConfig } from '@playwright/test';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export default defineConfig({
  testDir: './tests/e2e',
  outputDir: join(tmpdir(), 'glea-weather-viewer-e2e'),
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:4200',
    launchOptions: process.env['PLAYWRIGHT_CHROMIUM_EXECUTABLE'] ? {
      executablePath: process.env['PLAYWRIGHT_CHROMIUM_EXECUTABLE'],
    } : {},
  },
  projects: [
    { name: 'desktop', use: { browserName: 'chromium', viewport: { width: 1440, height: 1000 } } },
    { name: 'mobile', use: { browserName: 'chromium', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
  ],
  webServer: {
    command: `${process.platform === 'win32' ? 'npm.cmd' : 'npm'} start -- --port 4200`,
    url: 'http://127.0.0.1:4200',
    timeout: 120000,
    reuseExistingServer: false,
  },
});
