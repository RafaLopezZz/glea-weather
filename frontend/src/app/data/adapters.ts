import { InjectionToken } from '@angular/core';
import { AppConfig, Context, Estimate, EstimateContext, QueryContext, Split, ViewerData } from './models';
import { validate } from './validation';

export const DATA = new InjectionToken<ViewerData>('Viewer data');
export const CONFIG = new InjectionToken<AppConfig>('Viewer configuration');

function checkEstimateContext(estimate: Estimate, { stationId, horizonDays, variable }: EstimateContext) {
  const actual = estimate.context;
  if (actual.stationId !== stationId || actual.horizonDays !== horizonDays || actual.variable !== variable) {
    throw new Error('Response context does not match request');
  }
  return estimate;
}

const RUN_ID = /^[a-z0-9-]{1,64}$/;
const FIGURE_FILE = /^F[1-9][0-9]{0,2}\.(?:svg|png)$/;

/**
 * File that holds an API read in a static snapshot. The layout is the one the Python exporter writes and
 * `--serve` reads (v1/{runId}/{split}/{variable}/…, v1/estimates/{variable}/…), plus the figures in figures/.
 */
export function staticPath(path: string, query: Record<string, string>): string {
  const { stationId, horizonDays, split, variable } = query;
  const exported = stationId === '7211B' && horizonDays === '1' && (variable === 'tmin' || variable === 'tmax');
  const run = /^\/runs\/([^/]+)\/(predictions|evaluation)$/.exec(path);
  if (path === '/runs' && exported && (split === 'validation' || split === 'test')) return 'v1/runs.json';
  if (run && exported && RUN_ID.test(run[1]) && (split === 'validation' || split === 'test')) {
    return `v1/${run[1]}/${split}/${variable}/${run[2]}.json`;
  }
  if (path === '/estimates/latest' && exported) return `v1/estimates/${variable}/latest.json`;
  if (path === '/estimates' && exported) return `v1/estimates/${variable}/history.json`;
  if (path === '/figures') return 'figures/index.json';
  const figure = /^\/figures\/([^/]+)$/.exec(path);
  if (figure && FIGURE_FILE.test(figure[1])) return `figures/${figure[1]}`;
  throw new Error(`No static file for ${path}`);
}

export class HttpData implements ViewerData {
  constructor(protected readonly baseUrl: string) {}

  protected url(path: string, query: Record<string, string>) {
    const url = new URL(`${this.baseUrl.replace(/\/$/, '')}${path}`, document.baseURI);
    url.search = new URLSearchParams(query).toString();
    return url;
  }

  private request(path: string, context: EstimateContext, signal?: AbortSignal, split?: Split) {
    const url = this.url(path, {
      stationId: context.stationId, horizonDays: String(context.horizonDays),
      ...(split ? { split } : {}), variable: context.variable,
    });
    return fetch(url, { signal, headers: { Accept: 'application/json' } });
  }

  private async decode<K extends Parameters<typeof validate>[0]>(schema: K, response: Response) {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return validate(schema, await response.json());
  }

  private async get<K extends 'Runs' | 'Predictions' | 'Evaluation'>(
    schema: K, path: string, context: QueryContext, signal?: AbortSignal,
  ) {
    return this.decode(schema, await this.request(path, context, signal, context.split));
  }

