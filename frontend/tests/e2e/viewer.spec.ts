import { test, expect, Page } from '@playwright/test';
import { createServer, Server } from 'node:http';
import fixture from '../../../docs/viewer/demo.json';

let server: Server;
let baseUrl: string;
let scenario: 'ready' | 'error' | 'empty' | 'no-predictions' | 'slow' | 'reference-missing' = 'ready';
let requests: { method: string | undefined; path: string; query: Record<string, string> }[] = [];

test.beforeAll(async () => {
  server = createServer((request, response) => {
    const url = new URL(request.url ?? '/', 'http://127.0.0.1');
    requests.push({ method: request.method, path: url.pathname, query: Object.fromEntries(url.searchParams) });
    response.setHeader('Access-Control-Allow-Origin', '*');
    response.setHeader('Content-Type', 'application/json');
    const variable = url.searchParams.get('variable');
    const split = url.searchParams.get('split');
    if (scenario === 'error') { response.writeHead(503); response.end('{"title":"Unavailable"}'); return; }
    let payload: unknown;
    if (url.pathname === '/api/v1/runs') payload = scenario === 'empty' ? { runs: [] } : fixture.runs;
    else if (url.pathname === '/api/v1/runs/demo-2025-01/predictions') {
      const prediction = structuredClone(fixture.predictions.find(p => p.context.variable === variable && p.context.split === split));
      if (scenario === 'reference-missing' && prediction) {
        for (const point of prediction.points) point.predictions[0].predictedC = null;
      }
      payload = scenario === 'no-predictions' ? { ...prediction, points: [] } : prediction;
    } else if (url.pathname === '/api/v1/runs/demo-2025-01/evaluation') {
      const evaluation = structuredClone(fixture.evaluations.find(e => e.context.variable === variable && e.context.split === split));
      if (scenario === 'reference-missing' && evaluation) {
        evaluation.models[0] = { model: 'M0', available: false, n: 0, maeC: null, rmseC: null };
        evaluation.comparisons[0] = {
          model: 'M1', referenceModel: 'M0', available: false, n: 0,
          modelMaeC: null, referenceMaeC: null, deltaMaeC: null, reason: 'reference_unavailable',
        };
      }
      payload = evaluation;
    } else { response.writeHead(404); response.end('{}'); return; }
    if (scenario === 'slow') setTimeout(() => response.end(JSON.stringify(payload)), 700);
    else response.end(JSON.stringify(payload));
  });
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  if (!address || typeof address === 'string') throw new Error('Mock server did not start');
  baseUrl = `http://127.0.0.1:${address.port}/api/v1`;
});
test.afterAll(async () => { await new Promise<void>((resolve, reject) => server.close(error => error ? reject(error) : resolve())); });
test.beforeEach(() => { scenario = 'ready'; requests = []; });

async function useHttp(page: Page) {
  await page.route('**/config.json', route => route.fulfill({ json: { mode: 'http', apiBaseUrl: baseUrl } }));
  await page.goto('/');
}
async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
}

test('demo: chart, filters, daily detail, missing observation, full evaluation and zero delta', async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/');
  await expect(page.getByRole('note')).toHaveText('Datos simulados · No es un pronóstico en directo');
  await expect(page.getByRole('img')).toBeVisible();
  await expect(page.getByRole('row')).toHaveCount(15);
  await expect(page.getByLabel('Ejecución', { exact: true })).toContainText('Experimento de demostración');
  await noOverflow(page);
  await page.screenshot({ path: testInfo.outputPath('predictions.png'), fullPage: true });
  await page.getByRole('button', { name: '2025-01-13' }).click();
  await expect(page.getByLabel('Detalle del día')).toContainText('Sin observación');
  await page.getByLabel('Modelo', { exact: true }).selectOption('M1');
  await expect(page.getByRole('columnheader', { name: 'M0 (°C)', exact: true })).toHaveCount(0);
  await page.getByLabel('Desde', { exact: true }).fill('2025-01-03');
  await page.getByLabel('Desde', { exact: true }).dispatchEvent('change');
  await page.getByLabel('Hasta', { exact: true }).fill('2025-01-06');
  await page.getByLabel('Hasta', { exact: true }).dispatchEvent('change');
  await expect(page.getByRole('row')).toHaveCount(5);
  await page.getByRole('button', { name: 'Evaluación', exact: true }).click();
  await expect(page.getByRole('heading', { name: '2025-01-01 → 2025-01-14' })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Modelo no disponible', exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('evaluation.png'), fullPage: true });
  await page.getByLabel('Variable', { exact: true }).selectOption('tmin');
  await expect(page.getByRole('row').filter({ hasText: 'M2 vs. M1' })).toContainText('0,00 °C');
  await expect(page.getByRole('row').filter({ hasText: 'M2 vs. M1' })).toContainText('12');
  await page.getByLabel('Partición', { exact: true }).selectOption('validation');
  await expect(page.getByRole('heading', { name: '2024-12-01 → 2024-12-14' })).toBeVisible();
  await noOverflow(page);
  expect(errors).toEqual([]);
});

