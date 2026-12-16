import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router';
import { ApiError, api, saveBlob } from '../api/client';
import { errorNotice, jobActive, useStore } from '../app/store';
import { Section } from '../components/common';
import { PageHeading } from '../components/workflow';
import { FEASIBLE_STATES } from '../app/workflow';
import { num, t } from '../copy/t';
import type { Mode, RecordRow, ResultView } from '../types/api';

type By = 'room' | 'teacher' | 'group';

function keysOf(record: RecordRow, by: By) {
  return by === 'room' ? [record.room_id] : by === 'teacher' ? [record.teacher_id]
    : record.curriculum_ids?.length ? record.curriculum_ids : [record.group_id || '—'];
}

function Grid({ result }: { result: ResultView }) {
  const schedule = result.schedule!;
  const [by, setBy] = useState<By>('room');
  const [layout, setLayout] = useState<'week' | 'list'>('week');
  const [changedOnly, setChangedOnly] = useState(false);
  const keys = useMemo(() => [...new Set(schedule.records.flatMap((r) => keysOf(r, by)))].sort(), [schedule, by]);
  const [selected, setSelected] = useState('');
  const active = keys.includes(selected) ? selected : layout === 'week' ? keys[0] ?? '' : '';
  const records = schedule.records.filter((r) => (!changedOnly || r.changed) && (!active || keysOf(r, by).includes(active)));
  const periods = Array.from({ length: schedule.periods_per_day }, (_, i) => i + 1);

  const cell = (day: string, period: number) =>
    records.filter((r) => r.day === day && period >= r.start_period && period < r.start_period + r.duration);

  return (
    <div>
      <div className="row wrap">
        <label className="field inline">
          <span>{t('view.layout')}</span>
          <select value={layout} onChange={(e) => { setLayout(e.target.value as 'week' | 'list'); setSelected(''); }}>
            <option value="week">{t('view.week')}</option>
            <option value="list">{t('view.list')}</option>
          </select>
        </label>
        <label className="field inline">
          <span>{t('view.by')}</span>
          <select value={by} onChange={(e) => { setBy(e.target.value as By); setSelected(''); }}>
            <option value="room">{t('view.room')}</option>
            <option value="teacher">{t('view.teacher')}</option>
            <option value="group">{t('view.group')}</option>
          </select>
        </label>
          <label className="field inline">
            <span>{t('view.choose')}</span>
            <select value={active} onChange={(e) => setSelected(e.target.value)}>
              {layout === 'list' ? <option value="">{t('screen.flow.all_entities')}</option> : null}
              {keys.map((k) => <option key={k} value={k}>{k}</option>)}
            </select>
          </label>
        {result.changes ? (
          <label className="field check inline">
            <input type="checkbox" checked={changedOnly} onChange={(e) => setChangedOnly(e.target.checked)} />
            <span>{t('view.changes_only')}</span>
          </label>
        ) : null}
      </div>
      <p className="muted small">{t('screen.flow.export_scope')}</p>
      {records.length === 0 ? <p className="empty-state">{t('screen.flow.no_rows')}</p> : layout === 'week' ? (
        <div className="scroll">
          <table className="timetable">
            <thead>
              <tr><th scope="col">{t('view.period')}</th>{schedule.days.map((d) => <th key={d} scope="col">{d}</th>)}</tr>
            </thead>
            <tbody>
              {periods.map((p) => (
                <tr key={p}>
                  <th scope="row">{p}</th>
                  {schedule.days.map((d) => (
                    <td key={d}>
                      {cell(d, p).map((r) => (
                        <div key={r.session_id} className={`slot ${r.changed ? 'changed' : ''} ${r.locked ? 'locked' : ''}`}>
                          <strong>{r.course_id}</strong> <span className="muted">{r.session_id}</span>
                          <div className="small">{r.teacher_id} · {r.group_id} · {r.room_id}</div>
                          {r.locked ? <span className="badge">{t('view.locked_mark')}</span> : null}
                          {r.changed ? <span className="badge warn">{t('view.changed_mark')}</span> : null}
                        </div>
                      ))}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{t('view.session')}</th><th>{t('view.col.course')}</th><th>{t('view.col.teacher')}</th>
                <th>{t('view.col.group')}</th><th>{t('view.day')}</th><th>{t('view.col.start')}</th>
                <th>{t('view.col.duration')}</th><th>{t('view.col.room')}</th><th>{t('view.col.marks')}</th>
              </tr>
            </thead>
            <tbody>
              {records.map((r) => (
                <tr key={r.session_id}>
                  <td className="id">{r.session_id}</td><td className="id">{r.course_id}</td><td className="id">{r.teacher_id}</td><td className="id">{r.group_id}</td>
                  <td>{r.day}</td><td>{r.start_period}</td><td>{r.duration}</td><td className="id">{r.room_id}</td>
                  <td>{[r.locked ? t('view.locked_mark') : '', r.changed ? t('view.changed_mark') : ''].filter(Boolean).join(' ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {records.length === 0 ? <p className="muted">{t('view.no_matches')}</p> : null}
    </div>
  );
}

function Explain({ mode, result }: { mode: Mode; result: ResultView }) {
  const { state } = useStore();
  const dims = state.workspace!.data.dims!;
  const records = result.schedule!.records;
  const [sessionId, setSessionId] = useState(records[0]?.session_id ?? '');
  const [day, setDay] = useState(dims.days[0] ?? '');
  const [period, setPeriod] = useState(1);
  const [room, setRoom] = useState(dims.room_ids[0] ?? '');
  const [answer, setAnswer] = useState<{ allowed: boolean; reasons: string[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <div>
      <div className="row wrap">
        <label className="field inline"><span>{t('view.session')}</span>
          <select value={sessionId} onChange={(e) => { setSessionId(e.target.value); setAnswer(null); }}>
            {records.map((r) => <option key={r.session_id} value={r.session_id}>{r.session_id}</option>)}
          </select></label>
        <label className="field inline"><span>{t('view.day')}</span>
          <select value={day} onChange={(e) => { setDay(e.target.value); setAnswer(null); }}>
            {dims.days.map((d) => <option key={d}>{d}</option>)}
          </select></label>
        <label className="field inline"><span>{t('view.period')}</span>
          <select value={period} onChange={(e) => { setPeriod(Number(e.target.value)); setAnswer(null); }}>
            {Array.from({ length: dims.periods_per_day }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
          </select></label>
        <label className="field inline"><span>{t('view.col.room')}</span>
          <select value={room} onChange={(e) => { setRoom(e.target.value); setAnswer(null); }}>
            {dims.room_ids.map((r) => <option key={r}>{r}</option>)}
          </select></label>
        <button type="button" className="secondary" onClick={async () => {
          try {
            setError(null);
            setAnswer(await api.explain(mode, { session_id: sessionId, day, start_period: period, room_id: room }));
          } catch (e) {
            setError(errorNotice(e).text);
          }
        }}>{t('web.results.explain.check')}</button>
      </div>
      <p className="muted small">{t('explain.scope')}</p>
      {error ? <p className="warning">{error}</p> : null}
      {answer ? (
        answer.allowed ? <p className="ok" role="status">✓ {t('explain.allowed')}</p> : (
          <ul className="issues">{answer.reasons.map((reason, i) => <li key={i}>{reason}</li>)}</ul>
        )
      ) : null}
    </div>
  );
}

function Exports({ mode, result }: { mode: Mode; result: ResultView }) {
  const { setNotice } = useStore();
  const [busy, setBusy] = useState(false);
  const get = async (name: string, confirmFormula = false) => {
    setBusy(true);
    try {
      const { blob, filename } = await api.exportFile(mode, name, confirmFormula);
      saveBlob(blob, filename);
    } catch (error) {
      if (error instanceof ApiError && error.code === 'formula_confirm') {
        if (window.confirm(t('web.results.export.confirm'))) await get(name, true);
      } else {
        setNotice(errorNotice(error));
      }
    } finally {
      setBusy(false);
    }
  };
  return (
    <div>
      <div className="row wrap">
        <button type="button" disabled={busy} onClick={() => void get('schedule_safe.csv')}>{t('export.safe_button')}</button>
        <details className="export-more"><summary>{t('screen.flow.other_exports')}</summary>
        <div className="export-options">
        <button type="button" className="secondary" disabled={busy} onClick={() => void get('schedule.csv')}>{t('export.canonical_button')}</button>
        {result.changes ? (
          <button type="button" className="secondary" disabled={busy} onClick={() => void get('changes.csv')}>{t('export.changes_button')}</button>
        ) : null}
        <button type="button" className="secondary" disabled={busy} onClick={() => void get('report.txt')}>{t('export.summary_button')}</button>
        </div>
        <p className="muted small">{t('export.safe_help')} {t('export.canonical_help')}</p>
        </details>
      </div>
      {result.formula_risk ? <p className="warning small">{t('web.results.export.formula_warning')}</p> : null}
    </div>
  );
}

function Recovery({ mode, result }: { mode: Mode; result: ResultView }) {
  const { state, runJob, mutate } = useStore();
  const workspace = state.workspace!;
  const fingerprint = workspace.fingerprints[mode];
  const running = jobActive(state.job) || state.busy;
  const [allowed, setAllowed] = useState<string[]>(['unlock', 'open_room', 'open_availability']);
  const diagnosis = result.diagnosis;
  const suggestions = result.suggestions;
  return (
    <>
      <Section title={t('screen.results.diagnosis')}>
        <p className="muted small">{t('diagnose.scope')}</p>
        {diagnosis?.status === 'done' ? (
          <>
            {diagnosis.proofs.length ? <><h3>{t('diagnose.proofs')}</h3><ul>{diagnosis.proofs.map((m, i) => <li key={i}>{m}</li>)}</ul></> : null}
            {diagnosis.evidence.length ? <><h3>{t('diagnose.evidence')}</h3><ul>{diagnosis.evidence.map((m, i) => <li key={i}>{m}</li>)}</ul></> : null}
            {!diagnosis.proofs.length && !diagnosis.evidence.length ? <p>{t('diagnose.empty')}</p> : null}
          </>
        ) : diagnosis?.status === 'running' ? <p>{t('diagnose.running')}</p>
          : diagnosis && diagnosis.status !== 'not_requested' ? <p>{t('diagnose.incomplete')}</p>
            : <p className="muted">{t('diagnose.not_requested')}</p>}
        <button type="button" className="secondary" disabled={running || !fingerprint || !result.result_id}
          onClick={() => void runJob({ kind: 'diagnose', mode, expected_fingerprint: fingerprint, target: 'result', result_id: result.result_id })}>
          {t('diagnose.run')}
        </button>
      </Section>
      <Section title={t('suggest.title')}>
        <p className="muted small">{t('settings.suggestions.help')}</p>
        <div className="row wrap" role="group" aria-label={t('suggest.allowed')}>
          {['unlock', 'open_room', 'open_availability'].map((family) => (
            <label key={family} className="pill">
              <input type="checkbox" checked={allowed.includes(family)}
                onChange={(e) => setAllowed(e.target.checked ? [...allowed, family] : allowed.filter((f) => f !== family))} />
              {t(`suggest.family.${family}`)}
            </label>
          ))}
          <button type="button" className="secondary" disabled={running || !allowed.length || !fingerprint || !result.result_id}
            onClick={() => void runJob({
              kind: 'suggest', mode, expected_fingerprint: fingerprint, result_id: result.result_id,
              suggest: { allowed, max_trials: 20, time_limit: 10 },
            })}>
            {t('suggest.find')}
          </button>
        </div>
        {suggestions?.status === 'running' ? <p>{t('web.results.suggest.running')}</p> : null}
        {suggestions?.status === 'done' && suggestions.items.length === 0 ? <p>{t('suggest.empty')}</p> : null}
        {suggestions && ['failed', 'cancelled'].includes(suggestions.status) ? <p>{t('web.results.suggest.incomplete')}</p> : null}
        {suggestions?.items.length ? (
          <ul className="proposals">
            {suggestions.items.map((item) => (
              <li key={item.proposal_id}>
                <strong>{t(`suggest.status.${item.status}`)}</strong> — {item.description}
                {item.impact && mode === 'repair' ? (
                  <span className="muted">{t('suggest.impact', { moved: item.impact.changed, cost: num(item.impact.cost) })}</span>
                ) : null}
                {item.status === 'FEASIBLE' ? (
                  <button type="button" className="secondary" disabled={running} onClick={() => {
                    if (window.confirm(t('suggest.confirm'))) {
                      void mutate((rev) => api.applyProposal(rev, mode, item.proposal_id, result.result_id!), t('suggest.applied'));
                    }
                  }}>{t('suggest.apply')}</button>
                ) : null}
              </li>
            ))}
          </ul>
        ) : null}
      </Section>
    </>
  );
}

type Pane = 'schedule' | 'changes' | 'compare';

const KIND_KEY: Record<string, string> = {
  changed: 'change.moved', unchanged: 'change.retained', added: 'change.added', removed: 'change.removed',
};

function slotText(slot: { day: string; start_period: number; room_id: string } | null) {
  return slot ? t('view.slot', { day: slot.day, period: slot.start_period, room: slot.room_id }) : '—';
}

/** One selected view at a time: the new schedule, its changes, or a before/after comparison. */
function ResultPanes({ result }: { result: ResultView }) {
  const [pane, setPane] = useState<Pane>('schedule');
  const changes = result.changes;
  const panes: Pane[] = changes ? ['schedule', 'changes', 'compare'] : ['schedule'];
  const active: Pane = panes.includes(pane) ? pane : 'schedule';
  const moved = changes ? changes.rows.filter((r) => r.kind !== 'unchanged') : [];
  return (
    <Section title={t(`web.results.pane.${active}`)}>
      {panes.length > 1 ? (
        <div className="choices compact" role="radiogroup" aria-label={t('view.compare')}>
          {panes.map((p) => (
            <label key={p} className={`pill ${active === p ? 'selected' : ''}`}>
              <input type="radio" name="result-pane" checked={active === p} onChange={() => setPane(p)} />
              {t(`web.results.pane.${p}`)}
            </label>
          ))}
        </div>
      ) : null}
      {active === 'schedule' ? <Grid result={result} /> : null}
      {active === 'changes' && changes ? (
        <>
          {result.costs ? <p className="muted small">{t('web.results.changes.costs', { ...result.costs })}</p> : null}
          {moved.length === 0 ? <p>{t('web.results.changes.empty')}</p> : (
            <div className="scroll">
              <table>
                <thead><tr><th>{t('view.session')}</th><th>{t('change.status')}</th><th>{t('change.before')}</th><th>{t('change.after')}</th><th>{t('change.col.cost')}</th></tr></thead>
                <tbody>
                  {moved.map((r) => (
                    <tr key={r.session_id}>
                      <td>{r.session_id}</td>
                      <td>{t(KIND_KEY[r.kind])}</td>
                      <td>{slotText(r.before)}</td>
                      <td>{slotText(r.after)}</td>
                      <td>{num(r.cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      ) : null}
      {active === 'compare' && changes ? (
        <div className="scroll">
          <table>
            <thead><tr><th>{t('view.session')}</th><th>{t('change.before')}</th><th>{t('change.after')}</th><th>{t('change.status')}</th></tr></thead>
            <tbody>
              {changes.rows.map((r) => (
                <tr key={r.session_id}>
                  <td>{r.session_id}</td>
                  <td>{slotText(r.before)}</td>
                  <td>{slotText(r.after)}</td>
                  <td>{t(KIND_KEY[r.kind])}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </Section>
  );
}

export function ResultsPage() {
  const { state, mutate } = useStore();
  const navigate = useNavigate();
  const workspace = state.workspace!;
  const mode = workspace.mode;
  const [loaded, setLoaded] = useState<{ key: string; view: ResultView } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const requestKey = `${workspace.id}:${mode}:${workspace.revision}:${state.resultsVersion}:${retry}`;
  const result = loaded?.key === requestKey ? loaded.view : null;

  useEffect(() => {
    let cancelled = false;
    api.result(mode).then((view) => { if (!cancelled) { setLoaded({ key: requestKey, view }); setLoadError(null); } })
      .catch(() => { if (!cancelled) setLoadError(requestKey); });
    return () => { cancelled = true; };
  }, [requestKey, mode]);

  const running = jobActive(state.job);
  const heading = <PageHeading step={3} title={t('screen.results.title')} description={t('screen.flow.results_intro')} />;
  if (loadError === requestKey) return <div className="page"><div className="results-page-heading">{heading}</div><Section title={t('screen.flow.load_failed')}>
    <p role="alert">{t('web.data.error.default')}</p><button type="button" onClick={() => setRetry((n) => n + 1)}>{t('web.data.action.retry')}</button>
  </Section></div>;
  if (!result || (running && ['solve', 'repair'].includes(state.job!.kind))) return <div className="page"><div className="results-page-heading">{heading}</div>
    <div className="card processing-state" role="status"><span className="loader" aria-hidden="true" />
      <h2>{t(running ? 'screen.flow.processing_title' : 'web.results.loading')}</h2>
      <p className="muted">{t(running ? 'screen.flow.processing_help' : 'screen.flow.loading_help')}</p></div>
  </div>;
  const stateKey = result.state;
  const feasible = FEASIBLE_STATES.has(stateKey);

  return (
    <div className="page">
      <div className="results-page-heading">{heading}{feasible ? <Exports mode={mode} result={result} /> : null}</div>
      <div className={`result-outcome ${feasible ? 'is-feasible' : ''}`}>
      <Section title={t(`outcome.${stateKey}.title`)} actions={result.elapsed !== null
        ? <span className="muted small">{t('result.elapsed', { seconds: num(result.elapsed) })}</span> : undefined}>
        <p>{t(`outcome.${stateKey}.meaning`)}</p>
        {stateKey === 'STALE' && result.stale_parts.length ? (
          <p className="warning">{t('result.stale_parts', { parts: result.stale_parts.map((p) => t(`result.stale.${p}`)).join(', ') })}</p>
        ) : null}
        {result.reference ? <p className="muted">{t('result.reference', { reference: result.reference })}</p> : null}
        {feasible && result.proof?.timed_out ? <p className="warning" role="status">{t('web.results.repair_timeout')}</p> : null}
        {!feasible ? <p className="muted">{t(`outcome.${stateKey}.next`)}</p> : null}
        <div className="row wrap">
          {['NO_DATA', 'INPUT_INVALID'].includes(stateKey) ? (
            <button type="button" onClick={() => navigate('/data')}>{t('screen.results.to_data')}</button>
          ) : (
            <button type="button" className={feasible ? 'secondary' : ''} disabled={running}
              onClick={() => navigate(mode === 'repair' ? '/repair' : '/setup')}>
              {t(mode === 'repair' ? 'screen.flow.repair_again' : 'screen.results.to_setup')}
            </button>
          )}
          {feasible && mode === 'fresh' && workspace.data.formulation !== 'ud2' ? (
            <button type="button" className="secondary" disabled={running || state.busy} onClick={async () => {
              // One atomic request: adopting the result also switches the workspace to repair.
              if (await mutate((rev) => api.adoptBaseline(rev, 'fresh'), t('web.repair.baseline.adopt'))) navigate('/repair');
            }}>{t('screen.results.to_repair')}</button>
          ) : null}
        </div>
      </Section>
      </div>

      {feasible && result.quality ? <dl className="metrics result-metrics" aria-label={t('metric.title')}>
        <div><dt>{t('metric.utility')}</dt><dd>{num(result.quality.total)}</dd><small>{t('screen.flow.lower_better')}</small></div>
        <div><dt>{t(result.quality.formulation === 'ud2' ? 'ud2.capacity' : result.changes ? 'screen.flow.moved_count' : 'metric.late')}</dt><dd>{num(result.quality.formulation === 'ud2' ? result.quality.room_capacity ?? 0 : result.changes ? result.changes.counts.moved : result.quality.late)}</dd></div>
        <div><dt>{t(result.quality.formulation === 'ud2' ? 'ud2.stability' : result.changes ? 'metric.cost' : 'metric.gaps')}</dt><dd>{num(result.quality.formulation === 'ud2' ? result.quality.room_stability ?? 0 : result.changes ? result.changes.counts.cost : result.quality.gaps)}</dd></div>
      </dl> : null}

      {feasible && result.schedule ? <ResultPanes result={result} /> : null}

      {feasible && result.quality ? (
        <details className="card quality-details">
          <summary><strong>{t('metric.title')}</strong><span className="muted small">{t('screen.flow.quality_details')}</span></summary>
          <dl className="metrics">
            <div><dt>{t('metric.utility')}</dt><dd>{num(result.quality.total)}</dd></div>
            {result.quality.formulation === 'ud2' ? <>
              <div><dt>{t('ud2.capacity')}</dt><dd>{num(result.quality.room_capacity ?? 0)}</dd></div>
              <div><dt>{t('ud2.stability')}</dt><dd>{num(result.quality.room_stability ?? 0)}</dd></div>
              <div><dt>{t('ud2.days')}</dt><dd>{num(result.quality.min_working_days ?? 0)}</dd></div>
              <div><dt>{t('ud2.isolated')}</dt><dd>{num(result.quality.isolated_lectures ?? 0)}</dd></div>
            </> : <>
              <div><dt>{t('metric.late')}</dt><dd>{num(result.quality.late)}</dd></div>
              <div><dt>{t('metric.gaps')}</dt><dd>{num(result.quality.gaps)}</dd></div>
              <div><dt>{t('metric.preference')}</dt><dd>{num(result.quality.preference)}</dd></div>
            </>}
            {result.previous_utility !== null ? (
              <div><dt>{t('metric.previous_utility')}</dt><dd>{num(result.previous_utility)}</dd></div>
            ) : null}
          </dl>
          <p className="muted small">{t(result.quality.formulation === 'ud2' ? 'ud2.fixed' : 'metric.quality_help')}</p>
          {result.improvement ? (
            <p>{t('result.improved', { before: num(result.improvement.before), after: num(result.improvement.after) })}</p>
          ) : null}
          {result.changes ? (
            <p>{t('web.results.changes.summary', { ...result.changes.counts })} · {t('metric.cost')}: {num(result.changes.counts.cost)}</p>
          ) : null}
        </details>
      ) : null}

      {feasible ? (
        <details className="card explain-details"><summary><strong>{t('screen.results.explain')}</strong>
          <span className="muted small">{t('screen.flow.optional')}</span></summary><Explain mode={mode} result={result} /></details>
      ) : null}

      {['UNSAT', 'TIMEOUT'].includes(stateKey) && workspace.data.formulation !== 'ud2' ? <Recovery mode={mode} result={result} /> : null}
    </div>
  );
}
