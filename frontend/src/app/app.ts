import { Component, OnDestroy, inject, signal } from '@angular/core';
import { CONFIG, DATA } from './data/adapters';
import { Context, Evaluation, Predictions, Run, Split, Variable } from './data/models';
import { longDate, madridDate } from './format';
import { PredictionsPanel } from './predictions';
import { EvaluationPanel } from './evaluation';
import { EstimatesPanel } from './estimates';
import { ResultsPanel } from './results';

@Component({
  selector: 'gw-app',
  imports: [PredictionsPanel, EvaluationPanel, ResultsPanel, EstimatesPanel],
  templateUrl: './app.html',
})
export class App implements OnDestroy {
  readonly config = inject(CONFIG);
  readonly snapshot = () => this.config.mode === 'static' ? this.config.snapshot : null;
  readonly longDate = longDate;
  readonly madridDate = madridDate;
  private readonly data = inject(DATA);
  readonly view = signal<'predictions' | 'evaluation' | 'results' | 'estimates'>('predictions');
  readonly context = signal<Context>({ runId: '', stationId: '7211B', horizonDays: 1, split: 'test', variable: 'tmax' });
  readonly runs = signal<Run[]>([]);
  readonly predictions = signal<Predictions | null>(null);
  readonly evaluation = signal<Evaluation | null>(null);
  readonly state = signal<'loading' | 'ready' | 'empty' | 'error'>('loading');
  private controller?: AbortController;
  private request = 0;

  constructor() { void this.load(); }
  ngOnDestroy() { this.controller?.abort(); }

  async load() {
    const request = ++this.request;
    this.controller?.abort();
    this.controller = new AbortController();
    const signal = this.controller.signal;
    this.state.set('loading');
    this.predictions.set(null);
    this.evaluation.set(null);
    try {
      const context = this.context();
      const { runs } = await this.data.listRuns(context, signal);
      if (request !== this.request) return;
      this.runs.set(runs);
      if (!runs.length) {
        this.context.set({ ...context, runId: '' });
        this.state.set('empty');
        return;
      }
      const run = runs.find(run => run.runId === context.runId) ?? runs[0];
      const selected: Context = { ...context, runId: run.runId };
      this.context.set(selected);
      const [predictions, evaluation] = await Promise.all([
        this.data.predictions(selected, signal), this.data.evaluation(selected, signal),
      ]);
      if (request !== this.request) return;
      this.predictions.set(predictions);
      this.evaluation.set(evaluation);
      this.state.set('ready');
    } catch {
      if (request === this.request) this.state.set('error');
    }
  }

  change(event: Event, field: 'runId' | 'split' | 'variable') {
    const value = event.target instanceof HTMLSelectElement ? event.target.value : '';
    if (field === 'variable' && value !== 'tmin' && value !== 'tmax') return;
    if (field === 'split' && value !== 'validation' && value !== 'test') return;
    this.context.update(context => ({ ...context, [field]: value as Variable | Split | string }));
    void this.load();
  }
}
