import { Estimate, TargetRole } from './data/models';

export const ROLES: TargetRole[] = ['today', 'tomorrow'];

/** Most recent issuance first; on an issuedAt tie, today first, as the exporter orders the history. */
export function newestFirst(estimates: Estimate[]): Estimate[] {
  return [...estimates].sort((a, b) => Date.parse(b.issuedAt) - Date.parse(a.issuedAt) ||
    Number(b.targetRole === 'today') - Number(a.targetRole === 'today'));
}

/**
 * Emissions shown as cards: for each role, its most recent emission, only if it shares the data cut-off L of
 * the most recent emission with a role. Retrospective emissions without a role appear only in the history.
 */
export function currentEmissions(history: Estimate[]): Estimate[] {
  const withRole = newestFirst(history).filter(estimate => estimate.targetRole !== null);
  const newest = withRole[0];
  if (!newest) return [];
  return ROLES.flatMap(role => {
    const latest = withRole.find(estimate => estimate.targetRole === role);
    return latest && latest.dataCutoff === newest.dataCutoff ? [latest] : [];
  });
}
