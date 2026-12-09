import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { expectRealEstimates } from './helpers';

const exported = join(__dirname, '../../../analysis/reports/viewer/v1/estimates');

test('Estimación in mock mode: simulated today and tomorrow, attempt warning and history', async ({ page }, testInfo) => {
  await page.route('**/config.json', route => route.fulfill({ json: { mode: 'mock', apiBaseUrl: '/api/v1' } }));
  await page.goto('/');
  await page.getByRole('button', { name: 'Estimación', exact: true }).click();
  await expect(page.getByRole('note')).toContainText('Datos simulados');
  await expect(page.getByRole('heading', { level: 2, name: /^Hoy, 8-dic · .*\(desfase de 4 días\)/ })).toBeVisible();
  await expect(page.getByRole('heading', { level: 2, name: /^Mañana, 9-dic · .*\(desfase de 5 días\)/ })).toBeVisible();
  await expect(page.getByRole('article')).toHaveCount(4);
  await expect(page.getByRole('img', { name: /^Tmin: observaciones/ }).locator('rect.estimate-dot')).toHaveCount(2);
  await expect(page.getByText('Último intento sin emisión')).toBeVisible();
  await expect(page.getByRole('table', { name: 'Historial Tmin' }).locator('tbody tr')).toHaveCount(4);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('estimates-mock.png'), fullPage: true });
});

test('Estimación over HTTP with the real exported history: today 8-dic (k = 3) and tomorrow 9-dic (k = 4) from L = 5-dic', async ({ page }, testInfo) => {
  const requests: string[] = [];
  await page.route('**/config.json', route => route.fulfill({ json: { mode: 'http', apiBaseUrl: '/api/v1' } }));
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url());
    if (url.pathname === '/api/v1/runs') return route.fulfill({ json: { runs: [] } });
    const variable = url.searchParams.get('variable');
    if ((variable !== 'tmin' && variable !== 'tmax') || url.pathname !== '/api/v1/estimates') {
      return route.fulfill({ status: 400 });
    }
    expect(Object.fromEntries(url.searchParams)).toEqual({ stationId: '7211B', horizonDays: '1', variable });
    requests.push(`${url.pathname}:${variable}`);
    return route.fulfill({ contentType: 'application/json', body: readFileSync(join(exported, variable, 'history.json')) });
  });
  await page.goto('/');
  await expect(page.getByText('No hay ejecuciones disponibles')).toBeVisible();
  const tab = page.getByRole('button', { name: 'Estimación', exact: true });
  await tab.click();
  await expect(tab).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('note')).toContainText('Modo HTTP');
  await expectRealEstimates(page);
  expect(requests.sort()).toEqual(['/api/v1/estimates:tmax', '/api/v1/estimates:tmin']);
  for (const name of ['Tmin', 'Tmax']) {
    const scrollRegion = page.getByRole('region', { name: `Historial ${name}` });
    expect(await scrollRegion.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('estimates-http.png'), fullPage: true });

  await page.getByRole('button', { name: 'Predicciones', exact: true }).click();
  await expect(page.getByText('No hay ejecuciones disponibles')).toBeVisible();
  await expect(tab).not.toHaveAttribute('aria-current', 'page');
});
