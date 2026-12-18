import { useEffect, useRef, useState } from 'react';
import { api, ApiError, type Dataset, type Issue } from './api';

interface Props {
  dataset: Dataset | null;
  onLoaded: (dataset: Dataset) => void;
  onNext: () => void;
}

const TABLES: [string, string][] = [['sessions', 'Buổi học'], ['rooms', 'Phòng'], ['availability', 'Giờ rảnh / bận'],
  ['preferences', 'Ưu tiên GV'], ['outages', 'Phòng bận'], ['locks', 'Buổi đã khóa']];

export function DataStep({ dataset, onLoaded, onNext }: Props) {
  const [samples, setSamples] = useState<{ name: string; label: string; description: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.samples().then((r) => setSamples(r.samples)).catch(() => setSamples([]));
  }, []);

  async function load(action: () => Promise<Dataset>) {
    setBusy(true);
    setError(null);
    setIssues([]);
    try {
      onLoaded(await action());
    } catch (exc) {
      if (exc instanceof ApiError) {
        setError(exc.message);
        setIssues(exc.issues);
      } else {
        setError('Không kết nối được máy chủ.');
      }
    } finally {
      setBusy(false);
    }
  }

  function upload(list: FileList | null) {
    if (!list || !list.length) return;
    const files = Array.from(list);
    void load(() => api.upload(files));
  }

  return (
    <section className="step">
      <h2>1. Dữ liệu đầu vào</h2>
      <div className="cards two">
        <div className="card">
          <h3>Tải dữ liệu của bạn</h3>
          <p className="hint">Một tệp Excel <code>.xlsx</code> (mỗi sheet một bảng + sheet <code>config</code>), hoặc bộ tệp CSV
            (<code>sessions.csv</code>, <code>rooms.csv</code>, <code>availability.csv</code>, <code>config.json</code>, tùy chọn
            <code>preferences.csv</code>, <code>room_unavailability.csv</code>, <code>locked_sessions.csv</code>), hoặc một tệp
            CB-CTT <code>.ectt</code>.</p>
          <div className={`drop${dragging ? ' over' : ''}`}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => { e.preventDefault(); setDragging(false); upload(e.dataTransfer.files); }}>
            <p>Kéo thả tệp vào đây hoặc</p>
            <button type="button" disabled={busy} onClick={() => input.current?.click()}>Chọn tệp…</button>
            <input ref={input} type="file" multiple hidden accept=".csv,.json,.xlsx,.ectt,.ctt"
              aria-label="Chọn tệp dữ liệu" onChange={(e) => { upload(e.target.files); e.target.value = ''; }} />
          </div>
          <p className="hint">Tệp mẫu chỉ có tiêu đề cột: <a href={api.templateXlsxUrl} download>Excel (.xlsx)</a> ·{' '}
            <a href={api.templateUrl} download>CSV + Excel (.zip)</a></p>
        </div>
        <div className="card">
          <h3>Hoặc dùng dữ liệu mẫu</h3>
          <ul className="samples">
            {samples.map((s) => (
              <li key={s.name}>
                <button type="button" disabled={busy} onClick={() => void load(() => api.useSample(s.name))}>{s.label}</button>
                <span className="hint">{s.description}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
      {busy && <p className="status" role="status">Đang kiểm tra dữ liệu…</p>}
      {error && (
        <div className="alert error" role="alert">
          <strong>{error}</strong>
          {issues.length > 0 && (
            <table className="issues">
              <thead><tr><th>Tệp</th><th>Dòng</th><th>Cột</th><th>Lỗi</th></tr></thead>
              <tbody>
                {issues.map((issue, i) => (
                  <tr key={i}><td>{issue.file ?? '—'}</td><td>{issue.row ?? '—'}</td><td>{issue.column ?? '—'}</td>
                    <td>{issue.message_vi}</td></tr>
                ))}
              </tbody>
            </table>
          )}
          {issues.length >= 60 && <p>Chỉ hiển thị 60 lỗi đầu tiên.</p>}
        </div>
      )}
      {dataset && (
        <>
          <div className="card loaded">
            <h3>Đã nạp: {dataset.label}</h3>
            <dl className="summary">
              <div><dt>Buổi học</dt><dd>{dataset.summary.sessions}</dd></div>
              <div><dt>Học phần</dt><dd>{dataset.summary.courses}</dd></div>
              <div><dt>Nhóm/lớp</dt><dd>{dataset.summary.groups}</dd></div>
              <div><dt>Giảng viên</dt><dd>{dataset.summary.teachers}</dd></div>
              <div><dt>Phòng</dt><dd>{dataset.summary.rooms}</dd></div>
              <div><dt>Ngày × tiết</dt><dd>{dataset.summary.days} × {dataset.summary.periods}</dd></div>
              {(dataset.summary.option_groups ?? 0) > 0 && <div><dt>Học phần chọn lớp</dt><dd>{dataset.summary.option_groups}</dd></div>}
              {dataset.summary.weekly_sessions > 0 && <div><dt>Buổi theo tuần</dt><dd>{dataset.summary.weekly_sessions}</dd></div>}
            </dl>
            <button type="button" className="primary" onClick={onNext}>Tiếp tục: chọn ràng buộc →</button>
          </div>
          <DataTables dataset={dataset} />
        </>
      )}
    </section>
  );
}

function DataTables({ dataset }: { dataset: Dataset }) {
  const [kind, setKind] = useState('sessions');
  const [q, setQ] = useState('');
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ columns: string[]; rows: (string | number | boolean)[][]; total: number } | null>(null);
  const limit = 15;

  useEffect(() => {
    let live = true;
    api.table(dataset.id, kind, q, offset, limit).then((d) => live && setData(d)).catch(() => live && setData(null));
    return () => { live = false; };
  }, [dataset.id, kind, q, offset]);

  return (
    <details className="card">
      <summary>Xem dữ liệu đã nạp</summary>
      <div className="tabs" role="tablist">
        {TABLES.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={kind === key} className={kind === key ? 'active' : ''}
            onClick={() => { setKind(key); setOffset(0); }}>{label}</button>
        ))}
        <input type="search" placeholder="Tìm…" aria-label="Tìm trong bảng" value={q}
          onChange={(e) => { setQ(e.target.value); setOffset(0); }} />
      </div>
      {data && (
        <>
          <table className="data">
            <thead><tr>{data.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>{data.rows.map((row, i) => <tr key={i}>{row.map((v, j) => <td key={j}>{String(v)}</td>)}</tr>)}</tbody>
          </table>
          <Pager total={data.total} offset={offset} limit={limit} onChange={setOffset} />
        </>
      )}
    </details>
  );
}

export function Pager({ total, offset, limit, onChange }: { total: number; offset: number; limit: number;
  onChange: (offset: number) => void }) {
  if (total <= limit) return <p className="hint">{total} dòng</p>;
  const page = Math.floor(offset / limit) + 1, pages = Math.ceil(total / limit);
  return (
    <nav className="pager" aria-label="Phân trang">
      <button type="button" disabled={page <= 1} onClick={() => onChange(offset - limit)}>‹ Trước</button>
      <span>Trang {page}/{pages} · {total} mục</span>
      <button type="button" disabled={page >= pages} onClick={() => onChange(offset + limit)}>Sau ›</button>
    </nav>
  );
}
