// Mirrors backend/app/schemas.py (closed DTOs). Keep in sync with backend/openapi.json.
export type Mode = 'fresh' | 'repair';
export type Source = 'demo' | 'repair_demo' | 'upload';

export interface Slot { day: string; start_period: number; room_id: string }
export interface Issue { code: string; message_vi: string; file?: string | null; row?: number | null; field?: string | null }

export interface Summary { sessions: number; rooms: number; teachers: number; groups: number; days: number; periods: number }
export interface Dims { days: string[]; periods_per_day: number; room_ids: string[]; teacher_ids: string[]; session_ids: string[] }

export interface DataView {
  formulation?: 'legacy' | 'ud2';
  status: 'NO_DATA' | 'INPUT_INVALID' | 'READY';
  reason: string | null;
  issues: Issue[];
  files: string[];
  required: string[];
  optional: string[];
  summary: Summary | null;
  dims: Dims | null;
  clamped: { weights: boolean; time_limit: boolean; loaded_limit: number } | null;
  /** Changes whenever a different dataset is committed (same source included). */
  generation: number;
}

export interface Weights { late_periods: number; student_gaps: number; preference_penalty: number }
export interface Costs { day: number; period: number; room: number }
export interface Settings {
  weights: Weights;
  fresh: { limit: number; optimize: boolean; improve_limit: number };
  repair: { limit: number; costs: Costs };
}

export interface EditsView {
  count: number;
  availability: { teacher_id: string; day: string; period: number; available: boolean }[];
  sizes: { session_id: string; before: number; after: number; fits: boolean }[];
  outages: { room_id: string; day: string; period: number; source: 'file' | 'user' }[];
  locks: { session_id: string; slot: Slot; source: 'file' | 'user' }[];
  lock_candidates: { session_id: string; slot: Slot }[];
  lock_origin: 'previous' | 'fresh';
  lock_stale: boolean;
}

export interface DiagnosisView { status: string; job_id: string | null; proofs: string[]; evidence: string[] }

export interface BaselineView {
  status: 'none' | 'selected' | 'rejected';
  source: 'dataset' | 'fresh_result' | 'repair_result' | 'upload' | null;
  stale: boolean;
  count: number;
  removed: string[];
  added: string[];
  valid: boolean | null;
  dataset_available: boolean;
  diagnosis: DiagnosisView | null;
}

export interface Workspace {
  id: string;
  server_epoch: string;
  revision: number;
  mode: Mode;
  source: Source | null;
  status: string;
  data: DataView;
  settings: Settings | null;
  edits: EditsView | null;
  baseline: BaselineView;
  fingerprints: Record<string, string | null>;
  active_job_id: string | null;
  results: Record<string, { result_id: string | null; state: string }>;
  reset_notice: boolean;
  expires_at: string;
}

export type JobKind = 'solve' | 'repair' | 'suggest' | 'diagnose';
export type JobState = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';
export interface Job {
  id: string;
  kind: JobKind;
  mode: Mode;
  state: JobState;
  workspace_id: string;
  server_epoch: string;
  input_fingerprint: string;
  submitted_at: string;
  started_at: string | null;
  finished_at: string | null;
  queued_position: number | null;
  result_id: string | null;
  solver_status: 'FEASIBLE' | 'UNSAT' | 'TIMEOUT' | null;
  published: boolean | null;
  error: { code: string; reference?: string | null } | null;
  elapsed: number | null;
}

export interface RecordRow {
  curriculum_ids?: string[];
  session_id: string; course_id: string; teacher_id: string; group_id: string;
  day: string; start_period: number; duration: number; room_id: string; locked: boolean; changed: boolean;
}
export interface ChangeRow {
  session_id: string; kind: 'added' | 'removed' | 'changed' | 'unchanged';
  before: Slot | null; after: Slot | null; day: boolean; period: boolean; room: boolean; cost: number;
}
export interface Proposal {
  proposal_id: string;
  status: 'FEASIBLE' | 'UNSAT' | 'TIMEOUT';
  verified: boolean;
  diff: {
    unlock: string[];
    open_room: { room_id: string; day: string; period: number }[];
    open_availability: { teacher_id: string; day: string; period: number }[];
  };
  description: string;
  impact: { changed: number; cost: number; optimal: boolean } | null;
}

export interface ResultView {
  mode: Mode;
  state: string;
  result_id: string | null;
  reference: string | null;
  stale_parts: string[];
  solver_status: string | null;
  proof: { feasibility: string; optimality: string; search_complete: boolean; numeric_exact: boolean | null; timed_out: boolean } | null;
  elapsed: number | null;
  schedule: { days: string[]; periods_per_day: number; records: RecordRow[]; previous_records: RecordRow[] | null } | null;
  quality: { late: number; gaps: number; preference: number; total: number; formulation?: 'legacy' | 'ud2';
    room_capacity?: number | null; room_stability?: number | null; min_working_days?: number | null; isolated_lectures?: number | null } | null;
  improvement: { before: number; after: number } | null;
  previous_utility: number | null;
  changes: { counts: { kept: number; moved: number; cost: number; added: number; removed: number }; rows: ChangeRow[] } | null;
  costs: Costs | null;
  formula_risk: boolean;
  diagnosis: DiagnosisView | null;
  suggestions: { status: string; job_id: string | null; items: Proposal[] } | null;
}

export interface TableView { kind: string; columns: string[]; rows: (string | number | boolean | null)[][]; total: number; offset: number; limit: number }

export type EditOp =
  | { op: 'availability_set'; teacher_id: string; day: string; period: number; available: boolean }
  | { op: 'size_set'; session_id: string; size: number }
  | { op: 'outage_add'; room_id: string; day: string; periods: number[] }
  | { op: 'outage_reopen'; cells: { room_id: string; day: string; period: number }[] }
  | { op: 'lock'; session_id: string }
  | { op: 'unlock'; session_ids: string[] }
  | { op: 'reset' };

export interface ErrorBody { code: string; message_vi: string; reference?: string | null; fields?: { field: string }[] | null }
