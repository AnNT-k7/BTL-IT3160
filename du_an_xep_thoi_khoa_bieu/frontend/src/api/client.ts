import type { EditOp, ErrorBody, Job, Mode, ResultView, Settings, TableView, Workspace } from '../types/api';

/** The workspace token lives only in this tab's sessionStorage and the request header. */
const TOKEN_KEY = 'tt.workspace';

export class ApiError extends Error {
  status: number;
  code: string;
  reference: string | null;
  retryAfter: number | null;
  body: Record<string, unknown>;
  constructor(status: number, error: ErrorBody, body: Record<string, unknown>, retryAfter: number | null) {
    super(error.message_vi);
    this.status = status;
    this.code = error.code;
    this.reference = error.reference ?? null;
    this.retryAfter = retryAfter;
    this.body = body;
  }
}

export const tokenStore = {
  get: (): string | null => {
    try { return sessionStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  set: (token: string) => {
    try { sessionStorage.setItem(TOKEN_KEY, token); } catch { /* storage disabled: token kept in memory */ }
    memoryToken = token;
  },
  clear: () => {
    try { sessionStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ }
    memoryToken = null;
  },
};
let memoryToken: string | null = null;

function token(): string | null {
  return tokenStore.get() ?? memoryToken;
}

interface Options {
  method?: string;
  body?: unknown;
  form?: FormData;
  revision?: number;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

async function request<T>(path: string, opts: Options = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json', ...(opts.headers ?? {}) };
  const tok = token();
  if (tok) headers['X-Workspace-Token'] = tok;
  if (opts.revision !== undefined) headers['If-Match'] = `"${opts.revision}"`;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(opts.body);
  }
  const response = await fetch(`/api${path}`, {
    method: opts.method ?? 'GET', headers, body, signal: opts.signal, cache: 'no-store', credentials: 'omit',
  });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let data: Record<string, unknown> = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = {}; }
  if (!response.ok) {
    const error = (data.error as ErrorBody | undefined) ?? { code: 'system_error', message_vi: '' };
    const retry = Number(response.headers.get('Retry-After'));
    throw new ApiError(response.status, error, data, Number.isFinite(retry) && retry > 0 ? retry : null);
  }
  return data as T;
}

async function download(path: string): Promise<{ blob: Blob; filename: string }> {
  const headers: Record<string, string> = {};
  const tok = token();
  if (tok) headers['X-Workspace-Token'] = tok;
  const response = await fetch(`/api${path}`, { headers, cache: 'no-store', credentials: 'omit' });
  if (!response.ok) {
    let data: Record<string, unknown> = {};
    try { data = await response.json(); } catch { data = {}; }
    throw new ApiError(response.status, (data.error as ErrorBody) ?? { code: 'system_error', message_vi: '' }, data, null);
  }
  const disposition = response.headers.get('Content-Disposition') ?? '';
  const match = /filename="([^"]+)"/.exec(disposition);
  return { blob: await response.blob(), filename: match ? match[1] : 'download' };
}

function newKey(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

export const api = {
  health: () => request<{ status: string; version: string; server_epoch: string }>('/health'),
  createWorkspace: () => request<{ workspace_token: string; workspace: Workspace }>('/workspaces', { method: 'POST' }),
  workspace: () => request<Workspace>('/workspace'),
  deleteWorkspace: (revision: number) => request<void>('/workspace', { method: 'DELETE', revision }),
  setMode: (revision: number, mode: Mode) => request<Workspace>('/workspace/mode', { method: 'PUT', revision, body: { mode } }),
  useSample: (revision: number, name: 'demo' | 'repair_demo') =>
    request<Workspace>('/workspace/data/sample', { method: 'POST', revision, body: { name } }),
  upload: (revision: number, files: File[]) => {
    const form = new FormData();
    for (const file of files) form.append('files', file, file.name);
    return request<Workspace>('/workspace/data/files', { method: 'POST', revision, form });
  },
  removeFile: (revision: number, name: string) =>
    request<Workspace>(`/workspace/data/files/${encodeURIComponent(name)}`, { method: 'DELETE', revision }),
  clearFiles: (revision: number) => request<Workspace>('/workspace/data/files', { method: 'DELETE', revision }),
  table: (kind: string, q: string, offset: number, limit: number, effective = false, signal?: AbortSignal) => {
    const params = new URLSearchParams({ q, offset: String(offset), limit: String(limit), effective: String(effective) });
    return request<TableView>(`/workspace/data/tables/${kind}?${params}`, { signal });
  },
  putSettings: (revision: number, settings: Settings) =>
    request<Workspace>('/workspace/settings', { method: 'PUT', revision, body: settings }),
  edits: (revision: number, ops: EditOp[]) => request<Workspace>('/workspace/edits', { method: 'PATCH', revision, body: { ops } }),
  selectBaseline: (revision: number, source: 'dataset' | 'fresh_result' | 'repair_result') =>
    request<Workspace>('/workspace/baseline', { method: 'PUT', revision, body: { source } }),
  uploadBaseline: (revision: number, file: File) => {
    const form = new FormData();
    form.append('file', file, file.name);
    return request<Workspace>('/workspace/baseline/upload', { method: 'POST', revision, form });
  },
  clearBaseline: (revision: number) => request<Workspace>('/workspace/baseline', { method: 'DELETE', revision }),
  submitJob: (revision: number, body: Record<string, unknown>, key = newKey()) =>
    request<Job>('/workspace/jobs', { method: 'POST', revision, body, headers: { 'Idempotency-Key': key } }),
  job: (id: string) => request<Job>(`/jobs/${encodeURIComponent(id)}`),
  cancelJob: (revision: number, id: string) => request<Job>(`/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST', revision }),
  result: (mode: Mode) => request<ResultView>(`/workspace/results/${mode}`),
  explain: (mode: Mode, body: { session_id: string; day: string; start_period: number; room_id: string }) =>
    request<{ allowed: boolean; reasons: string[] }>(`/workspace/results/${mode}/explain`, { method: 'POST', body }),
  applyProposal: (revision: number, mode: Mode, proposalId: string, resultId: string) =>
    request<Workspace>(`/workspace/results/${mode}/suggestions/${encodeURIComponent(proposalId)}/apply`, {
      method: 'POST', revision, body: { confirm: true, result_id: resultId },
    }),
  adoptBaseline: (revision: number, mode: Mode) =>
    request<Workspace>(`/workspace/results/${mode}/adopt-baseline`, { method: 'POST', revision }),
  exportFile: (mode: Mode, name: string, confirmFormula = false) =>
    download(`/workspace/results/${mode}/export/${name}${confirmFormula ? '?confirm_formula=true' : ''}`),
  templatesUrl: '/api/samples/templates.zip',
};

export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.rel = 'noopener';
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