test('HTTP adapter consumes a real local mock server using all contracted routes and query parameters', async ({ page }) => {
  await useHttp(page);
  await expect(page.getByRole('row')).toHaveCount(15);
  expect(requests.map(r => r.path).sort()).toEqual([
    '/api/v1/runs', '/api/v1/runs/demo-2025-01/evaluation', '/api/v1/runs/demo-2025-01/predictions',
  ]);
  for (const request of requests) {
    expect(request.method).toBe('GET');
    expect(request.query).toEqual({ stationId: '7211B', horizonDays: '1', split: 'test', variable: 'tmax' });
  }
  await expect(page.getByRole('note')).toContainText('Modo HTTP');
  await page.getByLabel('Variable', { exact: true }).selectOption('tmin');
  await expect(page.getByRole('row')).toHaveCount(15);
  expect(requests.slice(-3).every(r => r.query['variable'] === 'tmin')).toBe(true);
});

test('loading and error never show demo fallback; retry recovers', async ({ page }) => {
  scenario = 'slow';
  await useHttp(page);
  await expect(page.getByRole('status')).toContainText('Cargando experimento');
  await expect(page.getByRole('row')).toHaveCount(15);
  scenario = 'error';
  await page.getByLabel('Variable', { exact: true }).selectOption('tmin');
  await expect(page.getByRole('alert')).toContainText('No se pudieron cargar');
  await expect(page.getByRole('table')).toHaveCount(0);
  scenario = 'ready';
  await page.getByRole('button', { name: 'Reintentar' }).click();
  await expect(page.getByRole('table')).toBeVisible();
});

test('empty runs and empty predictions are explicit states', async ({ page }) => {
  scenario = 'empty';
  await useHttp(page);
  await expect(page.getByRole('status')).toContainText('No hay ejecuciones disponibles');
  await expect(page.getByRole('table')).toHaveCount(0);
  scenario = 'no-predictions';
  await page.reload();
  await expect(page.getByRole('status')).toContainText('Sin predicciones en este periodo');
});

test('missing reference is not represented as a zero comparison', async ({ page }) => {
  scenario = 'reference-missing';
  await useHttp(page);
  await expect(page.getByRole('table')).toBeVisible();
  await page.getByRole('button', { name: 'Evaluación', exact: true }).click();
  const row = page.getByRole('row').filter({ hasText: 'M1 vs. M0' });
  await expect(row).toContainText('Referencia no disponible');
  await expect(row).toContainText('No disponible');
  await expect(row).not.toContainText('0,00 °C');
  await page.getByLabel('Variable', { exact: true }).selectOption('tmin');
  await expect(page.getByLabel('Efecto de la precipitación')).toContainText('0,00 °C');
  await expect(page.getByLabel('Efecto de la precipitación')).toContainText('N = 12');
});

test('period errors and keyboard day selection remain accessible', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('table')).toBeVisible();
  const day = page.getByRole('button', { name: '2025-01-04' });
  await day.focus();
  await page.keyboard.press('Enter');
  await expect(day).toHaveAttribute('aria-pressed', 'true');
  await page.getByLabel('Desde', { exact: true }).fill('2025-01-10');
  await page.getByLabel('Desde', { exact: true }).dispatchEvent('change');
  await page.getByLabel('Hasta', { exact: true }).fill('2025-01-02');
  await page.getByLabel('Hasta', { exact: true }).dispatchEvent('change');
  await expect(page.getByRole('alert')).toContainText('inicio del periodo');
  await noOverflow(page);
});
