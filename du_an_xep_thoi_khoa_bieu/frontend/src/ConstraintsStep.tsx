import { useState } from 'react';
import { api, ApiError, type Dataset, type Job, type RunOptions, type Weights } from './api';
import { buildConstraints, inScope, parseCourseCodes, scopeRequest, type ConstraintForm, type Scope, type Toggle } from './logic';

interface Props {
  dataset: Dataset;
  form: ConstraintForm;
  setForm: (form: ConstraintForm) => void;
  options: RunOptions;
  setOptions: (options: RunOptions) => void;
  weights: Weights | null;
  setWeights: (weights: Weights | null) => void;
  scope: Scope;
  setScope: (scope: Scope) => void;
  onBack: () => void;
  onStarted: (job: Job) => void;
}

/** Pick a subset of ids: tick chips or type codes ("HP01, HP03"); unknown codes are reported. */
function ScopePicker({ title, noun, items, chosen, onChange, placeholder }: { title: string; noun: string;
  items: { id: string; note?: string }[]; chosen: string[]; onChange: (ids: string[]) => void; placeholder: string }) {
  const [codes, setCodes] = useState('');
  const [note, setNote] = useState('');
  const all = items.map((i) => i.id);
  const keep = (ids: string[]) => all.filter((x) => ids.includes(x));
  function apply(only: boolean) {
    const { found, unknown } = parseCourseCodes(codes, all);
    if (found.length) onChange(only ? keep(found) : keep([...chosen, ...found]));
    setNote([found.length ? `${only ? 'Chỉ giữ' : 'Đã thêm'} ${found.join(', ')}.` : '',
      unknown.length ? `Không có ${noun}: ${unknown.join(', ')}.` : ''].filter(Boolean).join(' '));
    setCodes('');
  }
  return (
    <details className="card scope" open={chosen.length !== all.length || noun === 'học phần'}>
      <summary><b>{title}</b> ({chosen.length}/{all.length})</summary>
      <div className="row">
        <input type="text" className="wide" placeholder={placeholder} aria-label={`Nhập mã ${noun}`} value={codes}
          onChange={(e) => setCodes(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') apply(false); }} />
        <button type="button" onClick={() => apply(false)}>Thêm</button>
        <button type="button" onClick={() => apply(true)}>Chỉ giữ các mã này</button>
        <button type="button" onClick={() => onChange(all)}>Chọn tất cả</button>
        <button type="button" onClick={() => onChange([])}>Bỏ tất cả</button>
      </div>
      {note && <p className="hint" role="status">{note}</p>}
      <div className="chips">
        {items.map((c) => (
          <label key={c.id} className="chip">
            <input type="checkbox" checked={chosen.includes(c.id)}
              onChange={(e) => onChange(e.target.checked ? keep([...chosen, c.id]) : chosen.filter((x) => x !== c.id))} />
            {c.id} {c.note && <span className="hint">({c.note})</span>}
          </label>
        ))}
      </div>
    </details>
  );
}

function NumberToggle({ label, toggle, min, max, step = 1, onChange, unit }: { label: string; toggle: Toggle<number>;
  min: number; max: number; step?: number; unit?: string; onChange: (t: Toggle<number>) => void }) {
  return (
    <label className="toggle">
      <input type="checkbox" checked={toggle.on} onChange={(e) => onChange({ ...toggle, on: e.target.checked })} />
      <span>{label}</span>
      <input type="number" min={min} max={max} step={step} value={toggle.value} disabled={!toggle.on}
        aria-label={`${label} (giá trị)`}
        onChange={(e) => onChange({ ...toggle, value: Number(e.target.value) })} />
      {unit && <span className="hint">{unit}</span>}
    </label>
  );
}

export function ConstraintsStep({ dataset, form, setForm, options, setOptions, weights, setWeights, scope, setScope, onBack, onStarted }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { days, periods_per_day: P, morning_periods: M, rooms, teachers, sessions } = dataset.dims;
  const set = <K extends keyof ConstraintForm>(key: K, value: ConstraintForm[K]) => setForm({ ...form, [key]: value });
  const [teacher, setTeacher] = useState(teachers[0] ?? '');
  const [teacherDay, setTeacherDay] = useState(days[0] ?? '');
  const full: Scope = { courses: dataset.dims.courses.map((c) => c.id), groups: dataset.dims.groups, teachers };
  const chosenSessions = sessions.filter((s) => inScope(s, scope));
  const count = (pred: (s: (typeof sessions)[number]) => boolean) => `${sessions.filter(pred).length} buổi`;
  const [pin, setPin] = useState({ session: sessions[0]?.id ?? '', day: days[0] ?? '', period: 1, room: rooms[0]?.id ?? '' });
  const selectedSession = chosenSessions.find((s) => s.id === pin.session);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const cons = buildConstraints(form);
      if (cons.pinned) cons.pinned = Object.fromEntries(Object.entries(cons.pinned).filter(([sid]) =>
        chosenSessions.some((s) => s.id === sid)));
      onStarted(await api.createJob(dataset.id, cons, options, weights, scopeRequest(scope, full)));
    } catch (exc) {
      setError(exc instanceof ApiError ? [exc.message, exc.detail].filter(Boolean).join(' ') : 'Không kết nối được máy chủ.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="step">
      <h2>2. Ràng buộc tùy chọn</h2>
      <p className="hint">Ràng buộc <b>cứng</b> luôn được thỏa: không trùng phòng/giảng viên/nhóm, đủ sức chứa, đúng loại
        phòng, giờ rảnh, phòng bận, buổi đã khóa. Các tùy chọn dưới đây áp cho từng nhóm/lớp sinh viên; mục “ưu tiên” là
        ràng buộc mềm có trọng số (càng lớn càng quan trọng).</p>

      <ScopePicker title="Học phần cần xếp" noun="học phần" placeholder="Nhập mã học phần, ví dụ HP01, HP03"
        items={dataset.dims.courses.map((c) => ({ id: c.id, note: [c.course_name, `${c.sessions} buổi`].filter(Boolean).join(' · ') }))}
        chosen={scope.courses} onChange={(courses) => setScope({ ...scope, courses })} />
      <ScopePicker title="Chọn / loại nhóm-lớp" noun="nhóm/lớp" placeholder="Nhập mã nhóm/lớp, ví dụ NH01"
        items={dataset.dims.groups.map((g) => ({ id: g, note: count((s) => s.groups.includes(g)) }))}
        chosen={scope.groups} onChange={(groups) => setScope({ ...scope, groups })} />
      <ScopePicker title="Chọn / loại giảng viên" noun="giảng viên" placeholder="Nhập mã giảng viên, ví dụ GV01"
        items={teachers.map((t) => ({ id: t, note: count((s) => s.teacher_id === t) }))}
        chosen={scope.teachers} onChange={(teachers) => setScope({ ...scope, teachers })} />
      <p className="hint">Sẽ xếp <b>{chosenSessions.length}</b>/{sessions.length} buổi (học phần đã chọn, thuộc nhóm đã chọn,
        do giảng viên đã chọn dạy).</p>

      <div className="cards two constraint-cards">
        <fieldset className="card">
          <legend>Nghỉ buổi theo thứ (cứng)</legend>
          <p className="hint">Sáng = tiết 1-{M}, chiều = tiết {M + 1}-{P}.</p>
          <table className="halves">
            <thead><tr><th></th>{days.map((d) => <th key={d}>{d}</th>)}</tr></thead>
            <tbody>
              {(['morning', 'afternoon'] as const).map((half) => (
                <tr key={half}>
                  <th>{half === 'morning' ? 'Sáng' : 'Chiều'}</th>
                  {days.map((d) => (
                    <td key={d}>
                      <input type="checkbox" aria-label={`Nghỉ ${half === 'morning' ? 'sáng' : 'chiều'} ${d}`}
                        checked={form.blocked[d]?.[half] ?? false}
                        onChange={(e) => set('blocked', { ...form.blocked, [d]: { ...form.blocked[d], [half]: e.target.checked } })} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </fieldset>

        <fieldset className="card">
          <legend>Giới hạn mỗi nhóm/lớp (cứng)</legend>
          <NumberToggle label="Tối đa số tiết mỗi ngày" toggle={form.maxPeriods} min={1} max={P} onChange={(t) => set('maxPeriods', t)} />
          <NumberToggle label="Tối đa số ngày học mỗi tuần" toggle={form.maxDays} min={1} max={days.length} onChange={(t) => set('maxDays', t)} />
          <NumberToggle label="Không học trước tiết" toggle={form.earliest} min={1} max={P} onChange={(t) => set('earliest', t)} />
          <NumberToggle label="Không học sau tiết" toggle={form.latest} min={1} max={P} onChange={(t) => set('latest', t)} />
          <NumberToggle label="Tối đa tiết trống mỗi ngày" toggle={form.maxGaps} min={0} max={P} onChange={(t) => set('maxGaps', t)} />
        </fieldset>

        <fieldset className="card">
          <legend>Phòng, giảng viên, ghim buổi (cứng)</legend>
          <div className="row">
            <span>Không dùng phòng:</span>
            <div className="chips">
              {rooms.map((r) => (
                <label key={r.id} className="chip">
                  <input type="checkbox" checked={form.excludedRooms.includes(r.id)}
                    onChange={(e) => set('excludedRooms', e.target.checked ? [...form.excludedRooms, r.id]
                      : form.excludedRooms.filter((x) => x !== r.id))} />
                  {r.id}
                </label>
              ))}
            </div>
          </div>
          <div className="row">
            <span>Giảng viên nghỉ ngày:</span>
            <select aria-label="Giảng viên" value={teacher} onChange={(e) => setTeacher(e.target.value)}>
              {teachers.map((t) => <option key={t}>{t}</option>)}
            </select>
            <select aria-label="Ngày nghỉ" value={teacherDay} onChange={(e) => setTeacherDay(e.target.value)}>
              {days.map((d) => <option key={d}>{d}</option>)}
            </select>
            <button type="button" onClick={() => {
              if (!form.teacherDaysOff.some(([t, d]) => t === teacher && d === teacherDay))
                set('teacherDaysOff', [...form.teacherDaysOff, [teacher, teacherDay]]);
            }}>Thêm</button>
          </div>
          <ul className="chips">
            {form.teacherDaysOff.map(([t, d]) => (
              <li key={t + d} className="chip">{t} nghỉ {d}
                <button type="button" aria-label={`Bỏ ${t} nghỉ ${d}`}
                  onClick={() => set('teacherDaysOff', form.teacherDaysOff.filter(([a, b]) => a !== t || b !== d))}>×</button>
              </li>
            ))}
          </ul>
          <div className="pin-editor">
            <label className="pin-session">
              <span>Buổi cần ghim</span>
              <select aria-label="Buổi cần ghim" aria-describedby="pin-session-groups" value={pin.session}
                onChange={(e) => setPin({ ...pin, session: e.target.value })}>
                {chosenSessions.map((s) => <option key={s.id} value={s.id}>{s.id} · {s.course_id}</option>)}
              </select>
            </label>
            <p id="pin-session-groups" className="hint pin-groups">{selectedSession?.groups.join(' · ')}</p>
            <div className="row pin-controls">
              <label>Thứ
                <select aria-label="Ngày ghim" value={pin.day} onChange={(e) => setPin({ ...pin, day: e.target.value })}>
                  {days.map((d) => <option key={d}>{d}</option>)}
                </select>
              </label>
              <label>Tiết bắt đầu
                <input type="number" aria-label="Tiết bắt đầu" min={1} max={P} value={pin.period}
                  onChange={(e) => setPin({ ...pin, period: Number(e.target.value) })} />
              </label>
              <label>Phòng
                <select aria-label="Phòng ghim" value={pin.room} onChange={(e) => setPin({ ...pin, room: e.target.value })}>
                  {rooms.map((r) => <option key={r.id}>{r.id}</option>)}
                </select>
              </label>
              <button type="button" onClick={() => pin.session && set('pinned', { ...form.pinned,
                [pin.session]: { day: pin.day, start_period: pin.period, room_id: pin.room } })}>Ghim</button>
            </div>
          </div>
          <ul className="chips">
            {Object.entries(form.pinned).map(([sid, p]) => (
              <li key={sid} className="chip">{sid} → {p.day} tiết {p.start_period} {p.room_id}
                <button type="button" aria-label={`Bỏ ghim ${sid}`} onClick={() => {
                  const next = { ...form.pinned };
                  delete next[sid];
                  set('pinned', next);
                }}>×</button>
              </li>
            ))}
          </ul>
        </fieldset>

        <fieldset className="card">
          <legend>Ưu tiên (mềm, có trọng số)</legend>
          <NumberToggle label="Ít ngày đến trường" toggle={form.wDays} min={0} max={1000} step={0.5} unit="trọng số"
            onChange={(t) => set('wDays', t)} />
          <NumberToggle label="Ít đổi phòng trong ngày" toggle={form.wRoomChanges} min={0} max={1000} step={0.5} unit="trọng số"
            onChange={(t) => set('wRoomChanges', t)} />
          <NumberToggle label="Tránh tiết quá sớm" toggle={form.wEarly} min={0} max={1000} step={0.5} unit="trọng số"
            onChange={(t) => set('wEarly', t)} />
          <label className="sub-option">Tính là sớm: từ tiết 1 đến tiết
            <input type="number" min={0} max={P} value={form.earlyUntil} disabled={!form.wEarly.on}
              onChange={(e) => set('earlyUntil', Number(e.target.value))} /></label>
          <NumberToggle label="Ít ngày dạy của giảng viên" toggle={form.wTeacherDays} min={0} max={1000} step={0.5} unit="trọng số"
            onChange={(t) => set('wTeacherDays', t)} />
          <div className="row">
            <NumberToggle label="Ưu tiên phòng/tòa" toggle={form.wPreferred} min={0} max={1000} step={0.5} unit="trọng số"
              onChange={(t) => set('wPreferred', t)} />
            <input type="text" placeholder="vd. P01, D3-" aria-label="Phòng hoặc tiền tố ưu tiên" value={form.preferredRooms}
              disabled={!form.wPreferred.on} onChange={(e) => set('preferredRooms', e.target.value)} />
          </div>
          {weights && (
            <div className="weights">
              <p className="hint">Trọng số mục tiêu của bộ dữ liệu (tiết muộn, tiết trống của nhóm, ưu tiên giảng viên):</p>
              {(Object.keys(weights) as (keyof Weights)[]).map((key) => (
                <label key={key} className="toggle">
                  <span>{{ late_periods: 'Tiết muộn', student_gaps: 'Tiết trống', preference_penalty: 'Ưu tiên GV' }[key]}</span>
                  <input type="number" min={0} max={1000} step={0.5} value={weights[key]}
                    onChange={(e) => setWeights({ ...weights, [key]: Number(e.target.value) })} />
                </label>
              ))}
            </div>
          )}
        </fieldset>
      </div>

      <fieldset className="card run">
        <legend>Chạy</legend>
        <label>Số lịch muốn nhận <input type="number" min={1} max={dataset.limits.pool_size_max} value={options.pool_size}
          onChange={(e) => setOptions({ ...options, pool_size: Number(e.target.value) })} /></label>
        <label>Thời gian chạy tối đa (giây) <input type="number" min={1} max={dataset.limits.time_limit_max} step={1}
          value={options.time_limit} onChange={(e) => setOptions({ ...options, time_limit: Number(e.target.value) })} /></label>
        <div className="actions">
          <button type="button" onClick={onBack}>← Đổi dữ liệu</button>
          <button type="button" className="primary" disabled={busy || chosenSessions.length === 0} onClick={() => void start()}>
            {busy ? 'Đang gửi…' : 'Xếp lịch'}
          </button>
        </div>
        {error && <p className="alert error" role="alert">{error}</p>}
      </fieldset>
    </section>
  );
}
