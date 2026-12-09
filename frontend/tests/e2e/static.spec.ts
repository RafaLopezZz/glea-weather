import { expect, Page, test } from '@playwright/test';
import { loaded } from './helpers';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { BASE, SNAPSHOT } from '../static-snapshot.mjs';

const reports = join(__dirname, '../../../analysis/reports');
const read = (path: string) => JSON.parse(readFileSync(join(reports, path), 'utf8'));
const history = read('viewer/v1/estimates/tmin/history.json');
const figures = read('figures/story/index.json');

/** Opens the snapshot and records every request, so that each can be checked against the sub-path. */
async function open(page: Page) {
  const requests: URL[] = [];
  const errors: string[] = [];
  page.on('request', request => requests.push(new URL(request.url())));
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('./');
  return { requests, errors };
}

test('static snapshot under a sub-path: real exported runs, predictions and evaluation', async ({ page }, testInfo) => {
  const { requests, errors } = await open(page);
  await expect(page.getByRole('note')).toHaveText('Instantánea diaria · Evaluación retrospectiva · No es un pronóstico en directo');
  await expect(page.getByLabel('Ejecución', { exact: true })).toContainText('Ridge');
  await expect(page.locator('.chart-card .card-heading p')).toContainText('3 oct 2025 – 31 dic 2025 · 90 días');
  await expect(page.getByText('Página 25 de 25')).toBeVisible();
  const note = page.locator('.snapshot-note');
  await expect(note).toHaveText(`Instantánea generada el 9 dic 2026 por el pipeline diario (run ${SNAPSHOT.runId})`);
  await expect(note.getByRole('link', { name: SNAPSHOT.runId })).toHaveAttribute('href', SNAPSHOT.runUrl);
  await page.screenshot({ path: testInfo.outputPath('static-predictions.png'), fullPage: true });

  await page.getByRole('button', { name: 'Evaluación', exact: true }).click();
  await expect(page.getByRole('heading', { name: '2024-01-01 → 2025-12-31' })).toBeVisible();
  await page.getByLabel('Ejecución', { exact: true }).selectOption('755bbf9d-hgb');
  await page.getByLabel('Partición', { exact: true }).selectOption('validation');
  await page.getByLabel('Variable', { exact: true }).selectOption('tmin');
  await expect(page.getByRole('heading', { name: '2022-01-01 → 2023-12-31' })).toBeVisible();

  const paths = requests.filter(url => url.origin === new URL(page.url()).origin).map(url => url.pathname);
  expect(paths.every(path => path.startsWith(BASE))).toBe(true);
  expect(paths).toEqual(expect.arrayContaining([
    `${BASE}config.json`, `${BASE}data/v1/runs.json`,
    `${BASE}data/v1/755bbf9d-ridge/test/tmax/predictions.json`, `${BASE}data/v1/755bbf9d-ridge/test/tmax/evaluation.json`,
    `${BASE}data/v1/755bbf9d-hgb/validation/tmin/predictions.json`, `${BASE}data/v1/755bbf9d-hgb/validation/tmin/evaluation.json`,
  ]));
  expect(requests.every(url => url.search === '' || !url.pathname.startsWith(`${BASE}data/`))).toBe(true);
  expect(paths.some(path => path.includes('/api/'))).toBe(false);
  expect(errors).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test('static snapshot: real estimate history for both variables', async ({ page }, testInfo) => {
  const { requests } = await open(page);
  await page.getByRole('button', { name: 'Estimación', exact: true }).click();
  await expect(page.getByRole('note')).toHaveText('Instantánea diaria · Estimación retrospectiva');
  const table = page.getByRole('table', { name: 'Historial Tmin' });
  await expect(table.locator('tbody tr')).toHaveCount(history.estimates.length);
  await expect(page.getByRole('table', { name: 'Historial Tmax' })).toBeVisible();
  for (const variable of ['tmin', 'tmax']) {
    for (const file of ['latest', 'history']) {
      expect(requests.map(url => url.pathname)).toContain(`${BASE}data/v1/estimates/${variable}/${file}.json`);
    }
  }
  await page.screenshot({ path: testInfo.outputPath('static-estimates.png'), fullPage: true });
});

test('static snapshot: the figure index and every figure file are published next to the data', async ({ request }) => {
  const index = await request.get('data/figures/index.json');
  expect(index.status()).toBe(200);
  expect(await index.json()).toEqual(figures);
  for (const figure of figures.figures) {
    for (const [format, type] of [['svg', 'image/svg+xml'], ['png', 'image/png']]) {
      const response = await request.get(`data/figures/${figure.files[format]}`);
      expect(response.status()).toBe(200);
      expect(response.headers()['content-type']).toBe(type);
    }
  }
  // Encoded dot segments reach the server undecoded and must not leave the figures directory.
  expect((await request.get('data/figures/%2e%2e/%2e%2e/viewer/v1/runs.json')).status()).toBe(404);
});

test('static snapshot: nothing is served outside the sub-path', async ({ request }) => {
  expect((await request.get('/config.json')).status()).toBe(404);
  expect((await request.get('/data/v1/runs.json')).status()).toBe(404);
});

test('static snapshot: Resultados shows F1–F7 from figures/index.json, and a failed figure only affects itself', async ({ page }, testInfo) => {
  await page.route('**/data/figures/F3.svg', route => route.abort());
  const { requests } = await open(page);
  await page.getByRole('button', { name: 'Resultados', exact: true }).click();
  const ordered = [...figures.figures].sort((a: { order: number }, b: { order: number }) => a.order - b.order);
  const cards = page.locator('.figure-card');
  await expect(cards.locator('h2')).toHaveText(ordered.map((figure: { title: string }) => figure.title));
  for (const [i, figure] of ordered.entries()) {
    await expect(cards.nth(i).locator('.figure-subtitle')).toHaveText(figure.subtitle);
    await expect(cards.nth(i).locator('figcaption')).toHaveText(figure.caption);
    if (figure.id === 'F3') {
      await expect(cards.nth(i).getByRole('status')).toHaveText('No se pudo cargar la figura F3.');
    } else {
      await loaded(cards.nth(i).getByRole('img', { name: figure.title, exact: true }));
    }
  }
  await expect(page.locator('.figure-note')).toHaveCount(0);
  expect(requests.map(url => url.pathname)).toEqual(expect.arrayContaining([
    `${BASE}data/figures/index.json`, `${BASE}figure-notes.json`, `${BASE}data/figures/F1.svg`,
  ]));
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('static-results.png'), fullPage: true });
});
