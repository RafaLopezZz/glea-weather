import { afterEach, expect, it, vi } from 'vitest';
import fixture from '../../../../docs/viewer/demo.json';
import { HttpData, MockData } from './adapters';
import { EstimateContext } from './models';

const context: EstimateContext = { stationId: '7211B', horizonDays: 1, variable: 'tmin' };
const latest = fixture.estimates.latest.tmin;
const history = fixture.estimates.history.tmin;
afterEach(() => vi.unstubAllGlobals());

it('requests both estimate endpoints with just the three contracted parameters', async () => {
  const request = vi.fn(async (url: URL) => Response.json(url.pathname.endsWith('/latest') ? latest : history));
  vi.stubGlobal('fetch', request);
  const adapter = new HttpData('/api/v1/');
  expect(await adapter.latestEstimate(context)).toEqual(latest);
  expect(await adapter.listEstimates(context)).toEqual(history);
  expect(request.mock.calls.map(([url]) => url.pathname)).toEqual(['/api/v1/estimates/latest', '/api/v1/estimates']);
  for (const [url] of request.mock.calls) {
    expect(Object.fromEntries(url.searchParams)).toEqual({ stationId: '7211B', horizonDays: '1', variable: 'tmin' });
  }
});

it('only treats 404 on latest as no issuance and keeps the reason in history', async () => {
  const adapter = new HttpData('/api/v1');
  vi.stubGlobal('fetch', async (url: URL) => url.pathname.endsWith('/latest') ?
    new Response(null, { status: 404 }) : Response.json({ ...history, estimates: [] }));
  expect(await adapter.latestEstimate(context)).toBeNull();
  expect(await adapter.listEstimates(context)).toEqual({ ...history, estimates: [] });
  vi.stubGlobal('fetch', async () => new Response(null, { status: 404 }));
  await expect(adapter.listEstimates(context)).rejects.toThrow('HTTP 404');
  vi.stubGlobal('fetch', async () => new Response(null, { status: 503 }));
  await expect(adapter.latestEstimate(context)).rejects.toThrow('HTTP 503');
});

it('rejects invalid schemas and responses for another variable', async () => {
  const adapter = new HttpData('/api/v1');
  vi.stubGlobal('fetch', async () => Response.json({ ...latest, inputs: [] }));
  await expect(adapter.latestEstimate(context)).rejects.toThrow('Invalid Estimate response');
  vi.stubGlobal('fetch', async () => Response.json({ estimates: [] }));
  await expect(adapter.listEstimates(context)).rejects.toThrow('Invalid Estimates response');
  vi.stubGlobal('fetch', async () => Response.json(fixture.estimates.latest.tmax));
  await expect(adapter.latestEstimate(context)).rejects.toThrow('context');
  vi.stubGlobal('fetch', async () => Response.json(fixture.estimates.history.tmax));
  await expect(adapter.listEstimates(context)).rejects.toThrow('context');
});

it('serves the validated mock fixtures for each variable without HTTP', async () => {
  const request = vi.fn();
  vi.stubGlobal('fetch', request);
  const adapter = new MockData();
  for (const variable of ['tmin', 'tmax'] as const) {
    const query = { ...context, variable };
    expect(await adapter.latestEstimate(query)).toEqual(fixture.estimates.latest[variable]);
    expect(await adapter.listEstimates(query)).toEqual(fixture.estimates.history[variable]);
  }
  expect(request).not.toHaveBeenCalled();
});