  listRuns(context: QueryContext, signal?: AbortSignal) {
    return this.get('Runs', '/runs', context, signal);
  }
  predictions(context: Context, signal?: AbortSignal) {
    return this.get('Predictions', `/runs/${encodeURIComponent(context.runId)}/predictions`, context, signal)
      .then(result => this.checkContext(result, context));
  }
  evaluation(context: Context, signal?: AbortSignal) {
    return this.get('Evaluation', `/runs/${encodeURIComponent(context.runId)}/evaluation`, context, signal)
      .then(result => this.checkContext(result, context));
  }
  async latestEstimate(context: EstimateContext, signal?: AbortSignal) {
    const response = await this.request('/estimates/latest', context, signal);
    if (response.status === 404) return null;
    return checkEstimateContext(await this.decode('Estimate', response), context);
  }
  async listEstimates(context: EstimateContext, signal?: AbortSignal) {
    const history = await this.decode('Estimates', await this.request('/estimates', context, signal));
    for (const estimate of history.estimates) checkEstimateContext(estimate, context);
    return history;
  }
  async figureIndex(signal?: AbortSignal) {
    return this.decode('FigureIndex', await fetch(this.url('/figures', {}), { signal, headers: { Accept: 'application/json' } }));
  }
  figureUrl(file: string) {
    if (!FIGURE_FILE.test(file)) throw new Error(`Invalid figure file ${file}`);
    return this.url(`/figures/${file}`, {}).href;
  }
  private checkContext<T extends { context: Context }>(response: T, expected: Context): T {
    if (Object.entries(expected).some(([key, value]) => response.context[key as keyof Context] !== value)) {
      throw new Error('Response context does not match request');
    }
    return response;
  }
}

/** Reads a static snapshot: the same validated bodies as HttpData, from files instead of API routes. */
export class StaticData extends HttpData {
  protected override url(path: string, query: Record<string, string>) {
    return new URL(`${this.baseUrl.replace(/\/$/, '')}/${staticPath(path, query)}`, document.baseURI);
  }
  // runs.json holds every exported run; the API filters them by the query context.
  override async listRuns(context: QueryContext, signal?: AbortSignal) {
    const { runs } = await super.listRuns(context, signal);
    return { runs: runs.filter(run => run.stationId === context.stationId && run.horizonDays === context.horizonDays &&
      run.splits.includes(context.split) && run.variables.includes(context.variable)) };
  }
}

export class MockData implements ViewerData {
  // Keep the fixture out of the HTTP bundle path: it is loaded only when mock mode is selected.
  private readonly fixture = import('../../../../docs/viewer/demo.json').then(module => module.default);

  async listRuns(context: QueryContext) {
    const { runs } = validate('Runs', (await this.fixture).runs);
    return { runs: runs.filter(run => run.stationId === context.stationId && run.horizonDays === context.horizonDays &&
      run.splits.includes(context.split) && run.variables.includes(context.variable)) };
  }
  async predictions(context: Context) {
    const item = (await this.fixture).predictions.find(entry => this.matches(entry.context, context));
    if (!item) throw new Error('Run or prediction context not found');
    return structuredClone(validate('Predictions', item));
  }
  async evaluation(context: Context) {
    const item = (await this.fixture).evaluations.find(entry => this.matches(entry.context, context));
    if (!item) throw new Error('Run or evaluation context not found');
    return structuredClone(validate('Evaluation', item));
  }
  async latestEstimate(context: EstimateContext) {
    const { latest } = (await this.fixture).estimates;
    return structuredClone(checkEstimateContext(validate('Estimate', latest[context.variable]), context));
  }
  async listEstimates(context: EstimateContext) {
    const { history } = (await this.fixture).estimates;
    const result = validate('Estimates', history[context.variable]);
    for (const estimate of result.estimates) checkEstimateContext(estimate, context);
    return structuredClone(result);
  }
  private svgs = new Map<string, string>();
  async figureIndex() {
    const { figures } = await this.fixture;
    const index = validate('FigureIndex', structuredClone(figures.index));
    this.svgs = new Map(Object.entries(figures.svg));
    return index;
  }
  // The demo has only SVG files, kept in the fixture and returned as data URLs once the index is read.
  figureUrl(file: string) {
    const svg = this.svgs.get(file);
    if (svg === undefined) throw new Error(`Figure ${file} not in the demo`);
    return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  }
  private matches(actual: Record<string, unknown>, expected: Context) {
    return Object.entries(expected).every(([key, value]) => actual[key] === value);
  }
}
