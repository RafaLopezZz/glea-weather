import { describe, expect, it } from 'vitest';
import { currentEmissions, newestFirst } from './estimate-cards';
import { Estimate, TargetRole } from './data/models';
import { validate } from './data/validation';
import demo from '../../../docs/viewer/demo.json';

const base = validate('Estimate', demo.estimates.history.tmin.estimates[2]);
function emission(id: string, issuedAt: string, role: TargetRole | null, cutoff: string, target: string): Estimate {
  return { ...structuredClone(base), estimateId: id, issuedAt, targetRole: role, dataCutoff: cutoff, targetDate: target };
}
const ids = (estimates: Estimate[]) => estimates.map(estimate => estimate.estimateId);

describe('cards from the estimate history', () => {
  it('shows today and tomorrow when they share L, leaving the first emission without a role out', () => {
    const history = [
      emission('tomorrow', '2026-12-08T20:48:26.122760+00:00', 'tomorrow', '2026-12-05', '2026-12-09'),
      emission('today', '2026-12-08T20:48:25.995255+00:00', 'today', '2026-12-05', '2026-12-08'),
      emission('first', '2026-12-08T17:28:40.059969+00:00', null, '2026-12-05', '2026-12-07'),
    ];
    expect(ids(currentEmissions(history))).toEqual(['today', 'tomorrow']);
  });

  it('shows only the most recent role when the other one has an older L', () => {
    const history = [
      emission('today-9', '2026-12-09T09:00:00Z', 'today', '2026-12-06', '2026-12-09'),
      emission('today-8', '2026-12-08T09:00:00Z', 'today', '2026-12-05', '2026-12-08'),
      emission('tomorrow-8', '2026-12-08T09:00:00Z', 'tomorrow', '2026-12-05', '2026-12-09'),
    ];
    expect(ids(currentEmissions(history))).toEqual(['today-9']);
  });

  it('keeps tomorrow alone when it is the most recent and today did not reach its L', () => {
    const history = [
      emission('today-8', '2026-12-08T09:00:00Z', 'today', '2026-12-05', '2026-12-08'),
      emission('tomorrow-9', '2026-12-08T10:00:00Z', 'tomorrow', '2026-12-06', '2026-12-09'),
    ];
    expect(ids(currentEmissions(history))).toEqual(['tomorrow-9']);
  });

  it('uses each role\'s most recent emission, whatever the order received', () => {
    const history = [
      emission('today-old', '2026-12-07T09:00:00Z', 'today', '2026-12-04', '2026-12-07'),
      emission('tomorrow', '2026-12-08T09:00:00Z', 'tomorrow', '2026-12-05', '2026-12-09'),
      emission('today', '2026-12-08T09:00:00Z', 'today', '2026-12-05', '2026-12-08'),
    ];
    expect(ids(currentEmissions(history))).toEqual(['today', 'tomorrow']);
    expect(ids(newestFirst(history))).toEqual(['today', 'tomorrow', 'today-old']);
  });

  it('ignores a newer emission without a role, and its L, when choosing the reference emission', () => {
    const history = [
      emission('first', '2026-12-09T09:00:00Z', null, '2026-12-06', '2026-12-08'),
      emission('today', '2026-12-08T09:00:00Z', 'today', '2026-12-05', '2026-12-08'),
      emission('tomorrow', '2026-12-08T09:00:00Z', 'tomorrow', '2026-12-05', '2026-12-09'),
    ];
    expect(ids(currentEmissions(history))).toEqual(['today', 'tomorrow']);
  });

  it('shows no card when the history has only emissions without a role, or none', () => {
    expect(currentEmissions([emission('first', '2026-12-08T17:28:40Z', null, '2026-12-05', '2026-12-07')])).toEqual([]);
    expect(currentEmissions([])).toEqual([]);
  });
});
