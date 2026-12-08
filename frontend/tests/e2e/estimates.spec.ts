import { expect, test } from '@playwright/test';
import fixture from '../../../docs/viewer/demo.json';

test('Estimación uses both variables over HTTP, independently of experiment results', async ({ page }, testInfo) => {
  const requests: string[] = [];
  await page.route('**/config.json', route => route.fulfill({ json: { mode: 'http', apiBaseUrl: '/api/v1' } }));
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url());
    if (url.pathname === '/api/v1/runs') return route.fulfill({ json: { runs: [] } });
    const variable = url.searchParams.get('variable');
    if ((variable !== 'tmin' && variable !== 'tmax') ||
      !['/api/v1/estimates/latest', '/api/v1/estimates'].includes(url.pathname)) {
      return route.fulfill({ status: 400 });
    }
    expect(Object.fromEntries(url.searchParams)).toEqual({ stationId: '7211B', horizonDays: '1', variable });
    requests.push(`${url.pathname}:${variable}`);
    return route.fulfill({ json: url.pathname.endsWith('/latest') ?
      fixture.estimates.latest[variable] : fixture.estimates.history[variable] });
  });
  await page.goto('/');
  await expect(page.getByText('No hay ejecuciones disponibles')).toBeVisible();
  const tab = page.getByRole('button', { name: 'Estimación', exact: true });
  await tab.click();
  await expect(tab).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('note')).toContainText('Modo HTTP');
  await expect(page.getByText('Datos simulados', { exact: false })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: /Estimación para el 2026-12-06.*hacia el 2026-12-10/ })).toBeVisible();
  for (const name of ['Tmin', 'Tmax']) {
    const card = page.getByRole('article', { name, exact: true });
    await expect(card).toContainText('error típico (MAE del test)');
    const chart = card.getByRole('img', { name: /observaciones y estimación Ridge-M1/ });
    await expect(chart).toBeVisible();
    await expect(chart.locator('circle.observed-dot')).toHaveCount(7);
    await expect(chart.locator('rect.estimate-dot')).toHaveCount(1);
    const history = page.getByRole('table', { name: `Historial ${name}` });
    await expect(history).toContainText('Pendiente de publicación');
    await expect(history).toContainText('Error absoluto');
    const scrollRegion = page.getByRole('region', { name: `Historial ${name}` });
    expect(await scrollRegion.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
  }
  await expect(page.getByText('Último intento sin emisión')).toBeVisible();
  expect(requests.sort()).toEqual([
    '/api/v1/estimates/latest:tmax', '/api/v1/estimates/latest:tmin',
    '/api/v1/estimates:tmax', '/api/v1/estimates:tmin',
  ]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('estimates.png'), fullPage: true });

  await page.getByRole('button', { name: 'Predicciones', exact: true }).click();
  await expect(page.getByText('No hay ejecuciones disponibles')).toBeVisible();
  await expect(tab).not.toHaveAttribute('aria-current', 'page');
});
