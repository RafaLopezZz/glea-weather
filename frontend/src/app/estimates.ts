import { Component, OnDestroy, OnInit, computed, inject, input, signal } from '@angular/core';
import { DATA } from './data/adapters';
import { Estimate, EstimateContext, EstimateModel, Estimates, Variable } from './data/models';
import { shortDate, temperature } from './format';

interface Series {
  variable: Variable;
  latest: Estimate | null;
  history: Estimate[];
  lastAttempt: Estimates['lastAttempt'];
}

@Component({
  selector: 'gw-estimates',
  templateUrl: './estimates.html',
  styleUrl: './estimates.css',
})
export class EstimatesPanel implements OnInit, OnDestroy {
  readonly stationId = input.required<EstimateContext['stationId']>();
  readonly horizonDays = input.required<EstimateContext['horizonDays']>();
  private readonly data = inject(DATA);
  private controller?: AbortController;
  readonly state = signal<'loading' | 'ready' | 'error'>('loading');
  readonly series = signal<Series[]>([]);
  readonly variableNames: Record<Variable, string> = { tmin: 'Tmin', tmax: 'Tmax' };
  readonly temperature = temperature;
  readonly shortDate = shortDate;
  readonly headings = computed(() => [...new Set(this.series().flatMap(({ latest }) => latest ?
    [`Estimación para el ${latest.targetDate} con datos publicados por AEMET hasta el ${latest.dataCutoff} · AEMET publicará el dato real hacia el ${latest.expectedPublication} · No es un pronóstico de mañana`] : []))]);
  readonly lastAttempt = computed(() => {
    let newestEmission = -Infinity;
    let lastAttempt: Estimates['lastAttempt'] = null;
    for (const { latest, history, lastAttempt: attempt } of this.series()) {
      if (latest) newestEmission = Math.max(newestEmission, Date.parse(latest.issuedAt));
      if (history.length) newestEmission = Math.max(newestEmission, Date.parse(history[0].issuedAt));
      if (attempt && (!lastAttempt || Date.parse(attempt.attemptedAt) > Date.parse(lastAttempt.attemptedAt))) {
        lastAttempt = attempt;
      }
    }
    return lastAttempt && Date.parse(lastAttempt.attemptedAt) > newestEmission ? lastAttempt : null;
  });

  ngOnInit() { void this.load(); }
  ngOnDestroy() { this.controller?.abort(); }

  async load() {
    this.controller?.abort();
    const controller = this.controller = new AbortController();
    const { signal } = controller;
    this.state.set('loading');
    try {
      const results = await Promise.all((['tmin', 'tmax'] as const).map(async variable => {
        const context = { stationId: this.stationId(), horizonDays: this.horizonDays(), variable };
        const [latest, { estimates, lastAttempt }] = await Promise.all([
          this.data.latestEstimate(context, signal),
          this.data.listEstimates(context, signal),
        ]);
        const history = [...estimates].sort((a, b) => Date.parse(b.issuedAt) - Date.parse(a.issuedAt));
        return { variable, latest: history.length ? latest : null, history, lastAttempt };
      }));
      if (signal.aborted) return;
      this.series.set(results);
      this.state.set('ready');
    } catch {
      if (signal.aborted) return;
      controller.abort();
      this.state.set('error');
    }
  }

  modelName(model: EstimateModel) {
    return model.model === 'M0' ? 'M0' : model.family === 'ridge' ? 'Ridge-M1' : 'HGB-M1';
  }

  ridge(estimate: Estimate) {
    return estimate.predictions.find(model => model.model === 'M1' && model.family === 'ridge');
  }

  hasExtremeWarning(estimate: Estimate) {
    return estimate.predictions.some(model => model.extremeWarning);
  }

  chart(estimate: Estimate, predictedC: number) {
    const values = estimate.inputs.flatMap(input => input.observedC === null ? [] : [input.observedC]);
    values.push(predictedC);
    const min = Math.floor(Math.min(...values)) - 1;
    const step = Math.max(1, Math.ceil((Math.max(...values) + 1 - min) / 4));
    const y = (value: number) => 144 - (value - min) * 112 / (4 * step);
    const points = estimate.inputs.map((input, i) => ({
      ...input, x: 32 + 42 * i, y: input.observedC === null ? null : y(input.observedC),
    }));
    return {
      points,
      path: points.map((point, i) => point.y === null ? '' :
        `${i && points[i - 1].y !== null ? 'L' : 'M'}${point.x},${point.y}`).join(' '),
      ticks: Array.from({ length: 5 }, (_, i) => ({ value: min + i * step, y: 144 - i * 28 })),
      // L is the seventh input. D is two calendar days later, with no input on D−1.
      estimated: { x: 32 + 42 * (points.length + 1), y: y(predictedC) },
    };
  }
}
