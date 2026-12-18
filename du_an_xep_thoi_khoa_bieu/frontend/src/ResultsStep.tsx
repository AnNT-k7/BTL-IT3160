import { useEffect, useMemo, useState } from 'react';
import { api, TERMINAL, type Dataset, type Job, type Schedule } from './api';
import { Pager } from './DataStep';
import { savePng } from './exportImage';
import { chosenClasses, classCodes, copyText, courseColors, describeConstraints, filterPlacements, placementKey, sessionCodes,
  sessionLabel, type ViewKind } from './logic';
import { WeekGrid } from './WeekGrid';

interface Props {
  dataset: Dataset;
  jobId: string;
  onEdit: () => void;
}

const LIST_PAGE = 10;
const ERRORS: Record<string, string> = {
  deadline: 'Đã dừng tìm lịch vì vượt quá thời gian cho phép.',
  queue_timeout: 'Máy chủ bận quá lâu, lượt chạy chưa bắt đầu đã hết hạn.',
  crash: 'Có lỗi khi xếp lịch. Hãy thử lại.',
  invalid_schedule: 'Một lịch vi phạm ràng buộc cứng đã bị chặn và không hiển thị.',
  shutdown: 'Máy chủ đã tắt.',
};

function findingMessage(message: string): string {
  return message
    .replace(/^Bất khả thi: tìm kiếm quay lui đầy đủ \(\d+ nút\) không có lịch nào thỏa mọi ràng buộc cứng$/,
      'Không có lịch thỏa các ràng buộc.')
    .replace(/ bị đẩy ra \d+ lần khi tìm lịch; (?:chỉ còn |còn )\d+ (?:vị trí ứng viên|phương án lớp-vị trí)/,
      ' chưa xếp được')
    .replace('; ứng viên ', '; vị trí cần kiểm tra ')
    .replace('theo ràng buộc đơn biến', 'theo thời gian, phòng và các ràng buộc đã đặt');
}

