import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../src/app/App';
import { StoreProvider, useStore } from '../src/app/store';
import { t } from '../src/copy/t';
import type { Mode, ResultView, Workspace } from '../src/types/api';

let current: Workspace;
const mocks = vi.hoisted(() => ({ result: vi.fn() }));
vi.mock('../src/api/client', async (original) => ({
  ...await original<typeof import('../src/api/client')>(),
  api: {
    createWorkspace: async () => ({ workspace_token: 'test-token', workspace: structuredClone(current) }),
    workspace: async () => structuredClone(current),
    result: (...args: unknown[]) => mocks.result(...args),
    table: async () => ({ columns: ['session_id'], rows: [['S1']], total: 1 }),
    setMode: async (_rev: number, mode: Mode) => {
      current = { ...current, mode, revision: current.revision + 1 };
      return structuredClone(current);
    },
  },
}));

function workspace(mode: Mode = 'fresh'): Workspace {
  return {
    id: 'workflow-test', server_epoch: 'e', revision: 1, mode, source: 'demo', status: 'READY',
    data: { status: 'READY', reason: null, issues: [], files: [], required: [], optional: [], clamped: null, generation: 1,
      summary: { sessions: 3, rooms: 2, teachers: 2, groups: 2, days: 2, periods: 4 },
      dims: { days: ['T2', 'T3'], periods_per_day: 4, session_ids: ['S1', 'S2', 'S3'], teacher_ids: ['T1', 'T2'], room_ids: ['R1', 'R2'] } },
    settings: { weights: { late_periods: 1, student_gaps: 1, preference_penalty: 1 },
      fresh: { limit: 10, optimize: false, improve_limit: 0 }, repair: { limit: 10, costs: { day: 3, period: 2, room: 1 } } },
    edits: { count: 0, availability: [], sizes: [], outages: [], locks: [], lock_candidates: [], lock_origin: 'fresh', lock_stale: false },
    baseline: { status: 'none', source: null, stale: false, count: 0, removed: [], added: [], valid: null, dataset_available: false, diagnosis: null },
    fingerprints: { fresh: 'fresh-hash', repair: 'repair-hash' }, active_job_id: null, results: {}, reset_notice: false, expires_at: '2099-01-01T00:00:00Z',
  };
}

function result(mode: Mode = 'fresh'): ResultView {
  return {
    mode, state: 'FEASIBLE_LOCAL', result_id: 'result-1', reference: null, stale_parts: [], solver_status: 'FEASIBLE',
    proof: null, elapsed: 0.1, schedule: { days: ['T2', 'T3'], periods_per_day: 4, previous_records: null,
      records: [1, 2, 3].map((n) => ({ session_id: `S${n}`, course_id: 'AI', teacher_id: n === 3 ? 'T2' : 'T1',
        group_id: n === 3 ? 'G2' : 'G1', day: 'T2', start_period: n, duration: 1,
        room_id: n === 3 ? 'R2' : 'R1', locked: false, changed: false })) },
    quality: { late: 0, gaps: 0, preference: 1, total: 1 }, improvement: null, previous_utility: null,
    changes: null, costs: null, formula_risk: false, diagnosis: null, suggestions: null,
  };
}

function RefreshForTest() {
  const { refresh } = useStore();
  return <button onClick={() => void refresh()}>refresh-test</button>;
}

async function open(path: string) {
  render(<MemoryRouter initialEntries={[path]}><StoreProvider><App /><RefreshForTest /></StoreProvider></MemoryRouter>);
  await screen.findByRole('navigation', { name: t('nav.label') });
}

