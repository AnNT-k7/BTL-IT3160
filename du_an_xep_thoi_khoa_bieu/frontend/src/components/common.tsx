import type { ReactNode } from 'react';
import { jobActive, useStore, type Notice } from '../app/store';
import { num, t } from '../copy/t';
import type { Job } from '../types/api';

export function NoticeBar({ notice, onClose }: { notice: Notice | null; onClose: () => void }) {
  if (!notice) return null;
  return (
    <div className={`notice notice-${notice.kind}`} role={notice.kind === 'error' ? 'alert' : 'status'}>
      <span>{notice.text}</span>
      {notice.reference ? <span className="muted"> {t('web.data.error.reference', { reference: notice.reference })}</span> : null}
      <button type="button" className="link" onClick={onClose} aria-label={t('web.workspace.notice.dismiss')}>×</button>
    </div>
  );
}

export function Section({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  return (
    <section className="card">
      <header className="card-head">
        <h2>{title}</h2>
        {actions ? <div className="card-actions">{actions}</div> : null}
      </header>
      {children}
    </section>
  );
}

function jobMessage(job: Job): string {
  switch (job.state) {
    case 'queued':
      return t('job.state.queued', { position: job.queued_position ?? 1 });
    case 'running':
      return t('job.state.running');
    case 'succeeded':
      return t('job.state.succeeded');
    case 'cancelled':
      return t('job.state.cancelled');
    default: {
      const code = job.error?.code ?? 'crash';
      if (code === 'deadline') return t('job.error.deadline');
      if (code === 'queue_timeout') return t('job.error.queue_timeout');
      if (code === 'shutdown') return t('job.error.shutdown');
      return t('job.error.crash', { reference: job.error?.reference ?? '—' });
    }
  }
}

/** Real job status; the cancel button calls the server and shows the actual terminal state. */
export function JobPanel() {
  const { state, cancelJob } = useStore();
  const job = state.job;
  if (!job) return null;
  // A completed job is not necessarily a feasible schedule; the Results page
  // shows the actual outcome instead of retaining a generic success banner.
  if (job.state === 'succeeded') return null;
  const active = jobActive(job);
  return (
    <div className={`job job-${job.state}`} role="status" aria-live="polite">
      <div>
        <strong>{jobMessage(job)}</strong>
        {job.elapsed !== null ? <span className="muted"> {t('job.elapsed', { seconds: num(job.elapsed) })}</span> : null}
      </div>
      {active ? (
        <div className="job-actions">
          <button type="button" className="secondary" onClick={() => void cancelJob()}>{t('job.cancel')}</button>
          <span className="muted small">{t('job.cancel.help')}</span>
        </div>
      ) : null}
    </div>
  );
}

export function Issues({ items }: { items: { message_vi: string; file?: string | null; row?: number | null }[] }) {
  if (!items.length) return null;
  return (
    <ul className="issues">
      {items.map((issue, index) => (
        <li key={index}>{issue.message_vi}</li>
      ))}
    </ul>
  );
}

export function NumberField(props: {
  label: string; value: number; min: number; max: number; step?: number; help?: string;
  onChange: (value: number) => void; disabled?: boolean;
}) {
  const { label, value, min, max, step = 1, help, onChange, disabled } = props;
  return (
    <label className="field">
      <span>{label}</span>
      <input
        type="number" inputMode="decimal" min={min} max={max} step={step} value={Number.isFinite(value) ? value : ''}
        disabled={disabled}
        onChange={(event) => {
          const parsed = Number(event.target.value);
          if (event.target.value !== '' && Number.isFinite(parsed)) onChange(Math.min(max, Math.max(min, parsed)));
        }}
      />
      {help ? <small className="muted">{help}</small> : null}
    </label>
  );
}
