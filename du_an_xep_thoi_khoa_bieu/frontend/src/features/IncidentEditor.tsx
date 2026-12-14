import { useEffect, useState } from 'react';
import { api } from '../api/client';
import {
  EDITORS, basePayload, defaultTarget, draftBound, draftKey, pendingList, targetBound, toOps,
  type EditorKind, type Fields, type PendingDraft,
} from '../app/drafts';
import { jobActive, useStore } from '../app/store';
import { t } from '../copy/t';

const LABELS: Record<EditorKind, string> = {
  availability: 'incident.availability', size: 'incident.size', outage: 'incident.outage', lock: 'incident.lock',
};

function Select({ label, value, options, onChange, placeholder }: {
  label: string; value: string; options: { value: string; label: string }[]; onChange: (value: string) => void;
  placeholder?: boolean;
}) {
  return (
    <label className="field inline">
      <span>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {placeholder ? <option value="">—</option> : null}
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );
}
const plain = (values: string[]) => values.map((v) => ({ value: v, label: v }));

function describe(draft: PendingDraft): string {
  const target = Object.values(draft.target).map(String).filter(Boolean).join(' · ');
  const extra = draft.editor === 'lock' ? String(draft.payload.session) : target;
  return extra ? `${t(LABELS[draft.editor])} (${extra})` : t(LABELS[draft.editor]);
}

/** Incident edits: one visible editor form; every unapplied value is kept per editor and
 * target in the app store (across routes in this tab) until it is applied or discarded. */