beforeEach(() => {
  current = workspace();
  mocks.result.mockReset().mockResolvedValue(result());
  sessionStorage.clear();
  window.scrollTo = () => {};
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('task-specific guided workflow', () => {
  it('accepts benchmark uploads and keeps UD2 in fresh mode', async () => {
    current.data.formulation = 'ud2';
    await open('/data');
    expect((screen.getByRole('radio', { name: t('task.repair') }) as HTMLInputElement).disabled).toBe(true);
    const file = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(file.accept).toContain('.ectt');
    expect(screen.getByText(t('ud2.help'))).toBeTruthy();
  });

  it('keeps benchmark weights fixed while retaining time and optimization settings', async () => {
    current.data.formulation = 'ud2';
    await open('/setup');
    expect(screen.getByText(t('ud2.fixed'))).toBeTruthy();
    expect(screen.queryByText(t('settings.weight.late'))).toBeNull();
    expect(screen.queryByText(t('settings.hard.help'))).toBeNull();
    expect((screen.getByRole('spinbutton') as HTMLInputElement).value).toBe('10');
  });

  it('shows UD2 penalties and filters lectures by each overlapping curriculum', async () => {
    current.data.formulation = 'ud2';
    const ud2 = result();
    ud2.quality = { late: 0, gaps: 0, preference: 0, total: 14, formulation: 'ud2',
      room_capacity: 3, room_stability: 2, min_working_days: 1, isolated_lectures: 2 };
    ud2.schedule!.records[0].curriculum_ids = ['C1', 'C2'];
    ud2.schedule!.records[1].curriculum_ids = ['C1'];
    ud2.schedule!.records[2].curriculum_ids = ['C2'];
    mocks.result.mockResolvedValue(ud2);
    await open('/results');
    await screen.findByText(t('ud2.days'));
    expect(screen.queryByText(t('metric.late'))).toBeNull();
    expect(screen.queryByRole('button', { name: t('screen.results.to_repair') })).toBeNull();
    fireEvent.change(screen.getByLabelText(t('view.layout')), { target: { value: 'list' } });
    fireEvent.change(screen.getByLabelText(t('view.by')), { target: { value: 'group' } });
    fireEvent.change(screen.getByLabelText(t('view.choose')), { target: { value: 'C2' } });
    expect(screen.getAllByRole('row')).toHaveLength(3); // S1 and S3; S1 is not duplicated.
  });

  it('locks incomplete steps and explains the prerequisite without navigating away', async () => {
    current.data.status = 'NO_DATA'; current.data.summary = null;
    current.results.fresh = { result_id: null, state: 'NOT_RUN' };
    await open('/data');
    const nav = screen.getByRole('navigation');
    expect(within(nav).getAllByRole('link')).toHaveLength(3);
    const setup = within(nav).getByRole('link', { name: t('nav.setup') });
    expect(setup.getAttribute('aria-disabled')).toBe('true');
    expect(within(nav).getByRole('link', { name: t('nav.results') }).getAttribute('aria-disabled')).toBe('true');
    fireEvent.click(setup);
    expect(screen.getByRole('heading', { level: 1, name: t('screen.data.title') })).toBeTruthy();
    expect(screen.getByText(t('screen.flow.need_data'))).toBeTruthy();
  });

  it('switches the route and sample choice to repair while preserving the loaded dataset', async () => {
    await open('/data');
    fireEvent.click(screen.getByRole('radio', { name: t('task.repair') }));
    await screen.findByRole('link', { name: t('nav.repair') });
    expect(screen.queryByRole('link', { name: t('nav.setup') })).toBeNull();
    expect(screen.queryByRole('button', { name: t('data.sample.demo') })).toBeNull();
    expect(screen.getByRole('button', { name: t('data.sample.repair') })).toBeTruthy();
    expect(current.source).toBe('demo'); // a task change never substitutes data
    fireEvent.click(screen.getByRole('link', { name: t('nav.repair') }));
    await screen.findByRole('heading', { level: 1, name: t('screen.repair.title') });
    expect((screen.getByRole('button', { name: t('web.repair.run') }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('sends a repair deep link to the correct preparation page rather than fresh settings', async () => {
    current = workspace('repair');
    await open('/setup');
    await screen.findByRole('heading', { level: 1, name: t('screen.repair.title') });
    expect(screen.queryByRole('link', { name: t('nav.setup') })).toBeNull();
  });

  it('returns a repair result to repair, with its baseline preserved', async () => {
    current = workspace('repair');
    current.baseline = { ...current.baseline, status: 'selected', source: 'upload', count: 3, valid: true };
    current.results.repair = { result_id: 'result-1', state: 'FEASIBLE_LOCAL' };
    mocks.result.mockResolvedValue(result('repair'));
    await open('/results');
    fireEvent.click(await screen.findByRole('button', { name: t('screen.flow.repair_again') }));
    await screen.findByRole('heading', { level: 1, name: t('screen.repair.title') });
    expect(current.baseline.count).toBe(3);
    expect((screen.getByRole('button', { name: t('web.repair.run') }) as HTMLButtonElement).disabled).toBe(false);
  });

  it('filters the list by the selected entity and restores the full list explicitly', async () => {
    await open('/results');
    await screen.findByRole('table');
    fireEvent.change(screen.getByLabelText(t('view.layout')), { target: { value: 'list' } });
    expect(screen.getAllByRole('row')).toHaveLength(4);
    fireEvent.change(screen.getByLabelText(t('view.choose')), { target: { value: 'R2' } });
    expect(screen.getAllByRole('row')).toHaveLength(2);
    expect(screen.getByRole('cell', { name: 'S3' })).toBeTruthy();
    fireEvent.change(screen.getByLabelText(t('view.choose')), { target: { value: '' } });
    expect(screen.getAllByRole('row')).toHaveLength(4);
  });

  it('hides the previous schedule and export immediately while a new revision is being fetched', async () => {
    await open('/results');
    await screen.findByRole('table');
    let resolve!: (value: ResultView) => void;
    mocks.result.mockImplementationOnce(() => new Promise<ResultView>((done) => { resolve = done; }));
    current.revision += 1;
    current.results.fresh = { result_id: 'result-1', state: 'STALE' };
    fireEvent.click(screen.getByRole('button', { name: 'refresh-test' }));
    await waitFor(() => expect(screen.queryByRole('table')).toBeNull());
    expect(screen.queryByRole('button', { name: t('export.safe_button') })).toBeNull();
    await act(async () => resolve({ ...result(), state: 'STALE', schedule: null, quality: null, stale_parts: ['settings'] }));
    await screen.findByRole('heading', { name: t('outcome.STALE.title') });
    expect(screen.queryByRole('table')).toBeNull();
  });

  it('offers an actual retry when loading results fails', async () => {
    mocks.result.mockRejectedValueOnce(new Error('offline'));
    await open('/results');
    fireEvent.click(await screen.findByRole('button', { name: t('web.data.action.retry') }));
    await screen.findByRole('table');
    expect(mocks.result).toHaveBeenCalledTimes(2);
  });

  it('starts a newly created workspace at Data even when the previous page was Results', async () => {
    await open('/results');
    await screen.findByRole('table');
    current = workspace(); current.id = 'new-workspace'; current.data.status = 'NO_DATA';
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    fireEvent.click(screen.getByRole('button', { name: t('web.workspace.new') }));
    await screen.findByRole('heading', { level: 1, name: t('screen.data.title') });
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.getByRole('link', { name: t('nav.setup') }).getAttribute('aria-disabled')).toBe('true');
  });
});
