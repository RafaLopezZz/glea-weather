import { test, expect, Page } from '@playwright/test';
import { loaded } from './helpers';
import { createServer, Server } from 'node:http';
import fixture from '../../../docs/viewer/demo.json';

let server: Server;
let baseUrl: string;
let scenario: 'ready' | 'error' | 'empty' | 'no-predictions' | 'slow' | 'reference-missing' | 'long' | 'figure-missing' = 'ready';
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
      payload = scenario === 'no-predictions' ? { ...prediction, points: [] } : scenario === 'long' ? longSeries(prediction) : prediction;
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
    } else if (url.pathname === '/api/v1/figures') {
      payload = fixture.figures.index;
    } else if (url.pathname.startsWith('/api/v1/figures/')) {
      const file = url.pathname.slice('/api/v1/figures/'.length);
      const svg = (fixture.figures.svg as Record<string, string>)[file];
      if (!svg || (scenario === 'figure-missing' && file === 'F2.svg')) { response.writeHead(404); response.end('{}'); return; }
      response.setHeader('Content-Type', 'image/svg+xml');
      response.end(svg);
      return;
    } else { response.writeHead(404); response.end('{}'); return; }
    if (scenario === 'slow') setTimeout(() => response.end(JSON.stringify(payload)), 700);
    else response.end(JSON.stringify(payload));
  });
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  if (!address || typeof address === 'string') throw new Error('Mock server did not start');
  baseUrl = `http://127.0.0.1:${address.port}/api/v1`;
});
/** Two years of consecutive days, as in the real test partition. */
function longSeries(prediction: typeof fixture.predictions[number] | undefined) {
  const start = Date.parse('2024-01-01T00:00:00Z');
  const points = Array.from({ length: 731 }, (_, i) => ({
    targetDate: new Date(start + i * 86_400_000).toISOString().slice(0, 10),
    observedC: 10 + 8 * Math.sin(i / 58),
    predictions: [
      { model: 'M0', predictedC: 10 + 8 * Math.sin((i - 1) / 58) }, { model: 'M1', predictedC: 10.5 + 8 * Math.sin(i / 58) },
      { model: 'M2', predictedC: 9.5 + 8 * Math.sin(i / 58) },
    ],
  }));
  return { ...prediction, period: { from: '2024-01-01', to: '2025-12-31' }, points };
}
test.afterAll(async () => { await new Promise<void>((resolve, reject) => server.close(error => error ? reject(error) : resolve())); });
test.beforeEach(() => { scenario = 'ready'; requests = []; });

async function useHttp(page: Page) {
  await page.route('**/config.json', route => route.fulfill({ json: { mode: 'http', apiBaseUrl: baseUrl } }));
  await page.goto('/');
}
// Mock mode is fixed here so that the suite does not depend on the working copy of public/config.json.
async function useMock(page: Page) {
  await page.route('**/config.json', route => route.fulfill({ json: { mode: 'mock', apiBaseUrl: '/api/v1' } }));
  await page.goto('/');
}
async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
}

