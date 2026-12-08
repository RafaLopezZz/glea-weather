import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import Ajv2020 from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
const api = read('../../docs/viewer/openapi-v1.json');
const demo = read('../../docs/viewer/demo.json');
const ajv = new Ajv2020({ allErrors: true });
ajv.addKeyword('components');
addFormats(ajv);
const schema = name => ({ ...api.components.schemas[name], components: api.components });

for (const [name, values] of Object.entries({ Runs: [demo.runs], Predictions: demo.predictions, Evaluation: demo.evaluations })) {
  test(`demo satisfies ${name}`, () => {
    const validate = ajv.compile(schema(name));
    for (const value of values) assert.ok(validate(value), JSON.stringify(validate.errors));
  });
}

test('contract rejects timestamps, missing context, negative N and unavailable metrics as zero', () => {
  const predictions = ajv.compile(schema('Predictions'));
  const broken = structuredClone(demo.predictions[0]);
  broken.points[0].targetDate += 'T00:00:00Z';
  assert.equal(predictions(broken), false);
  broken.points[0].targetDate = demo.predictions[0].points[0].targetDate;
  delete broken.context.stationId;
  assert.equal(predictions(broken), false);
  const evaluation = ajv.compile(schema('Evaluation'));
  const invalid = structuredClone(demo.evaluations[0]);
  invalid.models[0].n = -1;
  assert.equal(evaluation(invalid), false);
  const unavailable = structuredClone(demo.evaluations.find(e => e.context.variable === 'tmax'));
  unavailable.models.find(m => !m.available).maeC = 0;
  assert.equal(evaluation(unavailable), false);
});

test('model identities are unique and zero delta is valid', () => {
  const predictions = ajv.compile(schema('Predictions'));
  const duplicate = structuredClone(demo.predictions[0]);
  duplicate.points[0].predictions[1].model = 'M0';
  assert.equal(predictions(duplicate), false);
  const evaluation = ajv.compile(schema('Evaluation'));
  const zero = demo.evaluations.find(e => e.context.variable === 'tmin');
  assert.ok(evaluation(zero));
  assert.equal(zero.comparisons.find(c => c.model === 'M2').deltaMaeC, 0);
});

test('evaluation describes full split and reproduces metrics and paired denominators', () => {
  for (const evaluation of demo.evaluations) {
    const prediction = demo.predictions.find(p => p.context.variable === evaluation.context.variable && p.context.split === evaluation.context.split);
    assert.deepEqual(evaluation.period, prediction.period);
    assert.ok(evaluation.period.from <= evaluation.period.to);
    const dates = prediction.points.map(p => p.targetDate);
    assert.equal(new Set(dates).size, dates.length);
    assert.deepEqual(dates, [...dates].sort());
    assert.ok(dates.every(date => date >= evaluation.period.from && date <= evaluation.period.to));
    for (const metric of evaluation.models) {
      const errors = prediction.points.filter(p => p.observedC !== null)
        .flatMap(p => p.predictions.filter(m => m.model === metric.model && m.predictedC !== null)
          .map(m => Math.abs(m.predictedC - p.observedC)));
      assert.equal(metric.n, errors.length);
      if (metric.available) {
        assert.ok(Math.abs(metric.maeC - errors.reduce((a,b) => a+b, 0) / errors.length) < 1e-8);
        assert.ok(Math.abs(metric.rmseC - Math.sqrt(errors.reduce((a,b) => a+b*b, 0) / errors.length)) < 1e-8);
      }
    }
    for (const comparison of evaluation.comparisons.filter(c => c.available)) {
      const paired = prediction.points.filter(p => p.observedC !== null &&
        [comparison.model, comparison.referenceModel].every(model => p.predictions.some(m => m.model === model && m.predictedC !== null)));
      assert.equal(comparison.n, paired.length);
      const mae = model => paired.reduce((sum,p) => sum + Math.abs(p.predictions.find(m => m.model === model).predictedC - p.observedC), 0) / paired.length;
      assert.ok(Math.abs(comparison.modelMaeC - mae(comparison.model)) < 1e-8);
      assert.ok(Math.abs(comparison.referenceMaeC - mae(comparison.referenceModel)) < 1e-8);
      assert.ok(Math.abs(comparison.deltaMaeC - (mae(comparison.model) - mae(comparison.referenceModel))) < 1e-8);
    }
  }
});