export function IncidentEditor() {
  const { state, mutate, editor, setNotice } = useStore();
  const workspace = state.workspace!;
  const dims = workspace.data.dims!;
  const edits = workspace.edits!;
  const disabled = state.busy || jobActive(state.job);
  const drafts = state.editors && state.editors.workspaceId === workspace.id ? state.editors : null;
  const pending = pendingList(drafts, workspace.id);
  const selected = drafts?.selected ?? null;
  const periods = Array.from({ length: dims.periods_per_day }, (_, i) => String(i + 1));
  const origin = t(edits.lock_origin === 'previous' ? 'incident.lock_from.previous' : 'incident.lock_from.fresh');

  // Drop drafts (and shown targets) whose entities disappeared from the current data.
  useEffect(() => {
    const gone = pending.filter((d) => !draftBound(d, dims, edits)).map((d) => draftKey(d.editor, d.target));
    if (gone.length) {
      editor({ op: 'drop', keys: gone });
      setNotice({ kind: 'warning', text: t('nav.drafts.discarded') });
    }
    for (const kind of EDITORS) {
      const shown = drafts?.targets[kind];
      if (shown && !targetBound(kind, shown, dims)) editor({ op: 'target', editor: kind, target: defaultTarget(kind, dims) });
    }
  }); // runs after every render; each branch only fires when something is actually unbound

  // Effective sizes of sessions, loaded for the current revision only (preloading is not an edit).
  const [sizes, setSizes] = useState<{ revision: number; values: Record<string, number> }>({ revision: -1, values: {} });
  const sizeValues = sizes.revision === workspace.revision ? sizes.values : {};

  const target: Fields = selected ? (drafts?.targets[selected] ?? defaultTarget(selected, dims)) : {};
  const key = selected ? draftKey(selected, target) : '';
  const draft = selected ? drafts?.pending[key] : undefined;
  const sizeSession = selected === 'size' ? String(target.session ?? '') : '';
  const base = selected ? basePayload(selected, sizeSession ? sizeValues[sizeSession] : undefined) : {};
  const payload: Fields = draft?.payload ?? base;

  const sizeKnown = sizeSession in sizeValues;
  useEffect(() => {
    if (!sizeSession || sizeKnown) return;
    const controller = new AbortController();
    const revision = workspace.revision;
    api.table('sessions', sizeSession, 0, 20, true, controller.signal).then((view) => {
      const column = view.columns.indexOf('size');
      const row = view.rows.find((r) => r[0] === sizeSession);
      if (!row || column < 0) return;
      setSizes((old) => ({
        revision, values: { ...(old.revision === revision ? old.values : {}), [sizeSession]: Number(row[column]) },
      }));
    }).catch(() => { /* the field stays empty; apply stays disabled */ });
    return () => controller.abort();
  }, [sizeSession, sizeKnown, workspace.revision]);

  const setTarget = (fields: Fields) => {
    if (selected) editor({ op: 'target', editor: selected, target: { ...target, ...fields } });
  };
  const setPayload = (fields: Fields) => {
    if (!selected) return;
    // A draft compares against the base it was started from (e.g. the size shown at that time).
    editor({ op: 'payload', editor: selected, target, payload: { ...payload, ...fields }, base: draft?.base ?? base });
  };
  const open = (d: PendingDraft) => {
    editor({ op: 'select', editor: d.editor });
    editor({ op: 'target', editor: d.editor, target: d.target });
  };

  const ops = selected ? toOps(selected, target, payload) : null;
  // Availability is an explicit choice even with its default value; others need a change.
  const appliable = !!ops && (!!draft || selected === 'availability');
  const apply = async () => {
    if (!selected || !ops || !appliable) return;
    const appliedKey = key;
    if (await mutate((rev) => api.edits(rev, ops), t('web.data.draft.saved'))) {
      editor({ op: 'drop', keys: [appliedKey] });
    }
  };
  const discard = () => {
    if (!draft) return;
    editor({ op: 'drop', keys: [key] });
    setNotice({ kind: 'info', text: t('web.data.draft.discarded') });
  };

  const lockable = edits.lock_candidates.filter((c) => !edits.locks.some((l) => l.session_id === c.session_id));
  const userOutages = edits.outages.filter((o) => o.source === 'user');

  return (
    <div className="editor">
      <p className="muted small">{t(workspace.mode === 'repair' ? 'incident.help.repair' : 'incident.help.fresh')}</p>
      {edits.count ? <p>{t('incident.count', { count: edits.count })}</p> : null}
      <div className="choices compact" role="radiogroup" aria-label={t('screen.repair.choose_change')}>
        <span className="muted">{t('screen.repair.choose_change')}</span>
        {EDITORS.map((kind) => (
          <label key={kind} className={`pill ${selected === kind ? 'selected' : ''}`}>
            <input type="radio" name="editor" checked={selected === kind} disabled={disabled}
              onChange={() => editor({ op: 'select', editor: kind })} />
            {t(LABELS[kind])}
          </label>
        ))}
      </div>
      {pending.length ? (
        <div className="notice notice-warning" role="status">
          <span>
            {t('nav.drafts.pending')}{' '}
            {pending.map((d) => {
              const k = draftKey(d.editor, d.target);
              return (
                <button key={k} type="button" className="link" aria-current={k === key || undefined}
                  onClick={() => open(d)}>{describe(d)}</button>
              );
            })}
          </span>
        </div>
      ) : null}

      {selected ? (
        <fieldset disabled={disabled}>
          <legend>{t(LABELS[selected])}</legend>
          {selected === 'availability' ? (
            <div className="row wrap">
              <Select label={t('view.col.teacher')} value={String(target.teacher)} options={plain(dims.teacher_ids)} onChange={(v) => setTarget({ teacher: v })} />
              <Select label={t('view.day')} value={String(target.day)} options={plain(dims.days)} onChange={(v) => setTarget({ day: v })} />
              <Select label={t('view.period')} value={String(target.period)} options={plain(periods)} onChange={(v) => setTarget({ period: v })} />
              <Select label={t('incident.availability')} value={payload.available ? 'free' : 'busy'}
                options={[{ value: 'busy', label: t('incident.mark_busy') }, { value: 'free', label: t('incident.mark_free') }]}
                onChange={(v) => setPayload({ available: v === 'free' })} />
            </div>
          ) : null}
          {selected === 'size' ? (
            <div className="row wrap">
              <Select label={t('view.session')} value={String(target.session)} options={plain(dims.session_ids)} placeholder
                onChange={(v) => setTarget({ session: v })} />
              <label className="field inline">
                <span>{t('incident.size_value')}</span>
                <input type="number" min={0} max={2147483647} step={1} value={String(payload.size)} disabled={!target.session}
                  onChange={(e) => setPayload({ size: e.target.value === '' ? '' : Math.trunc(Number(e.target.value)) })} />
              </label>
            </div>
          ) : null}
          {selected === 'outage' ? (
            <div className="row wrap">
              <Select label={t('view.room')} value={String(target.room)} options={plain(dims.room_ids)} onChange={(v) => setTarget({ room: v })} />
              <Select label={t('view.day')} value={String(target.day)} options={plain(dims.days)} onChange={(v) => setTarget({ day: v })} />
              <div className="periods" role="group" aria-label={t('view.period')}>
                {periods.map((p) => {
                  const list = payload.periods as string[];
                  const chosen = list.includes(p);
                  return (
                    <label key={p} className="pill">
                      <input type="checkbox" checked={chosen}
                        onChange={() => setPayload({ periods: chosen ? list.filter((x) => x !== p) : [...list, p] })} />
                      {p}
                    </label>
                  );
                })}
              </div>
            </div>
          ) : null}
          {selected === 'lock' ? (
            <>
              {edits.lock_stale ? <p className="warning small">{t('incident.lock_stale')}</p> : null}
              {lockable.length ? (
                <Select label={t('incident.lock_label', { origin })} value={String(payload.session)} placeholder
                  options={lockable.map((c) => ({ value: c.session_id, label: `${c.session_id} · ${t('view.slot', { day: c.slot.day, period: c.slot.start_period, room: c.slot.room_id })}` }))}
                  onChange={(v) => setPayload({ session: v })} />
              ) : <p className="muted small">{t('incident.lock_none_available', { origin })}</p>}
            </>
          ) : null}
          <div className="row wrap">
            <button type="button" disabled={!appliable} onClick={() => void apply()}>{t('web.editor.apply')}</button>
            <button type="button" className="secondary" disabled={!draft} onClick={discard}>{t('web.editor.discard')}</button>
          </div>

          {selected === 'availability' && edits.availability.length ? (
            <ul className="compact">
              {edits.availability.map((a) => (
                <li key={`${a.teacher_id}|${a.day}|${a.period}`}>
                  {t(a.available ? 'incident.availability_now_free' : 'incident.availability_now_busy',
                    { teacher: a.teacher_id, day: a.day, period: a.period })}
                </li>
              ))}
            </ul>
          ) : null}
          {selected === 'size' && edits.sizes.length ? (
            <>
              <table className="compact">
                <thead><tr><th>{t('view.session')}</th><th>{t('incident.col.size_before')}</th><th>{t('incident.col.size_after')}</th><th>{t('incident.col.fits')}</th></tr></thead>
                <tbody>
                  {edits.sizes.map((s) => (
                    <tr key={s.session_id}><td>{s.session_id}</td><td>{s.before}</td><td>{s.after}</td>
                      <td>{t(s.fits ? 'incident.yes' : 'incident.no')}</td></tr>
                  ))}
                </tbody>
              </table>
              {edits.sizes.some((s) => !s.fits) ? <p className="warning small">{t('web.setup.size_warning')}</p> : null}
            </>
          ) : null}
          {selected === 'outage' && userOutages.length ? (
            <ul className="compact">
              {userOutages.map((o) => (
                <li key={`${o.room_id}|${o.day}|${o.period}`}>
                  {t('view.slot', { day: o.day, period: o.period, room: o.room_id })}
                  <button type="button" className="link" onClick={() => void mutate((rev) => api.edits(rev, [
                    { op: 'outage_reopen', cells: [{ room_id: o.room_id, day: o.day, period: o.period }] }]))}>
                    {t('incident.reopen')}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
          {selected === 'lock' ? (
            edits.locks.length ? (
              <ul className="compact">
                {edits.locks.map((l) => (
                  <li key={l.session_id}>
                    {l.session_id} · {t('view.slot', { day: l.slot.day, period: l.slot.start_period, room: l.slot.room_id })}
                    {' '}<span className="muted small">{t(`incident.source.${l.source}`)}</span>
                    <button type="button" className="link"
                      onClick={() => void mutate((rev) => api.edits(rev, [{ op: 'unlock', session_ids: [l.session_id] }]))}>
                      {t('incident.unlock')}
                    </button>
                  </li>
                ))}
              </ul>
            ) : <p className="muted small">{t('incident.locks_none')}</p>
          ) : null}
        </fieldset>
      ) : null}

      {edits.count ? (
        <button type="button" className="secondary" disabled={disabled || pending.length > 0}
          onClick={() => void mutate((rev) => api.edits(rev, [{ op: 'reset' }]))}>
          {t('incident.reset')}
        </button>
      ) : null}
    </div>
  );
}
