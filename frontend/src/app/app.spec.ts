import { TestBed } from '@angular/core/testing';
import { expect, it, vi } from 'vitest';
import { App } from './app';
import { CONFIG, DATA, MockData } from './data/adapters';
import { Runs, ViewerData } from './data/models';

function createApp(data: Pick<ViewerData, 'listRuns' | 'predictions' | 'evaluation'>) {
  TestBed.configureTestingModule({ providers: [
    { provide: DATA, useValue: data },
    { provide: CONFIG, useValue: { mode: 'mock', apiBaseUrl: '/api/v1' } },
  ] });
  return TestBed.createComponent(App);
}

it('ignores a stale context response after another load has completed', async () => {
  const mock = new MockData();
  let release: (runs: Runs) => void = () => {};
  const pending = new Promise<Runs>(resolve => { release = resolve; });
  const data = {
    listRuns: vi.fn().mockReturnValueOnce(pending).mockImplementation(context => mock.listRuns(context)),
    predictions: context => mock.predictions(context),
    evaluation: context => mock.evaluation(context),
  } satisfies Pick<ViewerData, 'listRuns' | 'predictions' | 'evaluation'>;
  const fixture = createApp(data);
  const app = fixture.componentInstance;
  expect(app.state()).toBe('loading');
  app.context.update(context => ({ ...context, variable: 'tmin' }));
  await app.load();
  expect(app.state()).toBe('ready');
  expect(app.predictions()?.context.variable).toBe('tmin');
  release({ runs: [] });
  await Promise.resolve();
  expect(app.state()).toBe('ready');
  expect(app.predictions()?.context.variable).toBe('tmin');
});

it('clears the selected run and its caption when the new context has no runs', async () => {
  const mock = new MockData();
  const fixture = createApp({
    listRuns: context => context.split === 'validation' ? Promise.resolve({ runs: [] }) : mock.listRuns(context),
    predictions: context => mock.predictions(context),
    evaluation: context => mock.evaluation(context),
  });
  const app = fixture.componentInstance;
  await app.load();
  fixture.detectChanges();
  const root: HTMLElement = fixture.nativeElement;
  expect(root.querySelector('.run-caption code')?.textContent).toBe('demo-2025-01');

  app.context.update(context => ({ ...context, split: 'validation' }));
  await app.load();
  fixture.detectChanges();

  expect(app.state()).toBe('empty');
  expect(app.context().runId).toBe('');
  expect(root.querySelector('.run-caption code')?.textContent).toBe('—');
});

it('uses the same partition labels in the selector and evaluation header', async () => {
  const fixture = createApp(new MockData());
  const app = fixture.componentInstance;
  const root: HTMLElement = fixture.nativeElement;
  const labels = {
    test: 'Test reservado · evaluado una vez',
    validation: 'Validación · usada para elegir hiperparámetros',
  } as const;
  app.view.set('evaluation');

  for (const split of ['test', 'validation'] as const) {
    app.context.update(context => ({ ...context, split }));
    await app.load();
    fixture.detectChanges();

    expect(root.querySelector(`select[aria-labelledby="split-label"] option[value="${split}"]`)?.textContent)
      .toBe(labels[split]);
    expect(root.querySelector('.evaluation-period .eyebrow')?.textContent).toContain(labels[split]);
  }
});

it('selects the first available run and keeps it when it is still available in the new context', async () => {
  const mock = new MockData();
  const fixture = createApp({
    async listRuns(context) {
      const { runs: [demo] } = await mock.listRuns(context);
      const alternative = { ...demo, runId: 'alternative-run' };
      return { runs: context.variable === 'tmax' ? [demo, alternative] : [alternative, demo] };
    },
    predictions: context => mock.predictions(context),
    evaluation: context => mock.evaluation(context),
  });
  const app = fixture.componentInstance;
  await app.load();
  expect(app.state()).toBe('ready');
  expect(app.context().runId).toBe('demo-2025-01');

  app.context.update(context => ({ ...context, variable: 'tmin' }));
  await app.load();
  expect(app.runs()[0].runId).toBe('alternative-run');
  expect(app.state()).toBe('ready');
  expect(app.context().runId).toBe('demo-2025-01');
});

it('labels a static snapshot and links the pipeline run that generated it', async () => {
  const mock = new MockData();
  TestBed.configureTestingModule({ providers: [
    { provide: DATA, useValue: mock },
    { provide: CONFIG, useValue: { mode: 'static', dataBaseUrl: 'data', snapshot: {
      generatedAt: '2026-12-08T23:30:00Z', runId: '12345',
      runUrl: 'https://github.com/RafaLopezZz/glea-weather/actions/runs/12345',
    } } },
  ] });
  const fixture = TestBed.createComponent(App);
  await fixture.componentInstance.load();
  fixture.detectChanges();
  const root: HTMLElement = fixture.nativeElement;
  expect(root.querySelector('.demo-banner')?.textContent?.trim())
    .toBe('Instantánea diaria · Evaluación retrospectiva · No es un pronóstico en directo');
  // 23:30 UTC on 8 Dec is already 9 Dec in Madrid.
  expect(root.querySelector('.snapshot-note')?.textContent?.trim())
    .toBe('Instantánea generada el 9 dic 2026 por el pipeline diario (run 12345)');
  expect(root.querySelector('.snapshot-note a')?.getAttribute('href'))
    .toBe('https://github.com/RafaLopezZz/glea-weather/actions/runs/12345');
});

it('shows no snapshot note outside static mode', async () => {
  const fixture = createApp(new MockData());
  await fixture.componentInstance.load();
  fixture.detectChanges();
  expect((fixture.nativeElement as HTMLElement).querySelector('.snapshot-note')).toBeNull();
});
