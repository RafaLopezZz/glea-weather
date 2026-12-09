import { expect, Locator, Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

/** Waits until the image has been decoded with a real size; lazy images are scrolled into view first. */
export async function loaded(image: Locator) {
  await image.scrollIntoViewIfNeeded();
  await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.complete && element.naturalWidth > 0)).toBe(true);
}

const number = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const celsius = (value: number) => `${number.format(value)} °C`;
type RealEstimate = { targetRole: string | null; leadDays: number; predictions: { family: string | null; predictedC: number; typicalErrorC: number }[] };

/** The emission of 8 Dec 2026 in the repository: L = 5-dic, today 8-dic with k = 3 and tomorrow 9-dic with k = 4. */
export async function expectRealEstimates(page: Page) {
  const reports = join(__dirname, '../../../analysis/reports/viewer/v1/estimates');
  const history = (variable: string) =>
    JSON.parse(readFileSync(join(reports, variable, 'history.json'), 'utf8')).estimates as RealEstimate[];
  await expect(page.getByRole('heading', { level: 2, name: 'Hoy, 8-dic · con datos publicados por AEMET hasta el 5-dic (desfase de 3 días) · AEMET publicará el dato real hacia el 12-dic · No es un pronóstico oficial', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { level: 2, name: 'Mañana, 9-dic · con datos publicados por AEMET hasta el 5-dic (desfase de 4 días) · AEMET publicará el dato real hacia el 13-dic · No es un pronóstico oficial', exact: true })).toBeVisible();
  await expect(page.getByText('No es un pronóstico de mañana')).toHaveCount(0);
  for (const [variable, name] of [['tmin', 'Tmin'], ['tmax', 'Tmax']]) {
    for (const [role, label] of [['today', 'Hoy'], ['tomorrow', 'Mañana']]) {
      const estimate = history(variable).find(entry => entry.targetRole === role)!;
      const ridge = estimate.predictions.find(entry => entry.family === 'ridge')!;
      const card = page.getByRole('article', { name: `${label} · ${name}`, exact: true });
      await expect(card).toContainText(celsius(ridge.predictedC));
      await expect(card).toContainText(`± ${celsius(ridge.typicalErrorC)} · error típico para k = ${estimate.leadDays} (MAE del test)`);
    }
    const chart = page.getByRole('img', { name: new RegExp(`^${name}: observaciones de L−6 a L`) });
    await expect(chart.locator('circle.observed-dot')).toHaveCount(7);
    await expect(chart.locator('rect.estimate-dot')).toHaveCount(2);
    await expect(chart.locator('line.error-bar')).toHaveCount(6);
    await expect(chart.locator('text.estimate-label')).toHaveText(['8-dic', '9-dic']);
    const rows = page.getByRole('table', { name: `Historial ${name}` }).locator('tbody tr');
    await expect(rows).toHaveCount(3);
    const cells = (i: number) => rows.nth(i).locator(':scope > th, :scope > td');
    await expect(cells(0)).toHaveText(['9 dic 2026', 'Mañana', '5 dic 2026', '4', /± /, 'Pendiente de publicación']);
    await expect(cells(1)).toHaveText(['8 dic 2026', 'Hoy', '5 dic 2026', '3', /± /, 'Pendiente de publicación']);
    // The first emission, without a role, appears only here.
    await expect(cells(2)).toHaveText(['7 dic 2026', '—', '5 dic 2026', '2', /± /, 'Pendiente de publicación']);
  }
  await expect(page.getByRole('article')).toHaveCount(4);
  await expect(page.getByText('Último intento sin emisión')).toHaveCount(0);
  const term = page.locator('.term').first();
  await term.focus();
  await expect(page.getByRole('tooltip').first()).toHaveText('días entre el último dato publicado y el día estimado');
  await expect(page.getByRole('tooltip').first()).toBeVisible();
}
