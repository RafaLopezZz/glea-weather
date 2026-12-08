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

export class HttpData implements ViewerData {
  constructor(private readonly baseUrl: string) {}

  private request(path: string, context: EstimateContext, signal?: AbortSignal, split?: Split) {
    const url = new URL(`${this.baseUrl.replace(/\/$/, '')}${path}`, document.baseURI);
    url.search = new URLSearchParams({
      stationId: context.stationId, horizonDays: String(context.horizonDays),
      ...(split ? { split } : {}), variable: context.variable,
    }).toString();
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
  private checkContext<T extends { context: Context }>(response: T, expected: Context): T {
    if (Object.entries(expected).some(([key, value]) => response.context[key as keyof Context] !== value)) {
      throw new Error('Response context does not match request');
    }
    return response;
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
  private matches(actual: Record<string, unknown>, expected: Context) {
    return Object.entries(expected).every(([key, value]) => actual[key] === value);
  }
}