export function ResultsStep({ dataset, jobId, onEdit }: Props) {
  const [job, setJob] = useState<Job | null>(null);
  const [lost, setLost] = useState(false);
  const [listOffset, setListOffset] = useState(0);
  const [rank, setRank] = useState(1);
  // Lives here, not in ScheduleView (remounted per rank), so switching schedules keeps the same view.
  const [view, setView] = useState<{ kind: ViewKind; key: string }>(() => (
    { kind: dataset.dims?.groups.length ? 'group' : 'all', key: dataset.dims?.groups[0] ?? '' }));

  useEffect(() => {
    let live = true;
    let timer: number | undefined;
    const poll = async () => {
      try {
        const next = await api.job(jobId);
        if (!live) return;
        setJob(next);
        if (!TERMINAL.includes(next.state)) timer = window.setTimeout(poll, 500);
      } catch {
        if (live) setLost(true);
      }
    };
    void poll();
    return () => { live = false; window.clearTimeout(timer); };
  }, [jobId]);

  if (lost) return <section className="step"><p className="alert error">Không tìm thấy lượt chạy (có thể đã hết hạn).</p>
    <button type="button" onClick={onEdit}>← Quay lại</button></section>;
  if (!job) return <section className="step"><p className="status">Đang tải…</p></section>;
  const options = [...(job.request.courses ? [`Học phần: ${job.request.courses.join(', ')}`] : []),
    ...(job.request.groups ? [`Nhóm/lớp: ${job.request.groups.join(', ')}`] : []),
    ...(job.request.teachers ? [`Giảng viên: ${job.request.teachers.join(', ')}`] : []),
    ...describeConstraints(job.request.constraints)];

  return (
    <section className="step">
      <h2>3. Kết quả</h2>
      <div className="row between no-print">
        <button type="button" onClick={onEdit}>← Sửa ràng buộc</button>
        {options.length > 0 && <p className="hint">Ràng buộc: {options.join(' · ')}</p>}
      </div>
      {!TERMINAL.includes(job.state) && <Running job={job} />}
      {job.state === 'cancelled' && <p className="alert">Đã hủy lượt chạy. Bạn có thể sửa ràng buộc và chạy lại.</p>}
      {job.state === 'failed' && (
        <p className="alert error" role="alert">{ERRORS[job.error?.code ?? ''] ?? 'Lượt chạy thất bại.'}
          {job.error?.reference && <> Mã tham chiếu: <code>{job.error.reference}</code></>}</p>
      )}
      {job.state === 'succeeded' && job.result && job.result.status !== 'FEASIBLE' && (
        <div className="alert error" role="alert">
          <strong>{job.result.status === 'UNSAT' ? 'Không có lịch thỏa các ràng buộc.'
            : 'Chưa tìm được lịch trong thời gian đã đặt.'}</strong>
          {job.result.findings.length > 0 && (
            <ul className="findings">
              {job.result.findings.map((f, i) => (
                <li key={i}><span className={`tag ${f.kind}`}>{{ proof: 'xung đột', culprit: 'ràng buộc mâu thuẫn',
                  evidence: 'cần kiểm tra' }[f.kind]}</span> {findingMessage(f.message)}</li>
              ))}
            </ul>
          )}
          {job.result.status === 'TIMEOUT' && <p>Thử tăng thời gian chạy hoặc nới bớt ràng buộc tùy chọn.</p>}
        </div>
      )}
      {job.state === 'succeeded' && job.result?.status === 'FEASIBLE' && (
        <>
          {job.error && <p className="alert">{ERRORS[job.error.code]}</p>}
          <p className="status">Đã tìm được <b>{job.result.count}</b> lịch thỏa các ràng buộc trong {job.result.elapsed.toFixed(1)} giây.
            Chi phí càng thấp càng tốt.</p>
          <div className="results">
            <aside className="no-print">
              <table className="list">
                <thead><tr><th>#</th><th>Chi phí</th><th title="Số ngày học trung bình mỗi nhóm">Ngày</th>
                  <th title="Tổng tiết trống">Trống</th></tr></thead>
                <tbody>
                  {job.result.schedules.slice(listOffset, listOffset + LIST_PAGE).map((s) => (
                    <tr key={s.rank} className={s.rank === rank ? 'active' : ''} onClick={() => setRank(s.rank)}>
                      <td><button type="button" className="link" onClick={() => setRank(s.rank)}>Lịch {s.rank}</button></td>
                      <td>{fmt(s.cost)}</td><td>{s.stats.school_days_avg}</td><td>{s.stats.idle_periods}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Pager total={job.result.count} offset={listOffset} limit={LIST_PAGE} onChange={setListOffset} />
              <p><a href={api.exportUrl(job.id, 'all.csv')} download>Tải tất cả lịch (CSV)</a></p>
            </aside>
            <ScheduleView key={rank} dataset={dataset} jobId={job.id} rank={rank} view={view} onView={setView} />
          </div>
        </>
      )}
    </section>
  );
}

function Running({ job }: { job: Job }) {
  const [cancelling, setCancelling] = useState(false);
  const elapsed = job.elapsed ?? 0;
  const pct = Math.min(100, (elapsed / Math.max(job.time_limit, 0.1)) * 100);
  return (
    <div className="card running" role="status">
      <p>{job.state === 'queued' ? `Đang chờ (vị trí ${job.queued_position ?? 1} trong hàng đợi)…`
        : `Đang tìm lịch… ${elapsed.toFixed(0)} / ${job.time_limit} giây`}</p>
      <progress max={100} value={pct} aria-label="Tiến độ" />
      <button type="button" disabled={cancelling} onClick={() => { setCancelling(true); void api.cancel(job.id); }}>
        {cancelling ? 'Đang hủy…' : 'Hủy'}</button>
    </div>
  );
}

function fmt(x: number) {
  return Number.isInteger(x) ? String(x) : x.toFixed(2);
}

const PART_LABELS: Record<string, string> = {
  late_periods: 'Tiết muộn', student_gaps: 'Tiết trống của nhóm', preference_penalty: 'Phạt ưu tiên GV',
  school_days: 'Số ngày đến trường', room_changes: 'Lần đổi phòng', early_periods: 'Tiết sớm', teacher_days: 'Ngày dạy GV',
  outside_preferred_rooms: 'Buổi ngoài phòng ưu tiên', capacity: 'Vượt sức chứa', stability: 'Đổi phòng của học phần',
  min_working_days: 'Thiếu ngày tối thiểu', isolated: 'Buổi bị cô lập',
};

function ScheduleView({ dataset, jobId, rank, view, onView }: {
  dataset: Dataset; jobId: string; rank: number;
  view: { kind: ViewKind; key: string }; onView: (view: { kind: ViewKind; key: string }) => void;
}) {
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const { kind, key } = view;
  const [copied, setCopied] = useState('');
  const colors = useMemo(() => courseColors(dataset.dims.sessions.map((s) => s.course_id)), [dataset]);

  useEffect(() => {
    let live = true;
    api.schedules(jobId, rank - 1, 1).then((page) => live && setSchedule(page.schedules[0] ?? null));
    return () => { live = false; };
  }, [jobId, rank]);

  if (!schedule) return <div className="status">Đang tải lịch {rank}…</div>;
  // only groups/teachers/rooms that appear in this schedule (a scoped run may leave some out)
  const keysOf = (k: ViewKind): string[] => {
    const used = new Set(schedule.records.flatMap((r) => k === 'group' ? r.groups : k === 'teacher' ? [r.teacher]
      : k === 'room' ? [r.room] : []));
    const order = k === 'group' ? dataset.dims.groups : k === 'teacher' ? dataset.dims.teachers : dataset.dims.rooms.map((r) => r.id);
    return k === 'all' ? [] : order.filter((x) => used.has(x));
  };
  const keys = keysOf(kind);
  const activeKey = kind === 'all' || keys.includes(key) ? key : keys[0] ?? '';
  const records = filterPlacements(schedule.records, kind, activeKey);
  const viewName = kind === 'all' ? 'toàn trường' : `${{ group: 'nhóm', teacher: 'GV', room: 'phòng' }[kind]} ${activeKey}`;

  async function copy(text: string, what: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(`Đã sao chép ${what}.`);
    } catch {
      setCopied('Trình duyệt không cho sao chép.');
    }
  }

  return (
    <article className="schedule" aria-label={`Lịch ${rank}`}>
      <header>
        <h3>Lịch {rank} — chi phí {fmt(schedule.cost)}</h3>
        <dl className="summary small">
          <div><dt>Ngày học TB / tối đa</dt><dd>{schedule.stats.school_days_avg} / {schedule.stats.school_days_max}</dd></div>
          <div><dt>Tiết trống</dt><dd>{schedule.stats.idle_periods}</dd></div>
          <div><dt>Đổi phòng</dt><dd>{schedule.stats.room_changes}</dd></div>
          <div><dt>Ngày có lớp</dt><dd>{schedule.stats.days_used}</dd></div>
        </dl>
        {chosenClasses(schedule.chosen_classes).length > 0 && (
          <div className="chosen">
            <h4>Lớp đã chọn</h4>
            <ul>{chosenClasses(schedule.chosen_classes).map((c) => (
              <li key={`${c.course_code}/${c.group}`} style={{ borderLeftColor: colors[c.course_code]?.border }}>
                <strong>{c.course_code}</strong>{c.course_name && ` ${c.course_name}`} lớp <span className="mono">{c.class_code}</span>
                {dataset.dims.groups.length > 1 && <span className="hint"> ({c.group})</span>}</li>))}</ul>
          </div>
        )}
        <details className="no-print">
          <summary>Chi tiết chi phí</summary>
          <ul>{Object.entries(schedule.parts).filter(([k]) => Object.hasOwn(PART_LABELS, k)).map(([k, v]) => (
            <li key={k}>{PART_LABELS[k]}: {fmt(v)}</li>))}</ul>
        </details>
      </header>
      <div className="row no-print">
        <label>Xem theo
          <select value={kind} onChange={(e) => {
            const next = e.target.value as ViewKind;
            onView({ kind: next, key: keysOf(next)[0] ?? '' });
          }}>
            <option value="group">Nhóm/lớp</option>
            <option value="teacher">Giảng viên</option>
            <option value="room">Phòng</option>
            <option value="all">Tất cả</option>
          </select>
        </label>
        {kind !== 'all' && (
          <select aria-label="Chọn đối tượng" value={activeKey} onChange={(e) => onView({ kind, key: e.target.value })}>
            {keys.map((k) => <option key={k}>{k}</option>)}
          </select>
        )}
      </div>
      <p className="print-only">Lịch {rank} — {viewName} — chi phí {fmt(schedule.cost)}</p>
      <WeekGrid records={records} days={dataset.dims.days} periods={dataset.dims.periods_per_day}
        morning={dataset.dims.morning_periods} colors={colors} showGroups={kind !== 'group'} />
      <div className="exports no-print">
        <a className="button" href={api.exportUrl(jobId, `schedule-${rank}.csv`)} download>CSV (nạp lại được)</a>
        <a className="button" href={api.exportUrl(jobId, `sheet-${rank}.csv`)} download>CSV cho Excel</a>
        <button type="button" onClick={() => savePng(`lich_${rank}_${kind}_${activeKey || 'all'}.png`, `Lịch ${rank} — ${viewName}`,
          records, dataset.dims.days, dataset.dims.periods_per_day, colors)}>Ảnh PNG</button>
        <a className="button" href={`${api.exportUrl(jobId, `schedule-${rank}.pdf`)}?${new URLSearchParams({ view: kind, key: activeKey })}`}
          download>Tải PDF</a>
        <button type="button" onClick={() => window.print()}>In</button>
        {chosenClasses(schedule.chosen_classes).length > 0 && (
          <button type="button" onClick={() => void copy(classCodes(schedule.chosen_classes), 'mã lớp')}>Sao chép mã lớp</button>)}
        <button type="button" onClick={() => void copy(sessionCodes(records), 'mã buổi')}>Sao chép mã buổi</button>
        <button type="button" onClick={() => void copy(copyText(records, dataset.dims.days), 'lịch dạng bảng')}>Sao chép lịch</button>
        {copied && <span className="hint" role="status">{copied}</span>}
      </div>
      <details className="no-print">
        <summary>Danh sách buổi ({records.length})</summary>
        <table className="data">
          <thead><tr><th>Thứ</th><th>Tiết</th><th>Mã HP</th><th>Tên học phần</th><th>Mã lớp</th><th>Loại lớp</th><th>Buổi</th>
            <th>Phòng</th><th>GV</th><th>Nhóm</th><th>Tuần</th></tr></thead>
          <tbody>{records.map((r) => (
            <tr key={placementKey(r)}><td>{r.day}</td>
              <td>{r.start_period}{r.end_period > r.start_period ? `-${r.end_period}` : ''}</td><td>{r.course_code}</td>
              <td>{r.course_name}</td><td>{r.class_code}</td><td>{r.class_type}</td><td>{sessionLabel(r)}</td><td>{r.room}</td>
              <td>{r.teacher}</td><td>{r.groups.join(', ')}</td><td>{r.weeks || 'mọi tuần'}</td></tr>))}</tbody>
        </table>
      </details>
    </article>
  );
}
