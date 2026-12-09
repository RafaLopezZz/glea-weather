import { afterEach, describe, expect, it, vi } from 'vitest';
import fixture from '../../../../docs/viewer/demo.json';
import { StaticData, staticPath } from './adapters';
import { parseConfig } from './config';
import { Context } from './models';

const context: Context = { runId: 'demo-2025-01', stationId: '7211B', horizonDays: 1, split: 'test', variable: 'tmax' };
const query = { stationId: '7211B', horizonDays: '1', split: 'test', variable: 'tmax' };
const snapshot = { generatedAt: '2026-12-09T09:23:00Z', runId: '12345', runUrl: 'https://github.com/RafaLopezZz/glea-weather/actions/runs/12345' };
afterEach(() => vi.unstubAllGlobals());

describe('static file layout', () => {
  it('translates every API read to the file the exporter writes', () => {
    expect(staticPath('/runs', query)).toBe('v1/runs.json');
    expect(staticPath('/runs/755bbf9d-ridge/predictions', query)).toBe('v1/755bbf9d-ridge/test/tmax/predictions.json');
    expect(staticPath('/runs/755bbf9d-hgb/evaluation', { ...query, split: 'validation', variable: 'tmin' }))
      .toBe('v1/755bbf9d-hgb/validation/tmin/evaluation.json');
    const estimate = { stationId: '7211B', horizonDays: '1', variable: 'tmin' };
    expect(staticPath('/estimates/latest', estimate)).toBe('v1/estimates/tmin/latest.json');
    expect(staticPath('/estimates', estimate)).toBe('v1/estimates/tmin/history.json');
    expect(staticPath('/figures', {})).toBe('figures/index.json');
    expect(staticPath('/figures/F7.svg', {})).toBe('figures/F7.svg');
    expect(staticPath('/figures/F1.png', {})).toBe('figures/F1.png');
  });

  it.each([
    ['/runs/..%2Fsecret/predictions', query],
    ['/runs/../predictions', query],
    ['/runs/Run/predictions', query],
    ['/runs/755bbf9d-ridge/predictions', { ...query, split: '../x' }],
    ['/runs/755bbf9d-ridge/predictions', { ...query, variable: 'rain' }],
    ['/runs/755bbf9d-ridge/predictions', { ...query, stationId: '0000X' }],
    ['/estimates', { stationId: '7211B', horizonDays: '2', variable: 'tmin' }],
    ['/figures/../index.json', {}],
    ['/figures/F1.gif', {}],
    ['/evaluation', query],
  ])('rejects %s outside the exported layout', (path, values) => {
    expect(() => staticPath(path, values)).toThrow();
  });

  it('reads the files under the data base URL and keeps validation and context checks', async () => {
    const request = vi.fn(async (url: URL) => Response.json(url.pathname.endsWith('runs.json') ? fixture.runs :
      fixture.predictions.find(p => p.context.variable === 'tmax')));
    vi.stubGlobal('fetch', request);
    const adapter = new StaticData('data/');
    expect((await adapter.listRuns(context)).runs.map(run => run.runId)).toEqual(['demo-2025-01']);
    expect((await adapter.predictions(context)).context).toEqual(context);
    const urls = request.mock.calls.map(([url]) => url as URL);
    expect(urls.map(url => url.pathname)).toEqual(['/data/v1/runs.json', '/data/v1/demo-2025-01/test/tmax/predictions.json']);
    expect(urls.every(url => url.search === '')).toBe(true);
    await expect(adapter.predictions({ ...context, variable: 'tmin' })).rejects.toThrow('context');
  });

  it('filters runs.json by the requested context, as the API does', async () => {
    vi.stubGlobal('fetch', async () => Response.json(fixture.runs));
    expect(await new StaticData('data').listRuns({ ...context, split: 'test', variable: 'tmin' }))
      .toEqual({ runs: fixture.runs.runs.filter(run => run.variables.includes('tmin')) });
  });

  it('treats a missing latest.json as no issuance and other errors as failures', async () => {
    const adapter = new StaticData('data');
    const estimate = { stationId: '7211B' as const, horizonDays: 1 as const, variable: 'tmin' as const };
    vi.stubGlobal('fetch', async () => new Response('<html>Not found</html>', { status: 404 }));
    expect(await adapter.latestEstimate(estimate)).toBeNull();
    await expect(adapter.listEstimates(estimate)).rejects.toThrow('HTTP 404');
    vi.stubGlobal('fetch', async () => Response.json({ runs: [{ runId: 'broken' }] }));
    await expect(adapter.listRuns(context)).rejects.toThrow('Invalid Runs');
  });
});

describe('runtime configuration', () => {
  it('accepts the mock, HTTP and static modes', () => {
    expect(parseConfig({ mode: 'mock', apiBaseUrl: 'http://localhost:8080/api/v1' }))
      .toEqual({ mode: 'mock', apiBaseUrl: 'http://localhost:8080/api/v1' });
    expect(parseConfig({ mode: 'http', apiBaseUrl: '/api/v1' })).toEqual({ mode: 'http', apiBaseUrl: '/api/v1' });
    expect(parseConfig({ mode: 'static', dataBaseUrl: 'data', snapshot }))
      .toEqual({ mode: 'static', dataBaseUrl: 'data', snapshot });
  });

  it.each([
    null, [], { mode: 'live', apiBaseUrl: '/api/v1' }, { mode: 'http', apiBaseUrl: ' ' }, { mode: 'http' },
    { mode: 'static', snapshot }, { mode: 'static', dataBaseUrl: 'data' },
    { mode: 'static', dataBaseUrl: 'data', snapshot: { ...snapshot, generatedAt: '9-dic' } },
    { mode: 'static', dataBaseUrl: 'data', snapshot: { ...snapshot, runId: '' } },
    { mode: 'static', dataBaseUrl: 'data', snapshot: { ...snapshot, runUrl: 'javascript:alert(1)' } },
    { mode: 'static', dataBaseUrl: 'data', snapshot: { ...snapshot, runUrl: 'http://github.com/x' } },
  ])('rejects the invalid configuration %j', input => {
    expect(() => parseConfig(input)).toThrow('Invalid configuration');
  });
});
