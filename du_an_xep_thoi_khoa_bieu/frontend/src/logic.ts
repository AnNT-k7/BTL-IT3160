// Pure helpers (no React): constraint form -> API payload, week-grid layout, colors, copy text.
import type { ChosenClass, ConstraintSet, Dataset, Pin, Placement } from './api';

// ------------------------------------------------------------------ constraint form

export interface Toggle<T> { on: boolean; value: T }

export interface ConstraintForm {
  blocked: Record<string, { morning: boolean; afternoon: boolean }>;
  maxPeriods: Toggle<number>;
  maxDays: Toggle<number>;
  earliest: Toggle<number>;
  latest: Toggle<number>;
  maxGaps: Toggle<number>;
  excludedRooms: string[];
  teacherDaysOff: [string, string][];
  pinned: Record<string, Pin>;
  wDays: Toggle<number>;
  wRoomChanges: Toggle<number>;
  wEarly: Toggle<number>;
  earlyUntil: number;
  wTeacherDays: Toggle<number>;
  wPreferred: Toggle<number>;
  preferredRooms: string;
}

export function defaultForm(dataset: Dataset): ConstraintForm {
  const p = dataset.dims.periods_per_day;
  return {
    blocked: Object.fromEntries(dataset.dims.days.map((d) => [d, { morning: false, afternoon: false }])),
    maxPeriods: { on: false, value: Math.min(p, 4) },
    maxDays: { on: false, value: Math.max(1, dataset.dims.days.length - 1) },
    earliest: { on: false, value: Math.min(2, p) },
    latest: { on: false, value: Math.max(1, p - 1) },
    maxGaps: { on: false, value: 1 },
    excludedRooms: [],
    teacherDaysOff: [],
    pinned: {},
    wDays: { on: false, value: 2 },
    wRoomChanges: { on: false, value: 1 },
    wEarly: { on: false, value: 1 },
    earlyUntil: 1,
    wTeacherDays: { on: false, value: 1 },
    wPreferred: { on: false, value: 1 },
    preferredRooms: '',
  };
}

export function buildConstraints(form: ConstraintForm): ConstraintSet {
  const out: ConstraintSet = {};
  const halves: [string, 'morning' | 'afternoon'][] = [];
  for (const [day, b] of Object.entries(form.blocked)) {
    if (b.morning) halves.push([day, 'morning']);
    if (b.afternoon) halves.push([day, 'afternoon']);
  }
  if (halves.length) out.blocked_halves = halves;
  if (form.maxPeriods.on) out.max_periods_per_day = form.maxPeriods.value;
  if (form.maxDays.on) out.max_days = form.maxDays.value;
  if (form.earliest.on) out.earliest_period = form.earliest.value;
  if (form.latest.on) out.latest_period = form.latest.value;
  if (form.maxGaps.on) out.max_gaps_per_day = form.maxGaps.value;
  if (form.excludedRooms.length) out.excluded_rooms = [...form.excludedRooms];
  if (form.teacherDaysOff.length) out.teacher_days_off = form.teacherDaysOff.map(([t, d]) => [t, d]);
  if (Object.keys(form.pinned).length) out.pinned = { ...form.pinned };
  if (form.wDays.on) out.w_days = form.wDays.value;
  if (form.wRoomChanges.on) out.w_room_changes = form.wRoomChanges.value;
  if (form.wEarly.on) {
    out.w_early = form.wEarly.value;
    out.early_until = form.earlyUntil;
  }
  if (form.wTeacherDays.on) out.w_teacher_days = form.wTeacherDays.value;
  const prefixes = form.preferredRooms.split(/[,\s]+/).map((s) => s.trim()).filter(Boolean);
  if (form.wPreferred.on && prefixes.length) {
    out.w_preferred_rooms = form.wPreferred.value;
    out.preferred_rooms = prefixes;
  }
  return out;
}

