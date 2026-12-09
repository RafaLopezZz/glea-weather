import { TestBed } from '@angular/core/testing';
import { expect, it, vi } from 'vitest';
import { App } from './app';
import { CONFIG, DATA, MockData } from './data/adapters';
import { Estimates, ViewerData } from './data/models';

const mock = new MockData();
const sentences = [
  'Hoy, 8-dic · con datos publicados por AEMET hasta el 4-dic (desfase de 4 días) · AEMET publicará el dato real hacia el 12-dic · No es un pronóstico oficial',
  'Mañana, 9-dic · con datos publicados por AEMET hasta el 4-dic (desfase de 5 días) · AEMET publicará el dato real hacia el 13-dic · No es un pronóstico oficial',
];
const TOOLTIP = 'días entre el último dato publicado y el día estimado';

function openEstimates(overrides: Partial<ViewerData> = {}) {
  TestBed.configureTestingModule({ providers: [
    { provide: DATA, useValue: {
      listRuns: mock.listRuns.bind(mock),
      predictions: mock.predictions.bind(mock),
      evaluation: mock.evaluation.bind(mock),
      latestEstimate: mock.latestEstimate.bind(mock),
      listEstimates: mock.listEstimates.bind(mock),
      ...overrides,
    } },
    { provide: CONFIG, useValue: { mode: 'mock', apiBaseUrl: '/api/v1' } },
  ] });
  const fixture = TestBed.createComponent(App);
  fixture.detectChanges();
  const root: HTMLElement = fixture.nativeElement;
  const tab = [...root.querySelectorAll('nav button')].find(button => button.textContent === 'Estimación') as HTMLButtonElement;
  tab.click();
  fixture.detectChanges();
  const settled = () => vi.waitFor(() => {
    fixture.detectChanges();
    expect(root.querySelector('gw-estimates section')?.getAttribute('aria-busy')).toBe('false');
  });
  return { settled, root };
}

/** Visible text of a heading, without its hidden tooltip. */
function visible(element: Element) {
  const copy = element.cloneNode(true) as Element;
  copy.querySelectorAll('[role=tooltip]').forEach(tooltip => tooltip.remove());
  return copy.textContent?.trim();
}

/** Mock history with a change applied to the emissions of one variable. */
function history(change: (estimates: Estimates['estimates']) => void) {
  return async (context: Parameters<ViewerData['listEstimates']>[0]) => {
    const result = await mock.listEstimates(context);
    change(result.estimates);
    return result;
  };
}

it('heads today and tomorrow with the validated text, d-mmm dates and k, replacing the old wording', async () => {
  const { settled, root } = openEstimates();
  await settled();
  expect([...root.querySelectorAll('.estimate-heading')].map(visible)).toEqual(sentences);
  expect(root.textContent).not.toContain('No es un pronóstico de mañana');
  expect(root.querySelector('[role=note]')?.textContent).toContain('Datos simulados');
});

it('explains «desfase» in a tooltip reachable with the keyboard', async () => {
  const { settled, root } = openEstimates();
  await settled();
  const terms = root.querySelectorAll<HTMLElement>('.term');
  expect(terms).toHaveLength(2);
  for (const term of terms) {
    expect(term.firstChild?.textContent).toBe('desfase');
    expect(term.tabIndex).toBe(0);
    const tooltip = root.querySelector(`#${term.getAttribute('aria-describedby')}`);
    expect(tooltip?.getAttribute('role')).toBe('tooltip');
    expect(tooltip?.textContent).toBe(TOOLTIP);
  }
});

