import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef, type ReactNode } from 'react';
import { ApiError, api, tokenStore } from '../api/client';
import { t } from '../copy/t';
import type { Job, Settings, Workspace } from '../types/api';
import { editorReducer, emptyDrafts, type EditorAction, type EditorDrafts } from './drafts';

export type { EditorKind, EditorDrafts, PendingDraft } from './drafts';

export type Phase = 'loading' | 'ready' | 'offline';
export interface Notice { kind: 'info' | 'warning' | 'error'; text: string; reference?: string | null }

export interface State {
  phase: Phase;
  workspace: Workspace | null;
  job: Job | null;
  notice: Notice | null;
  busy: boolean;
  resultsVersion: number;
  settingsDraft: Settings | null;
  editors: EditorDrafts | null;
}

type Action =
  | { type: 'phase'; phase: Phase }
  | { type: 'workspace'; workspace: Workspace; replace?: boolean }
  | { type: 'job'; job: Job | null }
  | { type: 'notice'; notice: Notice | null }
  | { type: 'busy'; busy: boolean }
  | { type: 'results' }
  | { type: 'draft'; draft: Settings | null }
  | { type: 'editor'; action: EditorAction }
  | { type: 'editors-reset' };

export const initialState: State = {
  phase: 'loading', workspace: null, job: null, notice: null, busy: false, resultsVersion: 0, settingsDraft: null,
  editors: null,
};

/** Accept a workspace snapshot only if it is not older than what is shown (same epoch);
 * an epoch/id change is accepted only as an explicit replacement (new workspace). */
export function reducer(state: State, action: Action): State {
  switch (action.type) {
    case 'phase':
      return { ...state, phase: action.phase };
    case 'workspace': {
      const current = state.workspace;
      const next = action.workspace;
      if (!action.replace && current) {
        if (current.id !== next.id || current.server_epoch !== next.server_epoch) return state;
        if (next.revision < current.revision) return state;
      }
      const replaced = action.replace || !current || current.id !== next.id;
      // Every unapplied draft (search settings and incident edits) is bound to one workspace and
      // one committed dataset; a new dataset (another source, or changed bytes from the same
      // source) starts clean. A rejected/incomplete upload commits nothing, so drafts stay.
      const newDataset = !!current && (current.source !== next.source || current.data?.generation !== next.data?.generation);
      const dropDrafts = replaced || newDataset;
      return {
        ...state, phase: 'ready', workspace: next,
        settingsDraft: dropDrafts || (current && next.revision !== current.revision && !state.settingsDraft) ? null : state.settingsDraft,
        job: replaced ? null : state.job,
        editors: dropDrafts ? null : state.editors,
      };
    }
    case 'job': {
      const job = action.job;
      if (job && state.workspace && (job.workspace_id !== state.workspace.id || job.server_epoch !== state.workspace.server_epoch)) {
        return state;
      }
      return { ...state, job };
    }
    case 'notice':
      return { ...state, notice: action.notice };
    case 'busy':
      return { ...state, busy: action.busy };
    case 'results':
      return { ...state, resultsVersion: state.resultsVersion + 1 };
    case 'draft':
      return { ...state, settingsDraft: action.draft };
    case 'editor': {
      if (!state.workspace) return state;
      const base = state.editors && state.editors.workspaceId === state.workspace.id ? state.editors : emptyDrafts(state.workspace.id);
      const next = editorReducer(base, action.action);
      return next === state.editors ? state : { ...state, editors: next };
    }
    case 'editors-reset':
      return { ...state, editors: null };
    default:
      return state;
  }
}

const TERMINAL = new Set(['succeeded', 'failed', 'cancelled']);

export function errorNotice(error: unknown): Notice {
  if (error instanceof ApiError) {
    const text = error.message || t('web.data.error.default');
    return { kind: 'error', text, reference: error.reference };
  }
  return { kind: 'error', text: t('web.workspace.offline') };
}

interface Store {
  state: State;
  mutate: (fn: (revision: number) => Promise<Workspace>, okNotice?: string) => Promise<boolean>;
  refresh: () => Promise<void>;
  runJob: (body: Record<string, unknown>) => Promise<Job | null>;
  cancelJob: () => Promise<void>;
  newWorkspace: () => Promise<void>;
  setNotice: (notice: Notice | null) => void;
  setDraft: (draft: Settings | null) => void;
  editor: (action: EditorAction) => void;
  resetEditors: () => void;
}

