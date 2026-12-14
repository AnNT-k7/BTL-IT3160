/**
 * Incident editor drafts, kept above routes in the app store.
 *
 * Each editor has a currently shown target (session, teacher/day/period, room/day) and any
 * number of pending drafts, one per (editor, target). Selecting a target never creates a
 * draft; only a payload that differs from its base does. Apply/Discard touch one draft only.
 */
import type { Dims, EditOp, EditsView } from '../types/api';

export type EditorKind = 'availability' | 'size' | 'outage' | 'lock';
export type Value = string | number | boolean | string[];
export type Fields = Record<string, Value>;

export interface PendingDraft { editor: EditorKind; target: Fields; payload: Fields; base: Fields }

export interface EditorDrafts {
  workspaceId: string;
  selected: EditorKind | null;
  targets: Partial<Record<EditorKind, Fields>>;
  pending: Record<string, PendingDraft>;
}

export type EditorAction =
  | { op: 'select'; editor: EditorKind | null }
  | { op: 'target'; editor: EditorKind; target: Fields }
  | { op: 'payload'; editor: EditorKind; target: Fields; payload: Fields; base: Fields }
  | { op: 'drop'; keys: string[] };

export const EDITORS: EditorKind[] = ['availability', 'size', 'outage', 'lock'];
export const TARGET_FIELDS: Record<EditorKind, string[]> = {
  availability: ['teacher', 'day', 'period'], size: ['session'], outage: ['room', 'day'], lock: [],
};

export function draftKey(editor: EditorKind, target: Fields): string {
  return [editor, ...TARGET_FIELDS[editor].map((f) => String(target[f] ?? ''))].join('|');
}

export function defaultTarget(editor: EditorKind, dims: Dims): Fields {
  switch (editor) {
    case 'availability':
      return { teacher: dims.teacher_ids[0] ?? '', day: dims.days[0] ?? '', period: '1' };
    case 'size':
      return { session: '' };
    case 'outage':
      return { room: dims.room_ids[0] ?? '', day: dims.days[0] ?? '' };
    default:
      return {};
  }
}

/** Payload shown for a target that has no draft (size: the session's effective size). */
export function basePayload(editor: EditorKind, effectiveSize?: number): Fields {
  switch (editor) {
    case 'availability':
      return { available: false };
    case 'size':
      return { size: effectiveSize ?? '' };
    case 'outage':
      return { periods: [] };
    default:
      return { session: '' };
  }
}

function norm(value: Value): string {
  return Array.isArray(value) ? JSON.stringify([...value].map(String).sort()) : String(value);
}

export function samePayload(a: Fields, b: Fields): boolean {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const key of keys) if (norm(a[key] ?? '') !== norm(b[key] ?? '')) return false;
  return true;
}

export function emptyDrafts(workspaceId: string): EditorDrafts {
  return { workspaceId, selected: null, targets: {}, pending: {} };
}

export function editorReducer(drafts: EditorDrafts, action: EditorAction): EditorDrafts {
  switch (action.op) {
    case 'select':
      return { ...drafts, selected: action.editor };
    case 'target':
      return { ...drafts, targets: { ...drafts.targets, [action.editor]: action.target } };
    case 'payload': {
      const key = draftKey(action.editor, action.target);
      const pending = { ...drafts.pending };
      if (samePayload(action.payload, action.base)) delete pending[key];
      else pending[key] = { editor: action.editor, target: action.target, payload: action.payload, base: action.base };
      return { ...drafts, pending };
    }
    case 'drop': {
      if (!action.keys.some((k) => k in drafts.pending)) return drafts;
      const pending = { ...drafts.pending };
      for (const key of action.keys) delete pending[key];
      return { ...drafts, pending };
    }
    default:
      return drafts;
  }
}

/** Does this target still exist in the current data? */
export function targetBound(editor: EditorKind, target: Fields, dims: Dims): boolean {
  switch (editor) {
    case 'availability':
      return dims.teacher_ids.includes(String(target.teacher)) && dims.days.includes(String(target.day))
        && Number(target.period) >= 1 && Number(target.period) <= dims.periods_per_day;
    case 'size':
      return target.session === '' || dims.session_ids.includes(String(target.session));
    case 'outage':
      return dims.room_ids.includes(String(target.room)) && dims.days.includes(String(target.day));
    default:
      return true;
  }
}

export function draftBound(draft: PendingDraft, dims: Dims, edits: EditsView): boolean {
  if (!targetBound(draft.editor, draft.target, dims)) return false;
  if (draft.editor === 'outage') {
    return (draft.payload.periods as string[]).every((p) => Number(p) >= 1 && Number(p) <= dims.periods_per_day);
  }
  if (draft.editor === 'lock') {
    return draft.payload.session === '' || edits.lock_candidates.some((c) => c.session_id === draft.payload.session);
  }
  return true;
}

export function toOps(editor: EditorKind, target: Fields, payload: Fields): EditOp[] | null {
  switch (editor) {
    case 'availability':
      return [{ op: 'availability_set', teacher_id: String(target.teacher), day: String(target.day),
        period: Number(target.period), available: Boolean(payload.available) }];
    case 'size': {
      const size = Number(payload.size);
      if (!target.session || payload.size === '' || !Number.isInteger(size) || size < 0 || size > 2147483647) return null;
      return [{ op: 'size_set', session_id: String(target.session), size }];
    }
    case 'outage': {
      const periods = (payload.periods as string[]).map(Number).sort((a, b) => a - b);
      return periods.length ? [{ op: 'outage_add', room_id: String(target.room), day: String(target.day), periods }] : null;
    }
    default:
      return payload.session ? [{ op: 'lock', session_id: String(payload.session) }] : null;
  }
}

export function pendingList(drafts: EditorDrafts | null, workspaceId: string | undefined): PendingDraft[] {
  if (!drafts || drafts.workspaceId !== workspaceId) return [];
  return Object.values(drafts.pending);
}
