import { defineConfig } from '@playwright/test';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { BASE, PORT } from './tests/static-snapshot.mjs';

const staticUrl = `http://127.0.0.1:${PORT}${BASE}`;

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
    { name: 'desktop', testIgnore: /static\.spec\.ts/, use: { browserName: 'chromium', viewport: { width: 1440, height: 1000 } } },
    { name: 'mobile', testIgnore: /static\.spec\.ts/, use: { browserName: 'chromium', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
    // Static mode: the built viewer served under a sub-path with the exported files of the repository.
    { name: 'static-desktop', testMatch: /static\.spec\.ts/, use: { browserName: 'chromium', baseURL: staticUrl, viewport: { width: 1440, height: 1000 } } },
    { name: 'static-mobile', testMatch: /static\.spec\.ts/, use: { browserName: 'chromium', baseURL: staticUrl, viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
  ],
  webServer: [{
    command: `${process.platform === 'win32' ? 'npm.cmd' : 'npm'} start -- --port 4200`,
    url: 'http://127.0.0.1:4200',
    timeout: 120000,
    reuseExistingServer: false,
  }, {
    command: 'node tests/static-server.mjs',
    url: staticUrl,
    timeout: 180000,
    reuseExistingServer: false,
  }],
});
