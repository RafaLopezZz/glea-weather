import { TestBed } from '@angular/core/testing';
import { expect, it, vi } from 'vitest';
import { App } from './app';
import { CONFIG, DATA, MockData } from './data/adapters';
import { Runs, ViewerData } from './data/models';

it('ignores a stale context response after another load has completed', async () => {
  const mock = new MockData();
  let release: (runs: Runs) => void = () => {};
  const pending = new Promise<Runs>(resolve => { release = resolve; });
  const data: ViewerData = {
    listRuns: vi.fn().mockReturnValueOnce(pending).mockImplementation(context => mock.listRuns(context)),
    predictions: context => mock.predictions(context),
    evaluation: context => mock.evaluation(context),
  };
  TestBed.configureTestingModule({ providers: [
    { provide: DATA, useValue: data },
    { provide: CONFIG, useValue: { mode: 'mock', apiBaseUrl: '/api/v1' } },
  ] });
  const fixture = TestBed.createComponent(App);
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
