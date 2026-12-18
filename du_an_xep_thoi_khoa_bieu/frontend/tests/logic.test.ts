import { describe, expect, it } from 'vitest';
import type { Dataset, Placement } from '../src/api';
import { parseRoute } from '../src/App';
import { buildConstraints, copyText, courseColors, defaultForm, describeConstraints, filterPlacements, layoutWeek,
  sessionCodes, chosenClasses, classCodes } from '../src/logic';

const dataset = {
  id: 'd', label: 'x', source: 'sample', kind: 'sample', formulation: 'legacy',
  summary: { sessions: 2, rooms: 1, teachers: 1, groups: 1, days: 2, periods: 6, courses: 1, weekly_sessions: 0 },
  dims: { days: ['T2', 'T3'], periods_per_day: 6, morning_periods: 3, rooms: [{ id: 'P1', capacity: 50, type: 'normal' }], courses: [],
    teachers: ['GV1'], groups: ['G1'], sessions: [] },
  defaults: { time_limit: 5, weights: null }, limits: { time_limit_max: 120, pool_size_max: 100, runs_max: 8 },
} as Dataset;

const p = (id: string, day: string, start: number, duration = 1, extra: Partial<Placement> = {}): Placement => ({
  session_code: id, course_code: 'C' + id, course_name: '', class_code: '', class_type: '', lecture: '',
  teacher: 'GV1', groups: ['G1'], day, day_index: 0, start_period: start, end_period: start + duration - 1, duration,
  room: 'P1', weeks: '', size: 30, ...extra,
});

describe('constraint form', () => {
  it('is empty by default: the dataset problem is solved unchanged', () => {
    expect(buildConstraints(defaultForm(dataset))).toEqual({});
  });

  it('maps every enabled toggle to the API field', () => {
    const form = defaultForm(dataset);
    form.blocked.T2.morning = true;
    form.blocked.T3.afternoon = true;
    form.maxPeriods = { on: true, value: 4 };
    form.maxDays = { on: true, value: 1 };
    form.earliest = { on: true, value: 2 };
    form.latest = { on: true, value: 5 };
    form.maxGaps = { on: true, value: 0 };
    form.excludedRooms = ['P1'];
    form.teacherDaysOff = [['GV1', 'T3']];
    form.pinned = { S1: { day: 'T2', start_period: 3, room_id: 'P1' } };
    form.wDays = { on: true, value: 2 };
    form.wEarly = { on: true, value: 1 };
    form.earlyUntil = 1;
    form.wPreferred = { on: true, value: 3 };
    form.preferredRooms = 'D3-, P1';
    const c = buildConstraints(form);
    expect(c).toEqual({
      blocked_halves: [['T2', 'morning'], ['T3', 'afternoon']], max_periods_per_day: 4, max_days: 1, earliest_period: 2,
      latest_period: 5, max_gaps_per_day: 0, excluded_rooms: ['P1'], teacher_days_off: [['GV1', 'T3']],
      pinned: { S1: { day: 'T2', start_period: 3, room_id: 'P1' } }, w_days: 2, w_early: 1, early_until: 1,
      w_preferred_rooms: 3, preferred_rooms: ['D3-', 'P1'],
    });
    const text = describeConstraints(c).join(' | ');
    expect(text).toContain('Nghỉ sáng T2, chiều T3');
    expect(text).toContain('Tối đa 0 tiết trống/ngày');
  });

  it('describes the full echo of the server (nulls, empty lists, zero weights) as nothing', () => {
    expect(describeConstraints({ blocked_halves: [], max_days: null, max_gaps_per_day: null, w_days: 0, pinned: {} })).toEqual([]);
  });
});

