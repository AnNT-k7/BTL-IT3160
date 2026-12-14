import { describe, expect, it } from 'vitest';
import { initialState, reducer } from '../src/app/store';
import { t } from '../src/copy/t';
import catalog from '../src/copy/vi.json';
import type { Job, Workspace } from '../src/types/api';

function ws(revision: number, id = 'w1', epoch = 'e1'): Workspace {
  return { id, server_epoch: epoch, revision } as unknown as Workspace;
}

describe('workspace reducer guards', () => {
  it('ignores an older revision from the same workspace', () => {
    const s1 = reducer(initialState, { type: 'workspace', workspace: ws(5), replace: true });
    const s2 = reducer(s1, { type: 'workspace', workspace: ws(4) });
    expect(s2.workspace?.revision).toBe(5);
  });

  it('ignores a late snapshot from another workspace or epoch unless replacing', () => {
    const s1 = reducer(initialState, { type: 'workspace', workspace: ws(2), replace: true });
    expect(reducer(s1, { type: 'workspace', workspace: ws(9, 'w0') }).workspace?.id).toBe('w1');
    expect(reducer(s1, { type: 'workspace', workspace: ws(9, 'w1', 'old') }).workspace?.server_epoch).toBe('e1');
    expect(reducer(s1, { type: 'workspace', workspace: ws(1, 'w2'), replace: true }).workspace?.id).toBe('w2');
  });

  it('drops jobs that belong to another workspace', () => {
    const s1 = reducer(initialState, { type: 'workspace', workspace: ws(2), replace: true });
    const foreign = { id: 'j', workspace_id: 'other', server_epoch: 'e1', state: 'running' } as Job;
    expect(reducer(s1, { type: 'job', job: foreign }).job).toBeNull();
  });

  it('replacing a workspace clears the job and drafts', () => {
    let s = reducer(initialState, { type: 'workspace', workspace: ws(2), replace: true });
    s = reducer(s, { type: 'job', job: { id: 'j', workspace_id: 'w1', server_epoch: 'e1', state: 'running' } as Job });
    s = reducer(s, { type: 'draft', draft: {} as never });
    s = reducer(s, { type: 'workspace', workspace: ws(1, 'w2'), replace: true });
    expect(s.job).toBeNull();
    expect(s.settingsDraft).toBeNull();
  });
});

describe('copy', () => {
  it('fills placeholders and never shows raw keys or braces', () => {
    expect(t('job.state.queued', { position: 2 })).toContain('2');
    expect(t('job.state.queued')).not.toContain('{');
    expect(t('no.such.key')).not.toContain('no.such.key');
  });

  it('exports only public namespaces', () => {
    const keys = Object.keys(catalog);
    expect(keys.length).toBeGreaterThan(100);
    expect(keys.some((k) => k.startsWith('error.input.'))).toBe(false);
  });
});
