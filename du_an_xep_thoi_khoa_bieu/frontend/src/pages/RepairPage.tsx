import { useRef } from 'react';
import { useNavigate } from 'react-router';
import { api } from '../api/client';
import { jobActive, useStore } from '../app/store';
import { Section } from '../components/common';
import { BackToData, PageHeading } from '../components/workflow';
import { IncidentEditor } from '../features/IncidentEditor';
import { SettingsAndRun } from './SetupPage';
import { t } from '../copy/t';

const LABELS: Record<string, string> = {
  dataset: 'web.repair.baseline.source.dataset', fresh_result: 'web.repair.baseline.source.fresh_result',
  repair_result: 'web.repair.baseline.source.repair_result', upload: 'web.repair.baseline.source.upload',
};

export function RepairPage() {
  const { state, mutate, runJob } = useStore();
  const navigate = useNavigate();
  const fileInput = useRef<HTMLInputElement>(null);
  const workspace = state.workspace!;
  const baseline = workspace.baseline;
  const disabled = state.busy || jobActive(state.job);
  const fingerprint = workspace.fingerprints.repair;

  if (workspace.data.status !== 'READY') {
    return (
      <div className="page">
        <PageHeading step={2} title={t('screen.repair.title')} description={t('screen.flow.repair_intro')} />
        <Section title={t('screen.repair.missing_data')}>
          <button type="button" onClick={() => navigate('/data')}>{t('nav.go.data')}</button>
        </Section>
      </div>
    );
  }

  const freshReady = ['FEASIBLE_LOCAL', 'FEASIBLE_OPTIMAL', 'FEASIBLE_INCUMBENT'].includes(workspace.results.fresh?.state ?? '');
  const repairReady = ['FEASIBLE_LOCAL', 'FEASIBLE_OPTIMAL', 'FEASIBLE_INCUMBENT'].includes(workspace.results.repair?.state ?? '');
  const diagnosis = baseline.diagnosis;

  return (
    <div className="page">
      <BackToData />
      <PageHeading step={2} title={t('screen.repair.title')} description={t('screen.flow.repair_intro')} />
      <SettingsAndRun before={<>
      <Section title={t('screen.repair.baseline')}>
        <p className="muted small">{t('previous.help')}</p>
        {baseline.status === 'selected' && baseline.source ? (
          <p><strong>{t('screen.repair.baseline_summary', { label: t(LABELS[baseline.source]), count: baseline.count })}</strong></p>
        ) : baseline.status === 'rejected' ? (
          <p className="warning" role="alert">{t('web.repair.baseline.rejected')}</p>
        ) : <p>{t('screen.repair.missing_baseline')}</p>}
        {baseline.stale ? <p className="warning">{t('web.repair.baseline.stale_origin')}</p> : null}
        {baseline.valid === false ? <p className="warning">{t('web.repair.baseline.invalid_current')}</p> : null}
        <div className="row wrap">
          {baseline.dataset_available ? (
            <button type="button" className="secondary" disabled={disabled}
              onClick={() => void mutate((rev) => api.selectBaseline(rev, 'dataset'))}>{t('web.repair.baseline.choose.dataset')}</button>
          ) : null}
          {freshReady ? (
            <button type="button" className="secondary" disabled={disabled}
              onClick={() => void mutate((rev) => api.selectBaseline(rev, 'fresh_result'))}>{t('web.repair.baseline.adopt')}</button>
          ) : null}
          {repairReady ? (
            <button type="button" className="secondary" disabled={disabled}
              onClick={() => void mutate((rev) => api.selectBaseline(rev, 'repair_result'))}>{t('screen.repair.replace_baseline')}</button>
          ) : null}
          <label className={`button secondary file-button ${disabled ? 'disabled' : ''}`}>
            {t('web.repair.baseline.upload')}
            <input ref={fileInput} className="sr-only" type="file" aria-label={t('web.repair.baseline.upload')} accept=".csv,text/csv" disabled={disabled} onChange={async (e) => {
              const file = e.target.files?.[0];
              if (file) await mutate((rev) => api.uploadBaseline(rev, file));
              if (fileInput.current) fileInput.current.value = '';
            }} />
          </label>
          {baseline.status !== 'none' ? (
            <button type="button" className="link" disabled={disabled}
              onClick={() => void mutate((rev) => api.clearBaseline(rev))}>{t('web.repair.baseline.clear')}</button>
          ) : null}
        </div>
        {baseline.removed.length || baseline.added.length ? (
          <p className="muted small">{t('screen.results.change_extra', { added: baseline.added.length, removed: baseline.removed.length })}</p>
        ) : null}
      </Section>

      {baseline.status === 'selected' ? (
        <Section title={t('incident.title')}>
          <p className="muted small">{t('screen.flow.repair_edits_help')}</p>
          {baseline.valid === false ? <p className="warning small">{t('incident.old_warning')}</p> : null}
          <IncidentEditor />
        </Section>
      ) : null}

      {baseline.status === 'selected' ? (
        <details className="card diagnosis-details">
          <summary><strong>{t('diagnose.baseline')}</strong><span className="muted small">{t('screen.flow.optional')}</span></summary>
          {diagnosis?.status === 'done' ? (
            <>
              {diagnosis.proofs.length ? <ul>{diagnosis.proofs.map((m, i) => <li key={i}>{m}</li>)}</ul> : null}
              {diagnosis.evidence.length ? <ul>{diagnosis.evidence.map((m, i) => <li key={i}>{m}</li>)}</ul> : null}
              {!diagnosis.proofs.length && !diagnosis.evidence.length ? <p>{t('diagnose.empty')}</p> : null}
            </>
          ) : diagnosis?.status === 'running' ? <p>{t('diagnose.running')}</p> : <p className="muted">{t('diagnose.not_requested')}</p>}
          <button type="button" className="secondary" disabled={disabled || !fingerprint}
            onClick={() => void runJob({ kind: 'diagnose', mode: 'repair', expected_fingerprint: fingerprint, target: 'baseline' })}>
            {t('diagnose.run')}
          </button>
        </details>
      ) : null}
      </>} />
    </div>
  );
}
