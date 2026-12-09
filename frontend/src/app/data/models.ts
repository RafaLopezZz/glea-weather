export type Variable = 'tmin' | 'tmax';
export type Model = 'M0' | 'M1' | 'M2';
export type Split = 'validation' | 'test';

export interface EstimateContext {
  stationId: '7211B';
  horizonDays: 1;
  variable: Variable;
}
export interface QueryContext extends EstimateContext { split: Split }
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
export type EstimateModel = { model: 'M0'; family: null } | { model: 'M1'; family: 'ridge' | 'hgb' };
export type EstimatePrediction = EstimateModel & {
  predictedC: number;
  typicalErrorC: number;
  extremeWarning: boolean;
  modelSha256: string | null;
};
export type TargetRole = 'today' | 'tomorrow';
export interface Estimate {
  context: EstimateContext;
  estimateId: string;
  acquisitionRunId: string;
  trainingRunId: string;
  issuedAt: string;
  dataCutoff: string;
  targetDate: string;
  expectedPublication: string;
  /** k = D − L in calendar days. */
  leadDays: number;
  /** Null only for retrospective emissions issued before contract 1.2.0. */
  targetRole: TargetRole | null;
  referenceModel: 'Ridge-M1';
  inputs: { date: string; observedC: number | null }[];
  predictions: EstimatePrediction[];
  verification: { observedC: number; errors: (EstimateModel & { absErrorC: number })[] } | null;
}
export interface Estimates {
  estimates: Estimate[];
  lastAttempt: {
    attemptedAt: string;
    reason: {
      code: 'missing_input' | 'no_published_data' | 'lead_not_supported' | 'already_observed';
      date: string | null; variable: Variable | null;
    };
    message: string;
  } | null;
}
/** Narrative figure from story-index.schema.json. */
export interface Figure {
  id: string;
  order: number;
  section: string;
  title: string;
  subtitle: string;
  caption: string;
  files: { svg: string; png: string };
  sha256: { svg: string; png: string };
}
export interface FigureIndex { version: 1; figures: Figure[] }
export interface ViewerData {
  listRuns(context: QueryContext, signal?: AbortSignal): Promise<Runs>;
  predictions(context: Context, signal?: AbortSignal): Promise<Predictions>;
  evaluation(context: Context, signal?: AbortSignal): Promise<Evaluation>;
  latestEstimate(context: EstimateContext, signal?: AbortSignal): Promise<Estimate | null>;
  listEstimates(context: EstimateContext, signal?: AbortSignal): Promise<Estimates>;
  figureIndex(signal?: AbortSignal): Promise<FigureIndex>;
  /** URL of a figure file named in the index; throws for any other name. */
  figureUrl(file: string): string;
}
/** Snapshot published by the daily pipeline: when it was generated and the Actions run that produced it. */
export interface Snapshot { generatedAt: string; runId: string; runUrl: string }
export type AppConfig = { mode: 'mock' | 'http'; apiBaseUrl: string } |
  { mode: 'static'; dataBaseUrl: string; snapshot: Snapshot };
