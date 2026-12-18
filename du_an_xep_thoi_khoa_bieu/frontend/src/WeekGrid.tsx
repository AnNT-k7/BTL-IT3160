import type { Placement } from './api';
import { courseLine, layoutWeek, periodLabel, placementKey, sessionLabel } from './logic';

interface Props {
  records: Placement[];
  days: string[];
  periods: number;
  morning: number;
  colors: Record<string, { fill: string; border: string }>;
  showGroups?: boolean;
}

/** Week grid: columns are days (split into lanes when sessions overlap), rows are periods. */
export function WeekGrid({ records, days, periods, morning, colors, showGroups }: Props) {
  const layout = layoutWeek(records, days);
  const columns = ['3.2rem'];
  const start: number[] = [];
  let col = 2;
  for (const day of layout) {
    start.push(col);
    for (let i = 0; i < day.lanes; i++) columns.push(`minmax(${day.lanes > 1 ? '8.5rem' : '7rem'}, 1fr)`);
    col += day.lanes;
  }
  return (
    <div className="week-scroll">
      <div className="week" role="table" aria-label="Lưới tuần" style={{ gridTemplateColumns: columns.join(' '),
        gridTemplateRows: `2rem repeat(${periods}, minmax(3.4rem, auto))` }}>
        <div className="week-corner" role="columnheader">Tiết</div>
        {layout.map((day, i) => (
          <div key={day.day} role="columnheader" className="week-day"
            style={{ gridColumn: `${start[i]} / span ${day.lanes}`, gridRow: 1 }}>{day.day}</div>
        ))}
        {Array.from({ length: periods }, (_, p) => (
          <div key={`p${p}`} role="rowheader" className={`week-period${p + 1 === morning ? ' noon' : ''}`}
            style={{ gridColumn: 1, gridRow: p + 2 }}>{p + 1}</div>
        ))}
        {layout.map((day, i) => Array.from({ length: periods }, (_, p) => (
          <div key={`${day.day}-${p}`} aria-hidden="true" className={`week-cell${p + 1 === morning ? ' noon' : ''}`}
            style={{ gridColumn: `${start[i]} / span ${day.lanes}`, gridRow: p + 2 }} />
        )))}
        {layout.map((day, i) => day.blocks.map((b) => {
          const color = colors[b.course_code] ?? { fill: '#eee', border: '#888' };
          return (
            <div key={placementKey(b)} role="cell" className="week-block"
              title={[courseLine(b), b.course_name, b.class_type, sessionLabel(b), `${b.day} ${periodLabel(b)}`,
                `phòng ${b.room}`, `GV ${b.teacher}`].filter(Boolean).join(' · ')}
              style={{ gridColumn: start[i] + b.lane, gridRow: `${b.start_period + 1} / span ${b.duration}`,
                background: color.fill, borderLeftColor: color.border }}>
              <strong>{courseLine(b)}</strong>
              {b.course_name && <span className="course-name">{b.course_name}</span>}
              {(sessionLabel(b) || b.class_type) && (
                <span className="mono">{[b.class_type, sessionLabel(b)].filter(Boolean).join(' · ')}</span>)}
              <span>Phòng {b.room}</span>
              <span>GV {b.teacher}</span>
              {showGroups && <span>Nhóm {b.groups.join(', ')}</span>}
              {b.weeks && <span>Tuần {b.weeks}</span>}
            </div>
          );
        }))}
      </div>
    </div>
  );
}
