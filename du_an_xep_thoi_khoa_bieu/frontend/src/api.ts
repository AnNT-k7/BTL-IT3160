// Typed client for the FastAPI backend (same origin; Vite proxies /api in development).

export interface Issue {
  code: string;
  message_vi: string;
  file?: string;
  row?: number;
  column?: string;
}

export interface SessionInfo {
  id: string;
  course_id: string;
  course_name?: string;
  class_code?: string;
  class_type?: string;
  teacher_id: string;
  groups: string[];
  duration: number;
  size: number;
  weeks: number[];
  section?: string;
}

export interface Dataset {
  id: string;
  label: string;
  source: 'sample' | 'upload';
  kind: string;
  formulation: 'legacy' | 'ud2';
  summary: { sessions: number; rooms: number; teachers: number; groups: number; days: number; periods: number;
    courses: number; weekly_sessions: number; option_groups?: number };
  dims: { days: string[]; periods_per_day: number; morning_periods: number;
    rooms: { id: string; capacity: number; type: string }[]; teachers: string[]; groups: string[];
    courses: { id: string; sessions: number; course_name?: string }[];
    sessions: SessionInfo[];
    option_groups?: { course_id: string; group: string; sections: string[] }[] };
  defaults: { time_limit: number; weights: Weights | null };
  limits: { time_limit_max: number; pool_size_max: number; runs_max: number };
}

export interface Weights { late_periods: number; student_gaps: number; preference_penalty: number }

export interface Pin { day: string; start_period: number; room_id: string }

export interface ConstraintSet {
  blocked_halves?: [string, 'morning' | 'afternoon'][];
  morning_periods?: number | null;
  earliest_period?: number | null;
  latest_period?: number | null;
  max_periods_per_day?: number | null;
  max_days?: number | null;
  max_gaps_per_day?: number | null;
  excluded_rooms?: string[];
  teacher_days_off?: [string, string][];
  pinned?: Record<string, Pin>;
  w_days?: number;
  w_room_changes?: number;
  w_early?: number;
  early_until?: number;
  w_teacher_days?: number;
  w_preferred_rooms?: number;
  preferred_rooms?: string[];
}

export interface RunOptions { time_limit: number; pool_size: number; seed: number; runs: number }

export interface Finding { kind: 'proof' | 'culprit' | 'evidence'; message: string; option?: string; options?: string[] }

export interface ScheduleSummary {
  rank: number;
  cost: number;
  parts: Record<string, number>;
  stats: { groups: number; school_days_avg: number; school_days_max: number; idle_periods: number;
    room_changes: number; days_used: number };
  /** chosen class per "course/group" option group (class-choice datasets only) */
  sections?: Record<string, string>;
  chosen_classes?: ChosenClass[];
}

export interface ChosenClass { course_code: string; course_name: string; group: string; class_code: string }

/** One session of a schedule, as decoded by the server's presenter (ScheduleView): only text
 * from the input file. Empty strings mean the input has no such field. */
export interface Placement {
  course_code: string;
  course_name: string;
  class_code: string;
  class_type: string;
  /** code of the session as written in the input ('' when the format has none, e.g. CB-CTT) */
  session_code: string;
  /** "buổi i" for CB-CTT lectures, otherwise '' */
  lecture: string;
  groups: string[];
  day: string;
  day_index: number;
  start_period: number;
  end_period: number;
  duration: number;
  room: string;
  teacher: string;
  weeks: string;
  size: number;
}

export interface Schedule extends ScheduleSummary { records: Placement[] }

export type JobState = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';

export interface Job {
  id: string;
  dataset_id: string;
  state: JobState;
  queued_position: number | null;
  elapsed: number | null;
  time_limit: number;
  error: { code: string; reference?: string } | null;
  request: { constraints: ConstraintSet; options: RunOptions; weights: Weights | null; courses: string[] | null;
    groups: string[] | null; teachers: string[] | null };
  result: null | { status: 'FEASIBLE' | 'UNSAT' | 'TIMEOUT'; count: number; findings: Finding[]; elapsed: number;
    schedules: ScheduleSummary[]; stats: Record<string, unknown> };
}

export class ApiError extends Error {
  status: number;
  code: string;
  issues: Issue[];
  detail?: string;
  constructor(status: number, body: any) {
    super(body?.error?.message_vi ?? `Lỗi ${status}`);
    this.status = status;
    this.code = body?.error?.code ?? 'unknown';
    this.issues = body?.issues ?? [];
    this.detail = body?.detail_vi;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  let body: any = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) throw new ApiError(response.status, body);
  return body as T;
}

const json = (data: unknown): RequestInit => ({
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
});

export const api = {
  samples: () => request<{ samples: { name: string; label: string; description: string }[] }>('/api/samples'),
  useSample: (name: string) => request<Dataset>('/api/datasets/sample', json({ name })),
  upload: (files: File[]) => {
    const form = new FormData();
    for (const file of files) form.append('files', file, file.name);
    return request<Dataset>('/api/datasets', { method: 'POST', body: form });
  },
  dataset: (id: string) => request<Dataset>(`/api/datasets/${encodeURIComponent(id)}`),
  table: (id: string, kind: string, q: string, offset: number, limit: number) =>
    request<{ columns: string[]; rows: (string | number | boolean)[][]; total: number }>(
      `/api/datasets/${encodeURIComponent(id)}/tables/${kind}?` + new URLSearchParams({ q, offset: String(offset), limit: String(limit) })),
  createJob: (datasetId: string, constraints: ConstraintSet, options: RunOptions, weights: Weights | null,
    scope: Partial<Record<'courses' | 'groups' | 'teachers', string[]>> = {}) =>
    request<Job>(`/api/datasets/${encodeURIComponent(datasetId)}/jobs`, json({ constraints, options, weights, ...scope })),
  job: (id: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}`),
  cancel: (id: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  schedules: (id: string, offset: number, limit: number) =>
    request<{ total: number; schedules: Schedule[] }>(`/api/jobs/${encodeURIComponent(id)}/schedules?offset=${offset}&limit=${limit}`),
  exportUrl: (id: string, name: string) => `/api/jobs/${encodeURIComponent(id)}/export/${name}`,
  templateUrl: '/api/samples/templates.zip',
  templateXlsxUrl: '/api/samples/template.xlsx',
};

export const TERMINAL: JobState[] = ['succeeded', 'failed', 'cancelled'];
