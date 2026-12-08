import { Component, computed, input, signal } from '@angular/core';
import { Model, Prediction, Predictions } from './data/models';
import { shortDate, temperature } from './format';

@Component({ selector: 'gw-predictions', templateUrl: './predictions.html' })
export class PredictionsPanel {
  readonly data = input.required<Predictions>();
  readonly from = signal('');
  readonly to = signal('');
  readonly model = signal<Model | 'all'>('all');
  readonly selected = signal('');
  readonly temperature = temperature;
  readonly shortDate = shortDate;
  readonly models: Model[] = ['M0', 'M1', 'M2'];
  readonly invalidPeriod = computed(() => (this.from() || this.data().period.from) > (this.to() || this.data().period.to));
  readonly points = computed(() => this.invalidPeriod() ? [] : this.data().points.filter(point =>
    point.targetDate >= (this.from() || this.data().period.from) && point.targetDate <= (this.to() || this.data().period.to)));
  readonly detail = computed(() => this.points().find(point => point.targetDate === this.selected()) ?? this.points()[0]);
  readonly visibleModels = computed(() => this.models.filter(model => this.model() === 'all' || this.model() === model));
  readonly range = computed(() => {
    const values = this.points().flatMap(point => [point.observedC, ...point.predictions.map(p => p.predictedC)])
      .filter((value): value is number => value !== null);
    if (!values.length) return { min: 0, max: 12 };
    const min = Math.floor(Math.min(...values)) - 2;
    const step = Math.max(1, Math.ceil((Math.ceil(Math.max(...values)) + 2 - min) / 4));
    return { min, max: min + step * 4 };
  });
  readonly ticks = computed(() => Array.from({ length: 5 }, (_, i) => this.range().min + (this.range().max - this.range().min) * i / 4));
  readonly availableObservations = computed(() => this.points().filter(p => p.observedC !== null).length);
  readonly chartLabels = computed(() => this.points().filter((_, i, points) => i === 0 || i === points.length - 1 || (i % 4 === 0 && i < points.length - 2)));

  field(event: Event, name: 'from' | 'to') {
    if (event.target instanceof HTMLInputElement) this[name].set(event.target.value);
  }
  chooseModel(event: Event) {
    if (event.target instanceof HTMLSelectElement) {
      const value = event.target.value;
      if (value === 'all' || value === 'M0' || value === 'M1' || value === 'M2') this.model.set(value);
    }
  }
  value(point: Prediction, model: Model) { return point.predictions.find(p => p.model === model)?.predictedC ?? null; }
  error(point: Prediction, model: Model) {
    const predicted = this.value(point, model);
    return predicted === null || point.observedC === null ? null : Math.abs(predicted - point.observedC);
  }
  status(point: Prediction) {
    if (point.observedC === null) return 'Sin observación';
    return this.visibleModels().some(model => this.value(point, model) === null) ? 'Predicción no disponible' : 'Completo';
  }
  x(index: number) { return 56 + index * 710 / Math.max(this.points().length - 1, 1); }
  y(value: number) { return 234 - (value - this.range().min) * 202 / (this.range().max - this.range().min); }
  path(model: Model | 'observed') {
    let active = false;
    return this.points().map((point, index) => {
      const value = model === 'observed' ? point.observedC : this.value(point, model);
      if (value === null) { active = false; return ''; }
      const command = active ? 'L' : 'M';
      active = true;
      return `${command}${this.x(index)},${this.y(value)}`;
    }).join(' ');
  }
}