describe('week layout', () => {
  it('puts overlapping sessions of a day in separate lanes and reuses free lanes', () => {
    const [t2, t3] = layoutWeek([p('A', 'T2', 1, 2), p('B', 'T2', 2), p('C', 'T2', 3), p('D', 'T3', 1)], ['T2', 'T3']);
    expect(t2.lanes).toBe(2);
    const lane = Object.fromEntries(t2.blocks.map((b) => [b.session_code, b.lane]));
    expect(lane.A).not.toBe(lane.B);
    expect(lane.C).toBe(lane.A);
    expect(t3.lanes).toBe(1);
  });

  it('filters by group, teacher and room', () => {
    const rows = [p('A', 'T2', 1), p('B', 'T2', 2, 1, { groups: ['G2'], teacher: 'GV2', room: 'P2' })];
    expect(filterPlacements(rows, 'group', 'G2').map((r) => r.session_code)).toEqual(['B']);
    expect(filterPlacements(rows, 'teacher', 'GV1').map((r) => r.session_code)).toEqual(['A']);
    expect(filterPlacements(rows, 'room', 'P2').map((r) => r.session_code)).toEqual(['B']);
    expect(filterPlacements(rows, 'all', '')).toHaveLength(2);
  });

  it('gives each course a stable colour', () => {
    const a = courseColors(['X', 'Y', 'X']);
    const b = courseColors(['Y', 'X']);
    expect(a.X).toEqual(b.X);
    expect(a.X).not.toEqual(a.Y);
  });

  it('copies a sorted, readable schedule', () => {
    const rows = [p('B', 'T3', 1), p('A', 'T2', 4, 2)];
    expect(copyText(rows, ['T2', 'T3']).split('\n')[0]).toBe('T2\ttiết 4-5\tCA\tA\tphòng P1\tGV GV1\tG1');
    expect(sessionCodes(rows)).toBe('A, B');
  });
});

describe('routes', () => {
  it('parses hash routes', () => {
    expect(parseRoute('')).toEqual({ step: 'data' });
    expect(parseRoute('#/d/abc')).toEqual({ step: 'constraints', dataset: 'abc' });
    expect(parseRoute('#/d/abc/j/xyz')).toEqual({ step: 'results', dataset: 'abc', job: 'xyz' });
  });
});

describe('course codes', () => {
  it('matches typed codes case-insensitively and reports unknown ones', async () => {
    const { parseCourseCodes } = await import('../src/logic');
    expect(parseCourseCodes('hp01, HP03;XX  hp01', ['HP01', 'HP02', 'HP03'])).toEqual({ found: ['HP01', 'HP03'], unknown: ['XX'] });
  });
});

describe('scope', () => {
  it('keeps sessions in every chosen dimension and sends only narrowed ones', async () => {
    const { inScope, scopeRequest } = await import('../src/logic');
    const all = { courses: ['A', 'B'], groups: ['G1', 'G2'], teachers: ['T1', 'T2'] };
    const scope = { ...all, teachers: ['T2'] };
    expect(inScope({ course_id: 'A', groups: ['G1'], teacher_id: 'T1' }, scope)).toBe(false);
    expect(inScope({ course_id: 'A', groups: ['G1', 'G9'], teacher_id: 'T2' }, scope)).toBe(true);
    expect(scopeRequest(scope, all)).toEqual({ teachers: ['T2'] });
  });
});

describe('class choice', () => {
  it('lists chosen classes sorted and copies registration codes', () => {
    const c = (course_code: string, group: string, class_code: string) => ({ course_code, course_name: '', group, class_code });
    const chosen = [c('HP-TRR', 'NHOM-A', 'L1'), c('HP-AI', 'NHOM-A', 'L2')];
    expect(chosenClasses(chosen).map((x) => x.course_code)).toEqual(['HP-AI', 'HP-TRR']);
    expect(classCodes(chosen)).toBe('HP-AI L2, HP-TRR L1');
    expect(classCodes([c('HP-AI', 'N1', 'L1'), c('HP-AI', 'N2', 'L3')])).toBe('HP-AI (N1) L1, HP-AI (N2) L3');
    expect(classCodes(undefined)).toBe('');
  });
});
