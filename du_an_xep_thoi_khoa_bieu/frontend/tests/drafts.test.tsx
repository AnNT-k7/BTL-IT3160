/**
 * R08: incident drafts are bound to (editor, target), survive target/editor/route switches,
 * block Run while any is pending, and Apply/Discard touch only the shown one. The real store,
 * App routes, Setup page and editor are rendered; only the HTTP client is replaced.
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../src/app/App';
import { StoreProvider } from '../src/app/store';
import { t } from '../src/copy/t';
import type { EditOp, Workspace } from '../src/types/api';

const SIZES: Record<string, number> = { S04: 35, S06: 40 };

function workspace(revision: number): Workspace {
  return {
    id: 'w1', server_epoch: 'e1', revision, mode: 'fresh', source: 'upload', status: 'READY',
    data: {
      status: dataStatus, reason: null, issues: [], files: [], required: [], optional: [], summary: null, clamped: null,
      generation,
      dims: { days: ['T2', 'T3'], periods_per_day: 4, room_ids: ['P01', 'P02'], teacher_ids: ['GV1'], session_ids: ['S04', 'S06'] },
    },
    settings: { weights: { late_periods: 1, student_gaps: 1, preference_penalty: 1 },
      fresh: { limit: savedLimit, optimize: false, improve_limit: 0 }, repair: { limit: 10, costs: { day: 1, period: 1, room: 1 } } },
    edits: { count: 0, availability: [], sizes: [], outages: [], locks: [], lock_candidates: [], lock_origin: 'fresh', lock_stale: false },
    baseline: { status: 'none' }, fingerprints: { fresh: 'f'.repeat(64), repair: null }, active_job_id: null,
    results: {}, reset_notice: false, expires_at: '2099-01-01T00:00:00Z',
  } as unknown as Workspace;
}

const calls: EditOp[][] = [];
let revision = 1;
let generation = 1;
let savedLimit = 10;
let dataStatus: 'READY' | 'INPUT_INVALID' = 'READY';

vi.mock('../src/api/client', async (importOriginal) => {
  const real = await importOriginal<typeof import('../src/api/client')>();
  return {
    ...real,
    api: {
      createWorkspace: async () => ({ workspace_token: 'tok', workspace: workspace(revision) }),
      workspace: async () => workspace(revision),
      result: async () => { throw new real.ApiError(500, { code: 'internal', message_vi: 'x' }, {}, null); },
      table: async (_kind: string, q: string) => ({ columns: ['session_id', 'size'], rows: [[q, String(SIZES[q])]], total: 1 }),
      upload: async () => { revision += 1; return workspace(revision); },
      edits: async (_rev: number, ops: EditOp[]) => {
        calls.push(ops);
        revision += 1;
        return workspace(revision);
      },
    },
  };
});

function sizeInput() {
  return screen.getByLabelText(t('incident.size_value')) as HTMLInputElement;
}
function sessionSelect() {
  return screen.getByLabelText(t('view.session')) as HTMLSelectElement;
}
function runButton() {
  return screen.getByRole('button', { name: t('run.fresh') }) as HTMLButtonElement;
}
async function chooseEditor(label: string) {
  fireEvent.click(screen.getByRole('radio', { name: t(label) }));
}
async function selectSession(id: string) {
  fireEvent.change(sessionSelect(), { target: { value: id } });
  await waitFor(() => expect(sizeInput().value).toBe(String(SIZES[id] ?? '')));
}
function pendingNotice() {
  return screen.queryByText((_, el) => el?.tagName === 'SPAN' && !!el.textContent?.startsWith(t('nav.drafts.pending')));
}

async function renderSetup() {
  render(
    <MemoryRouter initialEntries={['/setup']}>
      <StoreProvider><App /></StoreProvider>
    </MemoryRouter>,
  );
  await screen.findByRole('heading', { level: 1, name: t('screen.setup.title') });
}

beforeEach(() => {
  calls.length = 0;
  revision = 1;
  generation = 1;
  savedLimit = 10;
  dataStatus = 'READY';
  window.scrollTo = () => {};
});
afterEach(cleanup);

describe('incident drafts (R08)', () => {
  it('selecting a target or preloading its size is not a pending change', async () => {
    await renderSetup();
    await chooseEditor('incident.size');
    await selectSession('S04');
    expect(runButton().disabled).toBe(false);
    expect(pendingNotice()).toBeNull();
    await chooseEditor('incident.availability');
    expect(runButton().disabled).toBe(false);
  });

  it('keeps typed values per entity across entity, editor and route switches', async () => {
    await renderSetup();
    await chooseEditor('incident.size');
    await selectSession('S04');
    fireEvent.change(sizeInput(), { target: { value: '99' } }); // typed, no Enter, no Apply
    expect(runButton().disabled).toBe(true);

    await selectSession('S06');
    expect(sizeInput().value).toBe('40');
    fireEvent.change(sessionSelect(), { target: { value: 'S04' } });
    expect(sizeInput().value).toBe('99');

    await chooseEditor('incident.outage'); // switch editor while S04 is pending
    expect(screen.queryByLabelText(t('incident.size_value'))).toBeNull(); // one visible form
    expect(runButton().disabled).toBe(true);

    fireEvent.click(screen.getByRole('link', { name: t('nav.results') }));
    await screen.findByRole('heading', { level: 1, name: t('screen.results.title') }).catch(() => undefined);
    fireEvent.click(screen.getByRole('link', { name: t('nav.setup') }));
    await screen.findByRole('heading', { level: 1, name: t('screen.setup.title') });
    expect(runButton().disabled).toBe(true);
    await chooseEditor('incident.size');
    expect(sessionSelect().value).toBe('S04');
    expect(sizeInput().value).toBe('99');
    expect(calls).toHaveLength(0); // nothing was applied silently
  });

  it('applies and discards only the shown draft', async () => {
    await renderSetup();
    await chooseEditor('incident.size');
    await selectSession('S04');
    fireEvent.change(sizeInput(), { target: { value: '99' } });
    await chooseEditor('incident.outage');
    const periods = screen.getByRole('group', { name: t('view.period') });
    fireEvent.click(within(periods).getByLabelText('2'));
    expect(pendingNotice()?.querySelectorAll('button')).toHaveLength(2);

    fireEvent.click(screen.getByRole('button', { name: t('web.editor.discard') })); // outage only
    expect(pendingNotice()?.querySelectorAll('button')).toHaveLength(1);
    expect(runButton().disabled).toBe(true);

    await chooseEditor('incident.size');
    expect(sizeInput().value).toBe('99');
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: t('web.editor.apply') })); });
    await waitFor(() => expect(calls).toEqual([[{ op: 'size_set', session_id: 'S04', size: 99 }]]));
    await waitFor(() => expect(runButton().disabled).toBe(false));
    expect(pendingNotice()).toBeNull();
  });

  it('returning a value to its base clears the pending draft', async () => {
    await renderSetup();
    await chooseEditor('incident.size');
    await selectSession('S06');
    fireEvent.change(sizeInput(), { target: { value: '41' } });
    expect(runButton().disabled).toBe(true);
    fireEvent.change(sizeInput(), { target: { value: '40' } });
    expect(runButton().disabled).toBe(false);
  });

  it('opening a pending draft from the list shows that target', async () => {
    await renderSetup();
    await chooseEditor('incident.size');
    await selectSession('S04');
    fireEvent.change(sizeInput(), { target: { value: '77' } });
    await selectSession('S06');
    await chooseEditor('incident.lock');
    fireEvent.click(within(pendingNotice() as HTMLElement).getByRole('button'));
    expect(sessionSelect().value).toBe('S04');
    expect(sizeInput().value).toBe('77');
  });

  it('a re-upload that commits a different dataset (same source) drops typed drafts; same data keeps them', async () => {
    await renderSetup();
    await chooseEditor('incident.size');
    await selectSession('S04');
    fireEvent.change(sizeInput(), { target: { value: '99' } });
    const upload = async () => {
      fireEvent.click(screen.getByRole('link', { name: t('nav.data') }));
      const input = await waitFor(() => document.querySelector('input[type=file]') as HTMLInputElement);
      const file = new File(['room_id,capacity,room_type\n'], 'rooms.csv', { type: 'text/csv' });
      await act(async () => { fireEvent.change(input, { target: { files: [file] } }); });
      fireEvent.click(screen.getByRole('link', { name: t('nav.setup') }));
      await screen.findByRole('heading', { level: 1, name: t('screen.setup.title') });
    };
    await upload(); // identical bytes: backend keeps the dataset generation
    expect(runButton().disabled).toBe(true);
    generation = 2; // changed bytes: backend commits a new dataset generation
    await upload();
    await waitFor(() => expect(runButton().disabled).toBe(false));
    expect(pendingNotice()).toBeNull();
    expect(calls).toHaveLength(0);
  });
});

describe('settings draft and dataset identity', () => {
  function limitInput() {
    return screen.getByLabelText(t('settings.time_limit'), { exact: false }) as HTMLInputElement;
  }
  async function uploadOnce() {
    fireEvent.click(screen.getByRole('link', { name: t('nav.data') }));
    const input = await waitFor(() => document.querySelector('input[type=file]') as HTMLInputElement);
    const file = new File(['x'], 'config.json', { type: 'application/json' });
    await act(async () => { fireEvent.change(input, { target: { files: [file] } }); });
  }
  async function backToSetup() {
    fireEvent.click(screen.getByRole('link', { name: t('nav.setup') }));
    await screen.findByRole('heading', { level: 1, name: t('screen.setup.title') });
  }

  it('keeps an unsaved limit across routes, rejected and identical uploads; drops it for a new dataset', async () => {
    await renderSetup();
    fireEvent.change(limitInput(), { target: { value: '7' } }); // typed, not saved
    expect(runButton().disabled).toBe(true);

    fireEvent.click(screen.getByRole('link', { name: t('nav.results') }));
    await backToSetup();
    expect(limitInput().value).toBe('7'); // ordinary navigation keeps the draft

    dataStatus = 'INPUT_INVALID'; // rejected upload: nothing committed, Run guarded by invalid data
    await uploadOnce();
    const blockedStep = screen.getByRole('link', { name: t('nav.setup') });
    expect(blockedStep.getAttribute('aria-disabled')).toBe('true');
    fireEvent.click(blockedStep);
    expect(screen.getByRole('heading', { level: 1, name: t('screen.data.title') })).toBeTruthy();
    expect(screen.queryByRole('button', { name: t('run.fresh') })).toBeNull();
    dataStatus = 'READY'; // correction restores the same committed dataset
    await uploadOnce();
    await backToSetup();
    expect(limitInput().value).toBe('7');
    expect(runButton().disabled).toBe(true);

    generation = 2; // a different complete dataset whose config sets limit 2
    savedLimit = 2;
    await uploadOnce();
    await backToSetup();
    await waitFor(() => expect(limitInput().value).toBe('2'));
    expect(runButton().disabled).toBe(false);
    expect(screen.queryByText(t('web.setup.pending_title'))).toBeNull();
  });
});
