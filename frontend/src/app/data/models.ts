export type Variable = 'tmin' | 'tmax';
export type Model = 'M0' | 'M1' | 'M2';
export type Split = 'validation' | 'test';

export interface QueryContext {
  stationId: '7211B';
  horizonDays: 1;
  split: Split;
  variable: Variable;
}
export interface Context extends QueryContext { runId: string }
export interface Period { from: string; to: string }
export interface Run {
  runId: string;
  label: string;
  createdAt: string;
  stationId: '7211B';
  horizonDays: 1;
  splits: Split[];
  variables: Variable[];
}
export interface Runs { runs: Run[] }
export interface Prediction {
  targetDate: string;
  observedC: number | null;
  predictions: { model: Model; predictedC: number | null }[];
}
export interface Predictions { context: Context; period: Period; points: Prediction[] }
export type Metric = {
  model: Model;
} & ({ available: true; n: number; maeC: number; rmseC: number } |
  { available: false; n: 0; maeC: null; rmseC: null });
export type Comparison = {
  model: Model;
  referenceModel: Model;
} & ({ available: true; n: number; modelMaeC: number; referenceMaeC: number; deltaMaeC: number; reason: null } |
  { available: false; n: 0; modelMaeC: null; referenceMaeC: null; deltaMaeC: null;
    reason: 'model_unavailable' | 'reference_unavailable' | 'no_common_observations' });
export interface Evaluation { context: Context; period: Period; models: Metric[]; comparisons: Comparison[] }
export interface ViewerData {
  listRuns(context: QueryContext, signal?: AbortSignal): Promise<Runs>;
  predictions(context: Context, signal?: AbortSignal): Promise<Predictions>;
  evaluation(context: Context, signal?: AbortSignal): Promise<Evaluation>;
}
export interface AppConfig { mode: 'mock' | 'http'; apiBaseUrl: string }