it('shows one card per role and variable with Ridge-M1, the typical error of its k and the other models', async () => {
  const { settled, root } = openEstimates();
  await settled();
  const cards = [...root.querySelectorAll('article.estimate-card')];
  expect(cards.map(card => card.getAttribute('aria-label'))).toEqual(['Hoy · Tmin', 'Hoy · Tmax', 'Mañana · Tmin', 'Mañana · Tmax']);
  const today = cards[0].textContent;
  expect(today).toContain('Ridge-M1');
  expect(today).toContain('7,00 °C');
  expect(today).toContain('± 1,70 °C · error típico para k = 4 (MAE del test)');
  expect(today).toContain('HGB-M1');
  expect(today).toContain('M0');
  const tomorrow = cards[2].textContent;
  expect(tomorrow).toContain('7,50 °C');
  expect(tomorrow).toContain('± 1,80 °C · error típico para k = 5 (MAE del test)');
});

it('shows only the most recent role when the other one has an older data cut-off', async () => {
  const { settled, root } = openEstimates({ listEstimates: history(estimates => {
    const tomorrow = estimates.find(estimate => estimate.targetRole === 'tomorrow')!;
    tomorrow.dataCutoff = '2026-12-03';
    tomorrow.issuedAt = '2026-12-07T11:00:00Z';
  }) });
  await settled();
  expect([...root.querySelectorAll('.estimate-heading')].map(visible)).toEqual([sentences[0]]);
  expect(root.querySelectorAll('article.estimate-card')).toHaveLength(2);
  expect(root.querySelectorAll('rect.estimate-dot')).toHaveLength(2);
});

it('warns about extremes only on the card whose emission carries the warning', async () => {
  const { settled, root } = openEstimates({ listEstimates: history(estimates => {
    const today = estimates.find(estimate => estimate.targetRole === 'today')!;
    today.predictions = today.predictions.map(value => ({ ...value, extremeWarning: value.family === 'ridge' }));
  }) });
  await settled();
  const cards = [...root.querySelectorAll('article.estimate-card')];
  const warned = cards.filter(card => card.textContent?.includes('En extremos el modelo tiende a quedarse corto'));
  expect(warned.map(card => card.getAttribute('aria-label'))).toEqual(['Hoy · Tmin', 'Hoy · Tmax']);
});

it('plots L−6…L and both estimates at their D with error bars of ± the typical error', async () => {
  const { settled, root } = openEstimates({ listEstimates: history(estimates => {
    for (const estimate of estimates) if (estimate.targetRole) estimate.inputs[3].observedC = null;
  }) });
  await settled();
  const chart = root.querySelector('svg[role=img]')!;
  const observed = chart.querySelectorAll('circle.observed-dot');
  expect(observed).toHaveLength(6);
  expect(chart.querySelector('path.observed')?.getAttribute('d')?.match(/M/g)).toHaveLength(2);
  const points = [...chart.querySelectorAll('g.estimate-point')];
  expect(points).toHaveLength(2);
  const cx = (element: Element | null) => Number(element?.getAttribute('cx'));
  const step = cx(observed[5]) - cx(observed[4]);
  const centre = (point: Element) => Number(point.querySelector('rect')?.getAttribute('x')) + 5;
  expect(centre(points[0]) - cx(observed[5])).toBeCloseTo(4 * step);
  expect(centre(points[1]) - cx(observed[5])).toBeCloseTo(5 * step);
  // Each bar spans ± typical error: 1,70 °C today and 1,80 °C tomorrow on the same scale.
  const bar = (point: Element) => {
    const line = point.querySelector('line.error-bar')!;
    return Math.abs(Number(line.getAttribute('y2')) - Number(line.getAttribute('y1')));
  };
  expect(bar(points[1]) / bar(points[0])).toBeCloseTo(1.8 / 1.7);
  expect([...chart.querySelectorAll('text.estimate-label')].map(label => label.textContent)).toEqual(['8-dic', '9-dic']);
  expect(chart.querySelector('desc')?.textContent).toContain('2026-12-09, estimado: 7,50 °C ± 1,80 °C.');
});

