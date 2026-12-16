import type { ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { api } from '../api/client';
import { jobActive, useStore } from '../app/store';
import { pendingList } from '../app/drafts';
import { NumberField, Section } from '../components/common';
import { BackToData, PageHeading, PreparationSummary } from '../components/workflow';
import { IncidentEditor } from '../features/IncidentEditor';
import { num, t } from '../copy/t';
import type { Settings } from '../types/api';

function same(a: Settings, b: Settings) {
  return JSON.stringify(a) === JSON.stringify(b);
}

export function SetupPage() {
  const { state } = useStore();
  const navigate = useNavigate();
  const workspace = state.workspace!;
  const saved = workspace.settings;

  if (workspace.data.status !== 'READY' || !saved) {
    return (
      <div className="page">
        <PageHeading step={2} title={t('screen.setup.title')} description={t('screen.setup.help')} />
        <Section title={t('screen.setup.empty')}>
          <p>{t('screen.data.blocked')}</p>
          <button type="button" onClick={() => navigate('/data')}>{t('nav.go.data')}</button>
        </Section>
      </div>
    );
  }

  return (
    <div className="page">
      <BackToData />
      <PageHeading step={2} title={t('screen.setup.title')} description={t('screen.flow.setup_intro')} />
      <SettingsAndRun />
    </div>
  );
}

/** Search settings and the Run action for the current mode (used on Setup and on Repair). */
export function SettingsAndRun({ before }: { before?: ReactNode }) {
  const { state, mutate, runJob, setDraft } = useStore();
  const navigate = useNavigate();
  const workspace = state.workspace!;
  const saved = workspace.settings!;
  const draft = state.settingsDraft ?? saved;
  const dirty = !same(draft, saved);
  const editorPending = pendingList(state.editors, workspace.id).length > 0;
  const update = (change: (copy: Settings) => void) => {
    const copy: Settings = structuredClone(draft);
    change(copy);
    setDraft(same(copy, saved) ? null : copy);
  };
  const mode = workspace.mode;
  const running = jobActive(state.job);
  const blocked = mode === 'repair' && workspace.baseline.status !== 'selected';
  const fingerprint = workspace.fingerprints[mode];
  const limits = mode === 'fresh' ? draft.fresh.limit : draft.repair.limit;
  const summary = workspace.data.summary;
  const review = [
    { label: t('nav.data'), value: summary ? t('screen.flow.dataset_summary', { ...summary }) : t('data.ready'), ok: true },
    ...(mode === 'repair' ? [{ label: t('screen.repair.baseline'), value: t(blocked ? 'screen.flow.baseline_missing' : 'screen.flow.baseline_count', { count: workspace.baseline.count }), ok: !blocked }] : []),
    { label: t('screen.flow.conditions'), value: t('screen.flow.edits_count', { count: workspace.edits?.count ?? 0 }) },
    ...(dirty ? [{ label: t('settings.title'), value: t('screen.flow.settings_pending'), ok: false }] : []),
  ];

  const save = async () => {
    if (await mutate((rev) => api.putSettings(rev, draft), t('web.setup.saved'))) setDraft(null);
  };
  const run = async () => {
    if (!fingerprint || dirty || editorPending) return;
    const job = await runJob({ kind: mode === 'fresh' ? 'solve' : 'repair', expected_fingerprint: fingerprint });
    if (job) navigate('/results');
  };

  return (
    <div className="preparation-layout">
      <div className="preparation-fields">
      {before}
      <section className="card" aria-label={t('settings.title')}>
        <header className="card-head"><h2>{t('screen.flow.setup_options')}</h2></header>
        <p className="muted small">{t('screen.flow.defaults_help')}</p>
        <fieldset className="plain-fieldset" disabled={state.busy || running}>
        {workspace.data.clamped?.time_limit ? (
          <p className="warning">{t('settings.time_limit.clamped', { loaded: workspace.data.clamped.loaded_limit, seconds: 60 })}</p>
        ) : null}
        <div className="grid">
          <NumberField label={t('settings.time_limit')} value={limits} min={0} max={60} step={1}
            help={t('settings.time_limit.value', { seconds: num(limits) })}
            onChange={(v) => update((c) => { if (mode === 'fresh') c.fresh.limit = v; else c.repair.limit = v; })} />
          {mode === 'fresh' ? (
            <>
              <label className="field check">
                <input type="checkbox" checked={draft.fresh.optimize} onChange={(e) => update((c) => { c.fresh.optimize = e.target.checked; })} />
                <span>{t('settings.improve.label')}</span>
              </label>
              {draft.fresh.optimize ? (
                <NumberField label={t('settings.improve.time_limit')} value={draft.fresh.improve_limit} min={0} max={10} step={1}
                  help={t('settings.improve.value', { seconds: num(draft.fresh.improve_limit) })}
                  onChange={(v) => update((c) => { c.fresh.improve_limit = v; })} />
              ) : null}
            </>
          ) : null}
        </div>

        {workspace.data.formulation === 'ud2' ? <p>{t('ud2.fixed')}</p> : <details className="advanced">
          <summary>{t(mode === 'fresh' ? 'screen.setup.advanced' : 'screen.repair.advanced')}</summary>
          {workspace.data.clamped?.weights ? <p className="warning">{t('settings.weights.clamped', { maximum: 100 })}</p> : null}
          {mode === 'repair' ? (
            <>
              <p className="muted small">{t('settings.repair.weights.help')}</p>
              <div className="grid">
                <NumberField label={t('settings.repair.weight.day')} value={draft.repair.costs.day} min={0} max={100}
                  onChange={(v) => update((c) => { c.repair.costs.day = v; })} />
                <NumberField label={t('settings.repair.weight.period')} value={draft.repair.costs.period} min={0} max={100}
                  onChange={(v) => update((c) => { c.repair.costs.period = v; })} />
                <NumberField label={t('settings.repair.weight.room')} value={draft.repair.costs.room} min={0} max={100}
                  onChange={(v) => update((c) => { c.repair.costs.room = v; })} />
              </div>
            </>
          ) : null}
          <h3>{t('settings.preferences.title')}</h3>
          <p className="muted small">{t('settings.weights.help')}</p>
          <div className="grid">
            <NumberField label={t('settings.weight.late')} value={draft.weights.late_periods} min={0} max={100}
              onChange={(v) => update((c) => { c.weights.late_periods = v; })} />
            <NumberField label={t('settings.weight.gaps')} value={draft.weights.student_gaps} min={0} max={100}
              onChange={(v) => update((c) => { c.weights.student_gaps = v; })} />
            <NumberField label={t('settings.weight.preference')} value={draft.weights.preference_penalty} min={0} max={100}
              onChange={(v) => update((c) => { c.weights.preference_penalty = v; })} />
          </div>
        </details>}

        <p className="muted small">{t('web.setup.time_range')}</p>
        <div className="row wrap">
          <button type="button" className="secondary" disabled={!dirty || state.busy} onClick={() => void save()}>{t('web.setup.save')}</button>
          <button type="button" className="link" disabled={!dirty} onClick={() => setDraft(null)}>{t('web.setup.revert')}</button>
        </div>
        </fieldset>
      </section>

      {mode === 'fresh' && workspace.data.formulation !== 'ud2' ? (
        <details className="card conditions-card" open={editorPending || undefined}>
          <summary><strong>{t('screen.setup.conditions')}</strong><span className="muted small">{t('screen.flow.optional')}</span></summary>
          <p className="muted small">{t('settings.hard.help')}</p>
          <IncidentEditor />
        </details>
      ) : null}
      </div>

      <PreparationSummary items={review} pending={dirty || editorPending || blocked}>
        <h2>{dirty || editorPending ? t('web.setup.pending_title') : blocked ? t('screen.flow.baseline_missing') : mode === 'fresh' ? t('screen.setup.ready') : t('screen.flow.repair_ready')}</h2>
        {blocked ? <p className="warning">{t('run.blocked.previous')}</p> : null}
        {dirty ? <p className="warning" role="status">{t('web.setup.pending_help')}</p> : null}
        {editorPending ? <p className="warning" role="status">{t(mode === 'fresh' ? 'screen.setup.drafts' : 'screen.repair.pending_blocked')}</p> : null}
        {!dirty && !editorPending ? <p className="muted small">{t('screen.flow.run_help')}</p> : null}
        <button type="button" className="primary" disabled={dirty || editorPending || running || blocked || state.busy || !fingerprint}
          onClick={() => void run()}>
          {running ? t(mode === 'fresh' ? 'job.run_fresh' : 'job.run_repair') : t(mode === 'fresh' ? 'run.fresh' : 'web.repair.run')}
        </button>
        <p className="muted small">{t('screen.flow.run_budget', { seconds: num(limits) })}
          {mode === 'fresh' && draft.fresh.optimize ? ` ${t('screen.flow.improve_budget', { seconds: num(draft.fresh.improve_limit) })}` : ''}</p>
        {limits === 0 ? <p className="warning small">{t('settings.time_limit.zero')}</p> : null}
      </PreparationSummary>
    </div>
  );
}