/** Human list of the options a payload switches on (shown above the results). */
export function describeConstraints(c: ConstraintSet): string[] {
  const out: string[] = [];
  const half = { morning: 'sáng', afternoon: 'chiều' } as const;
  if (c.blocked_halves?.length) out.push('Nghỉ ' + c.blocked_halves.map(([d, h]) => `${half[h]} ${d}`).join(', '));
  if (c.max_periods_per_day) out.push(`Tối đa ${c.max_periods_per_day} tiết/ngày`);
  if (c.max_days) out.push(`Tối đa ${c.max_days} ngày học/tuần`);
  if (c.earliest_period) out.push(`Không học trước tiết ${c.earliest_period}`);
  if (c.latest_period) out.push(`Không học sau tiết ${c.latest_period}`);
  if (c.max_gaps_per_day != null) out.push(`Tối đa ${c.max_gaps_per_day} tiết trống/ngày`);
  if (c.excluded_rooms?.length) out.push('Không dùng phòng ' + c.excluded_rooms.join(', '));
  if (c.teacher_days_off?.length) out.push('GV nghỉ: ' + c.teacher_days_off.map(([t, d]) => `${t} ${d}`).join(', '));
  if (c.pinned && Object.keys(c.pinned).length)
    out.push('Ghim: ' + Object.entries(c.pinned).map(([s, p]) => `${s}→${p.day} tiết ${p.start_period} ${p.room_id}`).join(', '));
  if (c.w_days) out.push(`Ưu tiên ít ngày đến trường (×${c.w_days})`);
  if (c.w_room_changes) out.push(`Ưu tiên ít đổi phòng (×${c.w_room_changes})`);
  if (c.w_early) out.push(`Tránh tiết ≤ ${c.early_until} (×${c.w_early})`);
  if (c.w_teacher_days) out.push(`Ưu tiên ít ngày dạy của GV (×${c.w_teacher_days})`);
  if (c.w_preferred_rooms) out.push(`Ưu tiên phòng ${c.preferred_rooms?.join(', ')} (×${c.w_preferred_rooms})`);
  return out;
}

export interface Scope { courses: string[]; groups: string[]; teachers: string[] }

/** Sessions kept by a scope: chosen course AND one chosen group AND chosen teacher (same rule as the API). */
export function inScope(s: { course_id: string; groups: string[]; teacher_id: string }, scope: Scope): boolean {
  return scope.courses.includes(s.course_id) && s.groups.some((g) => scope.groups.includes(g))
    && scope.teachers.includes(s.teacher_id);
}

/** Request fields for a scope: a dimension is sent only when it is narrowed. */
export function scopeRequest(scope: Scope, all: Scope): Partial<Scope> {
  const out: Partial<Scope> = {};
  for (const k of ['courses', 'groups', 'teachers'] as const) if (scope[k].length !== all[k].length) out[k] = scope[k];
  return out;
}

/** Parse typed course codes ("HP-AI, HP-TRR HP-MANG") against the dataset; unknown ones reported. */
export function parseCourseCodes(text: string, known: string[]): { found: string[]; unknown: string[] } {
  const byUpper = new Map(known.map((c) => [c.toUpperCase(), c]));
  const found: string[] = [], unknown: string[] = [];
  for (const raw of text.split(/[\s,;]+/).map((s) => s.trim()).filter(Boolean)) {
    const hit = byUpper.get(raw.toUpperCase());
    if (hit) { if (!found.includes(hit)) found.push(hit); } else if (!unknown.includes(raw)) unknown.push(raw);
  }
  return { found, unknown };
}

// ------------------------------------------------------------------ week grid layout

export type ViewKind = 'group' | 'teacher' | 'room' | 'all';

export function filterPlacements(records: Placement[], kind: ViewKind, key: string): Placement[] {
  switch (kind) {
    case 'group': return records.filter((r) => r.groups.includes(key));
    case 'teacher': return records.filter((r) => r.teacher === key);
    case 'room': return records.filter((r) => r.room === key);
    default: return records;
  }
}

export interface Block extends Placement { lane: number }
export interface DayLayout { day: string; lanes: number; blocks: Block[] }

