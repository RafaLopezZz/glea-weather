import { afterEach, describe, expect, it, vi } from 'vitest';
import demo from '../../../../docs/viewer/demo.json';
import { HttpData, MockData, StaticData } from './adapters';

const index = demo.figures.index;
afterEach(() => vi.unstubAllGlobals());

describe('figure adapters', () => {
  it('HTTP reads /figures and points each figure at /figures/{file}', async () => {
    const request = vi.fn(async (_url: URL) => Response.json(index));
    vi.stubGlobal('fetch', request);
    const adapter = new HttpData('http://localhost:8080/api/v1/');
    expect(await adapter.figureIndex()).toEqual(index);
    const url = request.mock.calls[0][0] as URL;
    expect(url.href).toBe('http://localhost:8080/api/v1/figures');
    expect(adapter.figureUrl('F1.svg')).toBe('http://localhost:8080/api/v1/figures/F1.svg');
  });

  it('static reads figures/index.json and the files next to it', async () => {
    const request = vi.fn(async (_url: URL) => Response.json(index));
    vi.stubGlobal('fetch', request);
    const adapter = new StaticData('data');
    expect(await adapter.figureIndex()).toEqual(index);
    expect((request.mock.calls[0][0] as URL).pathname).toBe('/data/figures/index.json');
    expect(new URL(adapter.figureUrl('F7.svg')).pathname).toBe('/data/figures/F7.svg');
  });

  it('mock serves the simulated index and its SVGs without any request', async () => {
    const request = vi.fn();
    vi.stubGlobal('fetch', request);
    const adapter = new MockData();
    expect(await adapter.figureIndex()).toEqual(index);
    await adapter.figureIndex();
    const url = adapter.figureUrl('F2.svg');
    expect(url.startsWith('data:image/svg+xml')).toBe(true);
    expect(decodeURIComponent(url.slice(url.indexOf(',') + 1))).toBe(demo.figures.svg['F2.svg']);
    expect(() => adapter.figureUrl('F9.svg')).toThrow();
    expect(request).not.toHaveBeenCalled();
  });

  it.each([
    ['HTTP', () => new HttpData('/api/v1')],
    ['static', () => new StaticData('data')],
  ])('%s rejects file names outside the figure whitelist', (_, create) => {
    for (const file of ['../F1.svg', 'F1.gif', 'index.json', 'F0.svg', 'F1.svg/x']) {
      expect(() => create().figureUrl(file)).toThrow();
    }
  });

  it.each([
    ['an index of another version', { ...index, version: 2 }],
    ['a figure without caption', { version: 1, figures: [{ ...index.figures[0], caption: '' }] }],
    ['a figure with a path as its file', { version: 1, figures: [{ ...index.figures[0], files: { svg: '../x.svg', png: 'F1.png' } }] }],
  ])('rejects %s', async (_, body) => {
    vi.stubGlobal('fetch', async () => Response.json(body));
    await expect(new HttpData('/api/v1').figureIndex()).rejects.toThrow('Invalid FigureIndex');
    await expect(new StaticData('data').figureIndex()).rejects.toThrow('Invalid FigureIndex');
  });

  it('fails on an HTTP error instead of showing an empty tab', async () => {
    vi.stubGlobal('fetch', async () => new Response('', { status: 404 }));
    await expect(new HttpData('/api/v1').figureIndex()).rejects.toThrow('HTTP 404');
  });
});