test('demo: chart, filters, daily detail, missing observation, full evaluation and zero delta', async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await useMock(page);
  await expect(page.getByRole('note')).toHaveText('Datos simulados · No es un pronóstico en directo');
  await expect(page.getByRole('img')).toBeVisible();
  await expect(page.getByRole('row')).toHaveCount(15);
  await expect(page.getByLabel('Ejecución', { exact: true })).toContainText('Experimento de demostración');
  await noOverflow(page);
  await page.screenshot({ path: testInfo.outputPath('predictions.png'), fullPage: true });
  await page.getByRole('button', { name: '13 ene 2025', exact: true }).click();
  await expect(page.getByLabel('Detalle del día')).toContainText('Sin observación');
  await page.getByRole('button', { name: 'M2 · Con lluvia' }).click();
  await expect(page.getByRole('columnheader', { name: 'M1 (°C)', exact: true })).toHaveCount(0);
  await expect(page.getByRole('columnheader', { name: 'M0 (°C)', exact: true })).toBeVisible();
  await expect(page.getByRole('columnheader', { name: 'M2 (°C)', exact: true })).toBeVisible();
  await page.getByLabel('Ir a la fecha', { exact: true }).fill('2025-01-03');
  await page.getByLabel('Ir a la fecha', { exact: true }).dispatchEvent('change');
  await expect(page.getByRole('button', { name: '3 ene 2025', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByLabel('Detalle del día')).toContainText('3 ene 2025');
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

test('date jump errors and keyboard day selection remain accessible', async ({ page }) => {
  await useMock(page);
  await expect(page.getByRole('table')).toBeVisible();
  const day = page.getByRole('button', { name: '4 ene 2025', exact: true });
  await day.focus();
  await page.keyboard.press('Enter');
  await expect(day).toHaveAttribute('aria-pressed', 'true');
  await page.getByLabel('Ir a la fecha', { exact: true }).fill('2024-12-01');
  await page.getByLabel('Ir a la fecha', { exact: true }).dispatchEvent('change');
  await expect(page.getByRole('alert')).toContainText('fuera de la partición');
  await expect(day).toHaveAttribute('aria-pressed', 'true');
  await noOverflow(page);
});

test('long partition: 90-day window, window buttons, minimap, month ticks, paged table and linked selection', async ({ page }, testInfo) => {
  scenario = 'long';
  await useHttp(page);
  const detail = page.getByLabel('Detalle del día');
  const heading = page.locator('.chart-card .card-heading p');
  await expect(heading).toContainText('3 oct 2025 – 31 dic 2025 · 90 días');
  await expect(page.locator('svg.chart text').filter({ hasText: /^(nov|dic) 25$/ })).toHaveCount(2);
  await expect(page.locator('svg.chart .observed-dot')).toHaveCount(1);
  // The last page of 731 days holds 11 rows, plus the header.
  await expect(page.getByRole('row')).toHaveCount(12);
  await expect(page.getByText('Página 25 de 25')).toBeVisible();
  await noOverflow(page);
  await page.screenshot({ path: testInfo.outputPath('long-90.png'), fullPage: true });

  await page.getByRole('button', { name: '30 días' }).click();
  await expect(heading).toContainText('· 30 días');
  await page.getByRole('button', { name: 'Todo' }).click();
  await expect(heading).toContainText('1 ene 2024 – 31 dic 2025 · 731 días');
  await expect(page.locator('svg.chart text').filter({ hasText: 'ene 24' })).toHaveCount(1);
  await page.screenshot({ path: testInfo.outputPath('long-all.png'), fullPage: true });

  await page.getByRole('button', { name: '90 días' }).click();
  const minimap = page.getByRole('slider', { name: /Minimapa/ });
  await minimap.focus();
  await page.keyboard.press('Home');
  await expect(heading).toContainText('1 ene 2024 – 30 mar 2024');
  await page.keyboard.press('ArrowRight');
  await expect(heading).toContainText('8 ene 2024 – 6 abr 2024');
  await minimap.click();
  // The middle of the minimap is about 31 Dec 2024, so the window now spans the turn of the year.
  await expect(heading).toContainText(/ (nov|dic) 2024 – \d+ (ene|feb) 2025 · 90 días/);

  await page.getByLabel('Ir a la fecha', { exact: true }).fill('2024-03-15');
  await page.getByLabel('Ir a la fecha', { exact: true }).dispatchEvent('change');
  await expect(page.getByText('Página 3 de 25')).toBeVisible();
  await expect(page.getByRole('button', { name: '15 mar 2024', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await expect(detail).toContainText('15 mar 2024');
  await expect(page.locator('svg.chart .selected-day')).toHaveCount(1);

  const hit = page.locator('svg.chart .hit-area');
  await hit.click({ position: { x: 2, y: (await hit.boundingBox())!.height / 2 } });
  const selected = page.locator('tbody .date-button[aria-pressed="true"]');
  // The window is centred on 15 Mar, so its left edge is 31 Jan, on the second page of the table.
  await expect(selected).toHaveText('31 ene 2024');
  await expect(page.getByText('Página 2 de 25')).toBeVisible();
  await expect(detail).toContainText('31 ene 2024');
  await page.getByRole('button', { name: 'Siguiente' }).click();
  await expect(page.locator('tbody .date-button[aria-pressed="true"]')).toHaveCount(0);
  await noOverflow(page);
  await page.screenshot({ path: testInfo.outputPath('long-selected.png'), fullPage: true });
});

test('Resultados in mock mode: simulated figures in order, alt text, no repeated texts and only non-empty notes', async ({ page }, testInfo) => {
  await useMock(page);
  await page.getByRole('button', { name: 'Resultados', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Resultados');
  const cards = page.locator('.figure-card');
  await expect(cards.locator('h2')).toHaveText(['Figura simulada 1', 'Figura simulada 2', 'Figura simulada 3']);
  for (const [i, title] of ['Figura simulada 1', 'Figura simulada 2', 'Figura simulada 3'].entries()) {
    await loaded(cards.nth(i).getByRole('img', { name: `${title} · Datos de demostración · No corresponden al experimento`, exact: true }));
    await expect(cards.nth(i).getByRole('heading', { name: title })).toBeAttached();
  }
  await expect(cards.locator('figcaption, .figure-subtitle')).toHaveCount(0);
  await expect(page.locator('.figure-note')).toHaveCount(0);
  await noOverflow(page);
  await page.screenshot({ path: testInfo.outputPath('results-mock.png'), fullPage: true });

  await page.route('**/figure-notes.json', route => route.fulfill({ json: { F1: '', F2: 'Texto de prueba.', F3: '' } }));
  await page.getByRole('button', { name: 'Predicciones', exact: true }).click();
  await page.getByRole('button', { name: 'Resultados', exact: true }).click();
  await expect(page.locator('.figure-note')).toHaveText(['Texto de prueba.']);
  await expect(cards.nth(1).locator('.figure-note')).toHaveText('Texto de prueba.');
});

test('Resultados over HTTP reads /figures and keeps working when one figure fails', async ({ page }) => {
  scenario = 'figure-missing';
  await useHttp(page);
  await page.getByRole('button', { name: 'Resultados', exact: true }).click();
  const cards = page.locator('.figure-card');
  await expect(cards).toHaveCount(3);
  await loaded(cards.nth(0).getByRole('img', { name: /^Figura simulada 1 · / }));
  await loaded(cards.nth(2).getByRole('img', { name: /^Figura simulada 3 · / }));
  await expect(cards.nth(1).getByRole('status')).toHaveText('No se pudo cargar la figura F2.');
  await expect(cards.nth(1).getByRole('heading')).toHaveText('Figura simulada 2');
  expect(requests.map(request => request.path)).toEqual(expect.arrayContaining([
    '/api/v1/figures', '/api/v1/figures/F1.svg', '/api/v1/figures/F2.svg', '/api/v1/figures/F3.svg',
  ]));
  await page.getByRole('button', { name: 'Evaluación', exact: true }).click();
  await expect(page.getByRole('table').first()).toBeVisible();
});

test('Resultados over HTTP reports an unavailable index and recovers on retry', async ({ page }) => {
  await useHttp(page);
  await expect(page.getByRole('table')).toBeVisible();
  scenario = 'error';
  await page.getByRole('button', { name: 'Resultados', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('No se pudieron cargar las figuras');
  scenario = 'ready';
  await page.getByRole('button', { name: 'Reintentar' }).click();
  await expect(page.locator('.figure-card')).toHaveCount(3);
});