/** Assign overlapping sessions of a day to side-by-side lanes (greedy interval colouring). */
export function layoutWeek(records: Placement[], days: string[]): DayLayout[] {
  return days.map((day) => {
    const items = records.filter((r) => r.day === day)
      .sort((a, b) => a.start_period - b.start_period || b.duration - a.duration || placementKey(a).localeCompare(placementKey(b)));
    const laneEnd: number[] = [];
    const blocks: Block[] = items.map((item) => {
      let lane = laneEnd.findIndex((end) => end < item.start_period);
      if (lane < 0) {
        lane = laneEnd.length;
        laneEnd.push(0);
      }
      laneEnd[lane] = item.start_period + item.duration - 1;
      return { ...item, lane };
    });
    return { day, lanes: Math.max(1, laneEnd.length), blocks };
  });
}

const PALETTE = ['#cfe3ff', '#ffd9c2', '#d4f0d0', '#f3d1f4', '#fff0b3', '#c9f1ee', '#ffd1d6', '#e2dcff',
  '#e8f3c4', '#ffe0f0', '#d6e9f8', '#f5e1c8'];
const BORDER = ['#3f73c4', '#c4621f', '#3f8f37', '#9a45a0', '#a3861a', '#23877f', '#c23a4e', '#5b4bc4',
  '#6f8a1f', '#b8457f', '#3c7fae', '#9a6a2c'];

/** Stable colour per course: same course -> same colour in every schedule. */
export function courseColors(courses: string[]): Record<string, { fill: string; border: string }> {
  const sorted = [...new Set(courses)].sort();
  return Object.fromEntries(sorted.map((c, i) => [c, { fill: PALETTE[i % PALETTE.length], border: BORDER[i % BORDER.length] }]));
}

export function periodLabel(p: Placement): string {
  const end = p.start_period + p.duration - 1;
  return end > p.start_period ? `tiết ${p.start_period}-${end}` : `tiết ${p.start_period}`;
}

/** Unique, stable key of a placement (React keys, sorting). */
export function placementKey(p: Placement): string {
  return [p.course_code, p.class_code, p.session_code, p.lecture, p.day, p.start_period, p.room].join('|');
}

/** The session's own code, or its lecture number when the input format has no session codes. */
export function sessionLabel(p: Placement): string {
  return p.session_code || (p.lecture ? `${p.course_code} ${p.lecture}` : '');
}

/** "IT3160 · lớp 123456" — the class code is shown when the input has one. */
export function courseLine(p: Placement): string {
  return p.course_code + (p.class_code ? ` · lớp ${p.class_code}` : '');
}

/** Plain text of a schedule (or one view of it), for the clipboard. */
export function copyText(records: Placement[], days: string[]): string {
  const order = new Map(days.map((d, i) => [d, i]));
  return [...records]
    .sort((a, b) => (order.get(a.day)! - order.get(b.day)!) || a.start_period - b.start_period
      || placementKey(a).localeCompare(placementKey(b)))
    .map((r) => [r.day, periodLabel(r), r.course_code, r.course_name, r.class_code ? `lớp ${r.class_code}` : '',
      r.class_type, sessionLabel(r), `phòng ${r.room}`, `GV ${r.teacher}`, r.groups.join(' '),
      r.weeks ? `tuần ${r.weeks}` : ''].filter(Boolean).join('\t'))
    .join('\n');
}

/** Chosen classes (class-choice data) sorted by course then group. */
export function chosenClasses(chosen: ChosenClass[] | undefined): ChosenClass[] {
  return [...(chosen ?? [])].sort((a, b) => a.course_code.localeCompare(b.course_code) || a.group.localeCompare(b.group));
}

/** Class codes to paste into a registration form: "HP-AI L2, HP-TRR L1"; the group is added only
 * when a course has several chosen classes. */
export function classCodes(chosen: ChosenClass[] | undefined): string {
  const rows = chosenClasses(chosen);
  const multi = new Set(rows.filter((r, i) => rows.findIndex((x) => x.course_code === r.course_code) !== i)
    .map((r) => r.course_code));
  return rows.map((r) => `${r.course_code}${multi.has(r.course_code) ? ` (${r.group})` : ''} ${r.class_code}`).join(', ');
}

export function sessionCodes(records: Placement[]): string {
  return [...new Set(records.map(sessionLabel).filter(Boolean))].sort().join(', ');
}