const StoreContext = createContext<Store | null>(null);

/**
 * Every async side effect captures the workspace generation at start and re-checks it
 * after each await: once the user opens a new workspace (or the old one expires) no
 * late response from the previous one may poll, dispatch or clear the newer state.
 */
export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initialState);
  const stateRef = useRef(state);
  stateRef.current = state;
  const pollTimer = useRef<number | null>(null);
  const pollJob = useRef<string | null>(null);
  const generation = useRef(0);
  const alive = useRef(true);
  const pendingSubmit = useRef<{ signature: string; key: string } | null>(null);

  const current = (gen: number) => alive.current && generation.current === gen;

  const stopPolling = () => {
    if (pollTimer.current !== null) window.clearTimeout(pollTimer.current);
    pollTimer.current = null;
    pollJob.current = null;
  };

  const create = useCallback(async (notice: Notice | null) => {
    generation.current += 1;
    const gen = generation.current;
    stopPolling();
    pendingSubmit.current = null;
    const created = await api.createWorkspace();
    if (!current(gen)) return;
    tokenStore.set(created.workspace_token);
    dispatch({ type: 'workspace', workspace: created.workspace, replace: true });
    dispatch({ type: 'notice', notice });
  }, []);

  const bootstrap = useCallback(async () => {
    dispatch({ type: 'phase', phase: 'loading' });
    const gen = generation.current;
    try {
      if (tokenStore.get()) {
        try {
          const workspace = await api.workspace();
          if (!current(gen)) return;
          dispatch({ type: 'workspace', workspace, replace: true });
          return;
        } catch (error) {
          if (!(error instanceof ApiError && error.status === 404)) throw error;
          if (!current(gen)) return;
          tokenStore.clear();
          await create({ kind: 'warning', text: t('web.workspace.expired') });
          return;
        }
      }
      await create(null);
    } catch {
      if (current(gen)) dispatch({ type: 'phase', phase: 'offline' });
    }
  }, [create]);

  const handleError = useCallback(async (error: unknown, gen: number) => {
    if (!current(gen)) return;
    if (error instanceof ApiError && error.status === 404 && error.code === 'workspace_expired') {
      tokenStore.clear();
      await create({ kind: 'warning', text: t('web.workspace.expired') });
      return;
    }
    dispatch({ type: 'notice', notice: errorNotice(error) });
    if (error instanceof ApiError && (error.status === 409 || error.status === 428)) {
      try {
        const workspace = await api.workspace();
        if (current(gen)) dispatch({ type: 'workspace', workspace });
      } catch { /* keep current view; the notice explains */ }
    }
  }, [create]);

  const refresh = useCallback(async () => {
    const gen = generation.current;
    try {
      const workspace = await api.workspace();
      if (current(gen)) dispatch({ type: 'workspace', workspace });
    } catch (error) {
      await handleError(error, gen);
    }
  }, [handleError]);

  const mutate = useCallback(async (fn: (revision: number) => Promise<Workspace>, okNotice?: string) => {
    const workspace = stateRef.current.workspace;
    if (!workspace) return false;
    const gen = generation.current;
    dispatch({ type: 'busy', busy: true });
    try {
      const next = await fn(workspace.revision);
      if (!current(gen)) return false;
      dispatch({ type: 'workspace', workspace: next });
      dispatch({ type: 'notice', notice: okNotice ? { kind: 'info', text: okNotice } : null });
      return true;
    } catch (error) {
      await handleError(error, gen);
      return false;
    } finally {
      if (current(gen)) dispatch({ type: 'busy', busy: false });
    }
  }, [handleError]);

  const poll = useCallback((id: string, delay: number, gen: number) => {
    if (pollTimer.current !== null) window.clearTimeout(pollTimer.current);
    pollJob.current = id;
    pollTimer.current = window.setTimeout(async () => {
      if (!current(gen) || pollJob.current !== id) return;
      try {
        const job = await api.job(id);
        if (!current(gen) || pollJob.current !== id) return;
        dispatch({ type: 'job', job });
        if (TERMINAL.has(job.state)) {
          pollTimer.current = null;
          pollJob.current = null;
          const workspace = await api.workspace();
          if (!current(gen)) return;
          dispatch({ type: 'workspace', workspace });
          dispatch({ type: 'results' });
          return;
        }
        poll(id, Math.min(Math.max(delay, 300) * 1.5, 2000), gen);
      } catch (error) {
        if (!current(gen) || pollJob.current !== id) return;
        if (error instanceof ApiError && error.status === 404) {
          pollJob.current = null;
          if (stateRef.current.job?.id === id) dispatch({ type: 'job', job: null });
          await handleError(error, gen);
          return;
        }
        dispatch({ type: 'notice', notice: { kind: 'warning', text: t('job.connection_lost') } });
        poll(id, 3000, gen);
      }
    }, delay);
  }, [handleError]);

  const runJob = useCallback(async (body: Record<string, unknown>) => {
    const workspace = stateRef.current.workspace;
    if (!workspace) return null;
    const gen = generation.current;
    // An ambiguous failure (network) is retried with the same key and body, so the
    // server replays the job instead of creating a second one.
    const signature = JSON.stringify([workspace.id, workspace.revision, body]);
    if (!pendingSubmit.current || pendingSubmit.current.signature !== signature) {
      const bytes = new Uint8Array(16);
      crypto.getRandomValues(bytes);
      pendingSubmit.current = { signature, key: Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('') };
    }
    const key = pendingSubmit.current.key;
    dispatch({ type: 'busy', busy: true });
    try {
      const job = await api.submitJob(workspace.revision, body, key);
      pendingSubmit.current = null;
      if (!current(gen)) return null;
      dispatch({ type: 'job', job });
      dispatch({ type: 'notice', notice: null });
      poll(job.id, 300, gen);
      const next = await api.workspace();
      if (current(gen)) dispatch({ type: 'workspace', workspace: next });
      return job;
    } catch (error) {
      if (error instanceof ApiError) pendingSubmit.current = null; // definitive answer: a later click is a new request
      await handleError(error, gen);
      return null;
    } finally {
      if (current(gen)) dispatch({ type: 'busy', busy: false });
    }
  }, [handleError, poll]);

  const cancelJob = useCallback(async () => {
    const { workspace, job } = stateRef.current;
    if (!workspace || !job || TERMINAL.has(job.state)) return;
    const gen = generation.current;
    try {
      const settled = await api.cancelJob(workspace.revision, job.id);
      if (!current(gen)) return;
      dispatch({ type: 'job', job: settled });
      if (TERMINAL.has(settled.state)) {
        if (pollJob.current === job.id) stopPolling();
        const next = await api.workspace();
        if (!current(gen)) return;
        dispatch({ type: 'workspace', workspace: next });
        dispatch({ type: 'results' });
      }
    } catch (error) {
      await handleError(error, gen);
    }
  }, [handleError]);

  /** Opens a fresh workspace in this tab. The previous one is not deleted: another tab
   * or a running job keeps it until its own TTL ends. */
  const newWorkspace = useCallback(async () => {
    tokenStore.clear();
    try {
      await create({ kind: 'info', text: t('web.workspace.created') });
    } catch {
      dispatch({ type: 'phase', phase: 'offline' });
    }
  }, [create]);

  useEffect(() => {
    alive.current = true;
    void bootstrap();
    return () => {
      alive.current = false;
      stopPolling();
    };
  }, [bootstrap]);

  // Resume tracking a job that was already running when the page loaded.
  const activeJob = state.workspace?.active_job_id ?? null;
  useEffect(() => {
    if (activeJob && pollJob.current !== activeJob && stateRef.current.job?.id !== activeJob) {
      poll(activeJob, 0, generation.current);
    }
  }, [activeJob, poll]);

  const editor = useCallback((action: EditorAction) => dispatch({ type: 'editor', action }), []);
  const resetEditors = useCallback(() => dispatch({ type: 'editors-reset' }), []);

  const store = useMemo<Store>(() => ({
    state, mutate, refresh, runJob, cancelJob, newWorkspace,
    setNotice: (notice) => dispatch({ type: 'notice', notice }),
    setDraft: (draft) => dispatch({ type: 'draft', draft }),
    editor, resetEditors,
  }), [state, mutate, refresh, runJob, cancelJob, newWorkspace, editor, resetEditors]);

  return <StoreContext.Provider value={store}>{children}</StoreContext.Provider>;
}


export function useStore(): Store {
  const store = useContext(StoreContext);
  if (!store) throw new Error('StoreProvider missing');
  return store;
}

export function jobActive(job: Job | null): boolean {
  return !!job && !TERMINAL.has(job.state);
}