it('lists every emission in the history with role, L, k and verification, the first one included', async () => {
  const { settled, root } = openEstimates();
  await settled();
  const rows = [...root.querySelectorAll('table')[0].querySelectorAll('tbody tr')];
  expect(rows.map(row => [...row.children].slice(0, 4).map(cell => cell.textContent?.trim()))).toEqual([
    ['8 dic 2026', 'Hoy', '4 dic 2026', '4'],
    ['9 dic 2026', 'Mañana', '4 dic 2026', '5'],
    ['6 dic 2026', '—', '4 dic 2026', '2'],
    ['1 dic 2026', '—', '29 nov 2026', '2'],
  ]);
  expect(rows[0].textContent).toContain('± 1,70 °C');
  expect(rows[0].textContent).toContain('Pendiente de publicación');
  const verified = rows[3].textContent;
  expect(verified).toContain('Valor real: 9,00 °C');
  expect(verified).toContain('Ridge-M1: 0,00 °C');
  expect(verified).toContain('HGB-M1: 1,00 °C');
  expect(verified).toContain('M0: 1,00 °C');
});

it('keeps an emission without a role out of the cards, even when it is the only one', async () => {
  const { settled, root } = openEstimates({ listEstimates: history(estimates => {
    estimates.splice(0, estimates.length, ...estimates.filter(estimate => estimate.targetRole === null));
  }) });
  await settled();
  expect(root.querySelector('.estimate-empty')?.textContent).toBe('Sin emisión de hoy ni de mañana.');
  expect(root.querySelectorAll('article.estimate-card')).toHaveLength(0);
  expect(root.querySelector('svg[role=img]')).toBeNull();
  expect(root.querySelectorAll('table')[0].querySelectorAll('tbody tr')).toHaveLength(2);
});

it.each([
  ['2026-12-09T10:00:00Z', false, true],
  ['2026-12-08T12:00:00+01:00', false, false],
  ['2026-12-08T09:00:00Z', false, false],
  ['2026-12-08T09:00:00Z', true, true],
] as const)('compares lastAttempt %s with the most recent emission (empty: %s)', async (attemptedAt, empty, visibleAttempt) => {
  const { settled, root } = openEstimates({
    listEstimates: async context => ({
      estimates: empty ? [] : (await mock.listEstimates(context)).estimates,
      lastAttempt: { attemptedAt, message: 'Motivo del intento', reason: {
        code: 'missing_input', date: '2026-12-05', variable: 'tmax',
      } },
    }),
  });
  await settled();
  const attempt = root.querySelector('.estimate-attempt');
  if (visibleAttempt) {
    expect(attempt?.textContent).toContain('Motivo del intento');
    expect(attempt?.textContent).toContain('2026-12-05');
    expect(attempt?.textContent).toContain('Tmax');
    expect(root.querySelectorAll('.estimate-attempt')).toHaveLength(1);
  } else {
    expect(attempt).toBeNull();
  }
  if (empty) expect(root.textContent).toContain('Sin emisiones en el historial');
});

it('reads only the history, shows a visible failure and loads both variables again only after a retry', async () => {
  let failing = true;
  const latestEstimate = vi.fn<ViewerData['latestEstimate']>();
  const listEstimates = vi.fn<ViewerData['listEstimates']>(async context => {
    if (failing) throw new Error('Invalid Estimates response');
    return mock.listEstimates(context);
  });
  const { settled, root } = openEstimates({ latestEstimate, listEstimates });
  expect(root.querySelector('[role=status]')?.textContent).toContain('Cargando');
  await settled();
  expect(root.querySelector('[role=alert]')?.textContent).toContain('No se pudieron cargar');
  expect(root.querySelector('svg[role=img]')).toBeNull();
  expect(listEstimates).toHaveBeenCalledTimes(2);
  failing = false;
  root.querySelector<HTMLButtonElement>('[role=alert] button')?.click();
  await settled();
  expect(root.querySelector('[role=alert]')).toBeNull();
  expect([...root.querySelectorAll('.estimate-heading')].map(visible)).toEqual(sentences);
  expect(listEstimates).toHaveBeenCalledTimes(4);
  expect(latestEstimate).not.toHaveBeenCalled();
});
