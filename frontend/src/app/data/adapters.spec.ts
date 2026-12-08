import { afterEach, describe, expect, it, vi } from 'vitest';
import { HttpData, MockData } from './adapters';
import { Context, ViewerData } from './models';
import fixture from '../../../../docs/viewer/demo.json';

const context: Context = { runId: 'demo-2025-01', stationId: '7211B', horizonDays: 1, split: 'test', variable: 'tmax' };
afterEach(() => vi.unstubAllGlobals());

describe('shared adapter contract', () => {
  for (const [name, create] of Object.entries({ mock: () => new MockData(), http: () => new HttpData('/api/v1') })) {
    it(`${name} implements the same types and values`, async () => {
      vi.stubGlobal('fetch', vi.fn(async (url: URL) => {
        const path = url.pathname;
        const payload = path.endsWith('predictions') ? fixture.predictions.find(p => p.context.variable === 'tmax') :
          path.endsWith('evaluation') ? fixture.evaluations.find(e => e.context.variable === 'tmax') : fixture.runs;
        return Response.json(payload);
      }));
      const adapter: ViewerData = create();
      expect((await adapter.listRuns(context)).runs[0].runId).toBe(context.runId);
      const predictions = await adapter.predictions(context);
      expect(predictions.points.some(p => p.observedC === null)).toBe(true);
      expect((await adapter.evaluation(context)).comparisons.some(c => !c.available)).toBe(true);
    });
  }

  it('uses the proposed routes and explicit query context', async () => {
    const request = vi.fn(async (_url: URL) => Response.json(fixture.runs));
    vi.stubGlobal('fetch', request);
    await new HttpData('http://localhost:8080/api/v1/').listRuns(context);
    const url = request.mock.calls[0]?.[0] as unknown as URL;
    expect(url.pathname).toBe('/api/v1/runs');
    expect(Object.fromEntries(url.searchParams)).toEqual({ stationId: '7211B', horizonDays: '1', split: 'test', variable: 'tmax' });
  });

  it('never falls back to demo for HTTP errors, empty results or malformed data', async () => {
    const adapter = new HttpData('/api/v1');
    vi.stubGlobal('fetch', async () => new Response('', { status: 503 }));
    await expect(adapter.listRuns(context)).rejects.toThrow('HTTP 503');
    vi.stubGlobal('fetch', async () => Response.json({ runs: [] }));
    expect(await adapter.listRuns(context)).toEqual({ runs: [] });
    vi.stubGlobal('fetch', async () => Response.json({ runs: [{ runId: 'broken' }] }));
    await expect(adapter.listRuns(context)).rejects.toThrow('Invalid Runs');
  });

  it('rejects a response belonging to a different context', async () => {
    vi.stubGlobal('fetch', async () => Response.json(fixture.predictions.find(p => p.context.variable === 'tmin')));
    await expect(new HttpData('/api/v1').predictions(context)).rejects.toThrow('context');
  });
});
