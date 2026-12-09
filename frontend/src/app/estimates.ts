import { Component, OnDestroy, OnInit, computed, inject, input, signal } from '@angular/core';
import { DATA } from './data/adapters';
import { Estimate, EstimateContext, EstimateModel, Estimates, TargetRole, Variable } from './data/models';
import { ROLES, currentEmissions, newestFirst } from './estimate-cards';
import { dayMonth, longDate, temperature } from './format';

interface Series {
  variable: Variable;
  history: Estimate[];
  lastAttempt: Estimates['lastAttempt'];
}

const DAY_MS = 86_400_000;
const Y_STEP = 5;
const PLOT = { left: 40, right: 500, top: 14, bottom: 150 };
const day = (date: string) => Date.parse(`${date}T00:00:00Z`) / DAY_MS;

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
  readonly roleNames: Record<TargetRole, string> = { today: 'Hoy', tomorrow: 'Mañana' };
  readonly temperature = temperature;
  readonly dayMonth = dayMonth;
  readonly longDate = longDate;
  readonly plot = PLOT;

  /** One group per role shown, with the emission of each variable; today before tomorrow. */
  readonly groups = computed(() => ROLES.flatMap(role => {
    const cards = this.series().flatMap(({ variable, history }) =>
      currentEmissions(history).filter(estimate => estimate.targetRole === role).map(estimate => ({ variable, estimate })));
    return cards.length ? [{ role, sentence: cards[0].estimate, cards }] : [];
  }));
  /** One chart per variable with the points estimated for every role shown. */
  readonly charts = computed(() => this.series().flatMap(({ variable, history }) => {
    const shown = currentEmissions(history);
    return shown.length ? [{ variable, ...this.chart(shown) }] : [];
  }));
  readonly lastAttempt = computed(() => {
    let newestEmission = -Infinity;
    let lastAttempt: Estimates['lastAttempt'] = null;
    for (const { history, lastAttempt: attempt } of this.series()) {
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
        const { estimates, lastAttempt } = await this.data.listEstimates(context, signal);
        return { variable, history: newestFirst(estimates), lastAttempt };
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

  roleName(estimate: Estimate) {
    return estimate.targetRole ? this.roleNames[estimate.targetRole] : '—';
  }

  /** Observations L−6…L and each Ridge-M1 estimate at its D, with a bar of ± its typical error. */
  private chart(shown: Estimate[]) {
    const inputs = shown[0].inputs;
    const estimates = shown.flatMap(estimate => {
      const main = this.ridge(estimate);
      return main ? [{ estimate, predictedC: main.predictedC, errorC: main.typicalErrorC }] : [];
    });
    const values = inputs.flatMap(input => input.observedC === null ? [] : [input.observedC])
      .concat(estimates.flatMap(point => [point.predictedC - point.errorC, point.predictedC + point.errorC]));
    const min = Math.floor((Math.min(...values) - 1) / Y_STEP) * Y_STEP;
    const max = Math.max(Math.ceil((Math.max(...values) + 1) / Y_STEP) * Y_STEP, min + Y_STEP);
    const first = day(inputs[0].date);
    const span = Math.max(...shown.map(estimate => day(estimate.targetDate))) - first;
    const x = (date: string) => PLOT.left + (day(date) - first) * (PLOT.right - PLOT.left) / Math.max(span, 1);
    const y = (value: number) => PLOT.bottom - (value - min) * (PLOT.bottom - PLOT.top) / (max - min);
    const points = inputs.map(input => ({ ...input, x: x(input.date), y: input.observedC === null ? null : y(input.observedC) }));
    return {
      points,
      path: points.map((point, i) => point.y === null ? '' :
        `${i && points[i - 1].y !== null ? 'L' : 'M'}${point.x},${point.y}`).join(' '),
      ticks: Array.from({ length: (max - min) / Y_STEP + 1 }, (_, i) => ({ value: min + i * Y_STEP, y: y(min + i * Y_STEP) })),
      // Only L−6, L and each D are labelled; the days between L and D have no data.
      labels: [inputs[0].date, inputs[inputs.length - 1].date].map(date => ({ date, x: x(date) })),
      estimates: estimates.map(point => ({
        ...point, x: x(point.estimate.targetDate), y: y(point.predictedC),
        low: y(point.predictedC - point.errorC), high: y(point.predictedC + point.errorC),
      })),
    };
  }
}
