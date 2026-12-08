import { Component, computed, input } from '@angular/core';
import { Comparison, Evaluation, Model } from './data/models';
import { temperature } from './format';

@Component({ selector: 'gw-evaluation', templateUrl: './evaluation.html' })
export class EvaluationPanel {
  readonly data = input.required<Evaluation>();
  readonly temperature = temperature;
  readonly names: Record<Model, string> = { M0: 'Referencia', M1: 'Modelo térmico', M2: 'Con precipitación' };
  readonly rainComparison = computed(() => this.data().comparisons.find(c => c.model === 'M2' && c.referenceModel === 'M1'));
  readonly maxMae = computed(() => Math.max(1, ...this.data().models.map(m => m.maeC ?? 0)));
  readonly barsComparable = computed(() => {
    const active = this.data().models.filter(m => m.available);
    const anchor = active.find(m => m.model === 'M1');
    return !!anchor && active.length >= 2 && active.every(metric => metric.model === 'M1' ||
      this.data().comparisons.some(c => c.available && c.n === metric.n && c.n === anchor.n &&
        [c.model, c.referenceModel].includes(metric.model) && [c.model, c.referenceModel].includes('M1')));
  });
  reason(comparison: Comparison) {
    if (comparison.available) return 'Comparación pareada válida';
    return { model_unavailable: 'Modelo no disponible', reference_unavailable: 'Referencia no disponible', no_common_observations: 'Sin observaciones comunes' }[comparison.reason];
  }
}
