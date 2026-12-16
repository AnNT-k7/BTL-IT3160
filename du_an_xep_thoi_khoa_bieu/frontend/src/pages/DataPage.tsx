import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { api } from '../api/client';
import { jobActive, useStore } from '../app/store';
import { Issues, Section } from '../components/common';
import { PageHeading } from '../components/workflow';
import { t } from '../copy/t';
import type { Mode, TableView } from '../types/api';

const TABLES = ['sessions', 'rooms', 'availability', 'preferences', 'locks', 'outages', 'previous'] as const;
const PAGE = 50;

function TableBrowser({ revision }: { revision: number }) {
  const [kind, setKind] = useState<(typeof TABLES)[number]>('sessions');
  const [filter, setFilter] = useState('');
  const [offset, setOffset] = useState(0);
  const [view, setView] = useState<TableView | null>(null);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setView(null);
    setFailed(false);
    const timer = window.setTimeout(() => {
      api.table(kind, filter.slice(0, 128), offset, PAGE, false, controller.signal)
        .then((next) => { setView(next); setFailed(false); })
        .catch((error) => { if ((error as Error).name !== 'AbortError') setFailed(true); });
    }, 200);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [kind, filter, offset, revision, retry]);

  return (
    <div className="table-browser">
      <div className="row wrap">
        <label className="field inline">
          <span>{t('screen.data.table')}</span>
          <select value={kind} onChange={(e) => { setKind(e.target.value as typeof kind); setOffset(0); }}>
            {TABLES.map((name) => <option key={name} value={name}>{t(`screen.data.table.${name}`)}</option>)}
          </select>
        </label>
        <label className="field inline grow">
          <span>{t('screen.data.filter')}</span>
          <input type="search" maxLength={128} value={filter} onChange={(e) => { setFilter(e.target.value); setOffset(0); }} />
        </label>
      </div>
      {failed ? <div className="row wrap"><p className="warning">{t('web.data.table.failed')}</p>
        <button type="button" className="secondary" onClick={() => setRetry((n) => n + 1)}>{t('web.data.action.retry')}</button></div> : null}
      {!view && !failed ? <p className="muted" role="status">{t('web.data.table.loading')}</p> : null}
      {view && view.rows.length === 0 ? <p className="muted">{t('screen.data.empty_table')}</p> : null}
      {view && view.rows.length > 0 ? (
        <>
          <div className="scroll">
            <table>
              <thead><tr>{view.columns.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
              <tbody>
                {view.rows.map((row, i) => (
                  <tr key={i}>{row.map((cell, j) => <td key={j}>{cell === null ? '' : String(cell)}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="row">
            <span className="muted small">{t('screen.data.rows', { shown: view.rows.length, total: view.total })}</span>
            <button type="button" className="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
              {t('web.data.prev_page')}
            </button>
            <button type="button" className="secondary" disabled={offset + PAGE >= view.total} onClick={() => setOffset(offset + PAGE)}>
              {t('web.data.next_page')}
            </button>
          </div>
        </>
      ) : null}
    </div>
  );
}

export function DataPage() {
  const { state, mutate } = useStore();
  const navigate = useNavigate();
  const fileInput = useRef<HTMLInputElement>(null);
  const workspace = state.workspace!;
  const data = workspace.data;
  const locked = state.busy || jobActive(state.job);
  const sampleName = workspace.mode === 'fresh' ? 'demo' : 'repair_demo';
  const sampleSelected = workspace.source === sampleName;

  const setMode = (mode: Mode) => {
    if (mode !== workspace.mode) void mutate((rev) => api.setMode(rev, mode));
  };
  const upload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const list = Array.from(files);
    await mutate((rev) => api.upload(rev, list));
    if (fileInput.current) fileInput.current.value = '';
  };

  return (
    <div className="page">
      <PageHeading step={1} title={t('screen.data.title')} description={t('screen.flow.data_intro')} />
      <Section title={t('task.label')}>
        <div className="choices" role="radiogroup" aria-label={t('task.label')}>
          {(['fresh', 'repair'] as Mode[]).map((mode) => (
            <label key={mode} className={`choice ${workspace.mode === mode ? 'selected' : ''}`}>
              <input type="radio" name="task" aria-label={t(`task.${mode}`)} checked={workspace.mode === mode} disabled={locked || (data.formulation === 'ud2' && mode === 'repair')} onChange={() => setMode(mode)} />
              <span><strong>{t(`task.${mode}`)}</strong><span className="choice-description">{t(`task.${mode}.help`)}</span>
                <span className="choice-route">{t(`screen.flow.route.${mode}`)} <span aria-hidden="true">→</span></span></span>
            </label>
          ))}
        </div>
      </Section>

      <Section title={t('data.source.label')}>
        {workspace.source ? <p className="muted small">{t('screen.flow.source_active', { source: t(workspace.source === 'upload' ? 'data.source.upload' : workspace.source === 'demo' ? 'data.source.demo' : 'data.source.repair') })}</p> : null}
        <div className="source-grid">
          <div className={`source-option ${sampleSelected ? 'source-current' : ''}`}>
            <span className="eyebrow">{t('screen.flow.sample_eyebrow')}</span>
            <h3>{t(workspace.mode === 'fresh' ? 'data.source.demo' : 'data.source.repair')}</h3>
            <p className="muted small">{t(workspace.mode === 'fresh' ? 'screen.flow.sample_fresh_help' : 'data.sample.repair.help')}</p>
            <button type="button" className="secondary" disabled={locked} onClick={() => void mutate((rev) => api.useSample(rev, sampleName))}>
              {t(workspace.mode === 'fresh' ? 'data.sample.demo' : 'data.sample.repair')}
            </button>
            {sampleSelected ? <span className="source-selected">✓ {t('screen.flow.source_current')}</span> : null}
          </div>
        <div className={`source-option ${workspace.source === 'upload' ? 'source-current' : ''}`}>
          <span className="eyebrow">{t('screen.flow.own_eyebrow')}</span>
          <h3>{t('data.source.upload')}</h3>
          <p className="muted small">{t('web.data.upload.help')}</p>
          <p className="muted small">{t('ud2.upload')}</p>
        <div className="field upload-control">
          <span id="upload-label">{t('data.upload.label')}</span>
          <div className="row wrap">
            <label className={`button secondary file-button ${locked ? 'disabled' : ''}`}>
              {t('web.data.upload.choose')}
              <input ref={fileInput} className="sr-only" type="file" multiple aria-labelledby="upload-label"
                accept=".csv,.json,.ectt,.ctt,text/csv,application/json" disabled={locked}
                onChange={(e) => void upload(e.target.files)} />
            </label>
          </div>
          <small className="muted">{t('web.data.upload.limits')}</small>
          <a className="text-link" href={api.templatesUrl} download>{t('data.templates.download')} ↓</a>
        </div>
        </div>
        </div>
        <details className="advanced">
          <summary>{t('data.templates.title')}</summary>
          <ul className="compact small">
            <li>{t('data.checklist.required')}</li>
            <li>{t('data.checklist.optional')}</li>
            <li>{t('data.upload.encoding')}</li>
          </ul>
        </details>
        {workspace.source === 'upload' ? (
          <div>
            <h3>{t('data.checklist.title')}</h3>
            <ul className="files">
              {data.required.concat(data.optional).map((name) => {
                const present = data.files.includes(name);
                if (!present && !data.required.includes(name)) return null;
                return (
                  <li key={name} className={present ? 'ok' : 'missing'}>
                    {present ? t('data.checklist.present', { filename: name }) : t('data.checklist.missing', { filename: name })}
                    {present ? (
                      <button type="button" className="link" disabled={locked} onClick={() => void mutate((rev) => api.removeFile(rev, name))}>
                        {t('web.data.remove_file', { filename: name })}
                      </button>
                    ) : null}
                  </li>
                );
              })}
            </ul>
            {data.files.length ? (
              <button type="button" className="secondary" disabled={locked} onClick={() => void mutate((rev) => api.clearFiles(rev))}>
                {t('data.upload.clear')}
              </button>
            ) : null}
          </div>
        ) : null}
      </Section>

      <div className={`data-readiness ${data.status === 'READY' ? 'is-ready' : ''}`}>
      <Section title={data.status === 'READY' ? t('data.ready') : t(`outcome.${data.status}.title`)}>
        <p>{data.status === 'READY' ? t(`screen.data.ready.${workspace.mode}`) : t(`outcome.${data.status}.meaning`)}</p>
        <Issues items={data.issues} />
        {data.summary ? <p><strong>{t('data.summary', { ...data.summary })}</strong></p> : null}
        {data.formulation === 'ud2' ? <p>{t('ud2.help')}</p> : null}
        {data.status === 'READY' ? (
          <div className="row wrap">
            {workspace.mode === 'repair' ? (
              <button type="button" aria-label={t('nav.go.repair')} disabled={locked} onClick={() => navigate('/repair')}>{t('nav.go.repair')} <span aria-hidden="true">→</span></button>
            ) : (
              <button type="button" aria-label={t('nav.continue.setup')} disabled={locked} onClick={() => navigate('/setup')}>{t('nav.continue.setup')} <span aria-hidden="true">→</span></button>
            )}
          </div>
        ) : <p className="muted">{t(`outcome.${data.status}.next`)}</p>}
      </Section>
      </div>

      {data.status === 'READY' ? (
        <details className="card data-details">
          <summary><strong>{t('screen.data.details')}</strong><span className="muted small">{t('screen.flow.inspect_data')}</span></summary>
          <TableBrowser key={`${workspace.id}:${data.generation}`} revision={workspace.revision} />
        </details>
      ) : null}
    </div>
  );
}
