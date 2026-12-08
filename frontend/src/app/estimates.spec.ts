import { TestBed } from '@angular/core/testing';
import { expect, it, vi } from 'vitest';
import { App } from './app';
import { CONFIG, DATA, MockData } from './data/adapters';
import { ViewerData } from './data/models';

const mock = new MockData();
const header = 'Estimación para el 2026-12-06 con datos publicados por AEMET hasta el 2026-12-04 · AEMET publicará el dato real hacia el 2026-12-10 · No es un pronóstico de mañana';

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

it('uses the literal dates, keeps the mock banner, and does not frame the estimate as tomorrow', async () => {
  const { settled, root } = openEstimates();
  await settled();
  expect(root.querySelector('#content')?.textContent).toContain(header);
  expect(root.textContent?.match(/mañana/gi)).toHaveLength(1);
  expect(root.querySelector('[role=note]')?.textContent).toContain('Datos simulados');
  expect(root.querySelector('#run-label')).toBeNull();
});

it('highlights Ridge-M1, displays typical test error and warns for an extreme', async () => {
  const { settled, root } = openEstimates({ latestEstimate: async context => {
    const latest = await mock.latestEstimate(context);
    if (context.variable === 'tmin') {
      latest.predictions = latest.predictions.map(value => ({
        ...value, extremeWarning: value.model === 'M1' && value.family === 'ridge',
      }));
    }
    return latest;
  } });
  await settled();
  const primary = root.querySelector('.estimate-primary')?.textContent;
  expect(primary).toContain('Ridge-M1');
  expect(primary).toContain('7,00 °C');
  expect(primary).toContain('± 1,50 °C');
  expect(primary).toContain('error típico (MAE del test)');
  expect(root.textContent).toContain('HGB-M1');
  expect(root.textContent).toContain('En extremos el modelo tiende a quedarse corto');
});

it('plots a distinct estimate at D, leaving D−1 and null observations out of the observed path', async () => {
  const { settled, root } = openEstimates({ latestEstimate: async context => {
    const latest = await mock.latestEstimate(context);
    latest.inputs[3].observedC = null;
    return latest;
  } });
  await settled();
  const chart = root.querySelector('svg[role=img]');
  const observed = chart?.querySelectorAll('circle.observed-dot');
  const estimated = chart?.querySelector('rect.estimate-dot');
  const path = chart?.querySelector('path.observed')?.getAttribute('d');
  expect(observed).toHaveLength(6);
  expect(estimated).not.toBeNull();
  const last = Number(observed?.[5].getAttribute('cx'));
  const previous = Number(observed?.[4].getAttribute('cx'));
  expect(Number(estimated?.getAttribute('x')) + Number(estimated?.getAttribute('width')) / 2 - last)
    .toBeCloseTo(2 * (last - previous));
  expect(path?.match(/M/g)).toHaveLength(2);
  expect(path?.match(/[ML]/g)).toHaveLength(6);
});

it('shows cutoffs and history in reverse issuance order, with pending and verified values', async () => {
  const { settled, root } = openEstimates({ listEstimates: async context => {
    const history = await mock.listEstimates(context);
    history.estimates.reverse();
    return history;
  } });
  await settled();
  const rows = root.querySelectorAll('tbody tr');
  expect(rows[0].textContent).toContain('2026-12-06');
  expect(rows[0].textContent).toContain('2026-12-04');
  expect(rows[0].textContent).toContain('± 1,50 °C');
  expect(rows[0].textContent).toContain('Pendiente de publicación');
  const verified = rows[1].textContent;
  expect(verified).toContain('2026-12-01');
  expect(verified).toContain('9,00 °C');
  expect(verified).toContain('Ridge-M1: 0,00 °C');
  expect(verified).toContain('HGB-M1: 1,00 °C');
  expect(verified).toContain('M0: 1,00 °C');
});

it.each([
  ['2026-12-09T10:00:00Z', false, true],
  ['2026-12-08T11:00:00+01:00', false, false],
  ['2026-12-08T09:00:00Z', false, false],
  ['2026-12-08T09:00:00Z', true, true],
] as const)('compares lastAttempt %s with the most recent emission (empty: %s)', async (attemptedAt, empty, visible) => {
  const { settled, root } = openEstimates({
    latestEstimate: context => empty ? Promise.resolve(null) : mock.latestEstimate(context),
    listEstimates: async context => ({
      estimates: empty ? [] : (await mock.listEstimates(context)).estimates,
      lastAttempt: { attemptedAt, message: 'Motivo del intento', reason: {
        code: 'missing_input', date: '2026-12-05', variable: 'tmax',
      } },
    }),
  });
  await settled();
  const attempt = root.querySelector('.estimate-attempt');
  if (visible) {
    expect(attempt?.textContent).toContain('Motivo del intento');
    expect(attempt?.textContent).toContain('2026-12-05');
    expect(attempt?.textContent).toContain('Tmax');
    expect(root.querySelectorAll('.estimate-attempt')).toHaveLength(1);
  } else {
    expect(attempt).toBeNull();
  }
  if (empty) expect(root.textContent).toContain('Sin emisión');
});

it('shows no latest issuance for a 404 or empty history without inventing a latest estimate', async () => {
  const { settled, root } = openEstimates({
    latestEstimate: context => context.variable === 'tmin' ? Promise.resolve(null) : mock.latestEstimate(context),
    listEstimates: context => context.variable === 'tmax' ?
      Promise.resolve({ estimates: [], lastAttempt: null }) : mock.listEstimates(context),
  });
  await settled();
  expect([...root.querySelectorAll('article p')].map(element => element.textContent)).toEqual(['Sin emisión', 'Sin emisión']);
  expect(root.querySelector('#history-tmin')).not.toBeNull();
  expect(root.querySelector('svg[role=img]')).toBeNull();
});

it('shows loading and a visible failure, and fetches both variables again only after a manual retry', async () => {
  let failing = true;
  const latestEstimate = vi.fn<ViewerData['latestEstimate']>(async context => {
    if (failing) throw new Error('Invalid Estimate response');
    return mock.latestEstimate(context);
  });
  const listEstimates = vi.fn(mock.listEstimates.bind(mock));
  const { settled, root } = openEstimates({ latestEstimate, listEstimates });
  expect(root.querySelector('[role=status]')?.textContent).toContain('Cargando');
  await settled();
  expect(root.querySelector('[role=alert]')?.textContent).toContain('No se pudieron cargar');
  expect(root.querySelector('svg[role=img]')).toBeNull();
  expect(latestEstimate).toHaveBeenCalledTimes(2);
  expect(listEstimates).toHaveBeenCalledTimes(2);
  failing = false;
  root.querySelector<HTMLButtonElement>('[role=alert] button')?.click();
  await settled();
  expect(root.querySelector('[role=alert]')).toBeNull();
  expect(root.textContent).toContain(header);
  expect(latestEstimate).toHaveBeenCalledTimes(4);
  expect(listEstimates).toHaveBeenCalledTimes(4);
});
