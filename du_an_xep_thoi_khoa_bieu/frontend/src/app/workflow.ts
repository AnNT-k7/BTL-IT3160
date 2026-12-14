import { pendingList } from './drafts';
import type { State } from './store';

export const FEASIBLE_STATES = new Set(['FEASIBLE_LOCAL', 'FEASIBLE_OPTIMAL', 'FEASIBLE_INCUMBENT']);

/** Navigation readiness is guidance only: the backend still admits and validates every job. */
export function workflow(state: State) {
  const w = state.workspace!;
  const active = !!state.job && ['queued', 'running'].includes(state.job.state);
  const pending = !!state.settingsDraft || pendingList(state.editors, w.id).length > 0;
  const ready = w.data.status === 'READY';
  const result = w.results[w.mode];
  const hasResult = !!result && !['NOT_RUN', 'NO_RESULT', 'NO_DATA', 'INPUT_INVALID'].includes(result.state);
  const status = state.phase === 'offline' ? 'offline'
    : !ready ? (w.data.status === 'INPUT_INVALID' ? 'invalid' : 'empty')
    : active ? 'running'
    : pending ? 'pending'
    : w.mode === 'repair' && w.baseline.status !== 'selected' ? 'baseline'
    : result?.state === 'STALE' ? 'stale'
    : result && FEASIBLE_STATES.has(result.state) ? 'result'
    : result && ['UNSAT', 'TIMEOUT', 'SYSTEM_ERROR', 'CANCELLED'].includes(result.state) ? 'review'
    : 'ready';
  return { active, pending, ready, hasResult, status, preparePath: w.mode === 'repair' ? '/repair' : '/setup' };
}
