import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, type Dataset, type Job, type Placement } from '../src/api';
import { courseColors, defaultForm } from '../src/logic';
import { ConstraintsStep } from '../src/ConstraintsStep';
import { WeekGrid } from '../src/WeekGrid';
import { ResultsStep } from '../src/ResultsStep';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('course selection', () => {
  it('shows the original course name and sends the original code when a named course is selected', () => {
    const dataset: Dataset = {
      id: 'data', label: 'Dữ liệu', source: 'upload', kind: 'csv', formulation: 'legacy',
      summary: { sessions: 1, rooms: 1, teachers: 1, groups: 1, days: 1, periods: 4, courses: 1, weekly_sessions: 0 },
      dims: { days: ['T2'], periods_per_day: 4, morning_periods: 2,
        rooms: [{ id: 'D3-101', capacity: 40, type: 'normal' }], teachers: ['GV1'], groups: ['CNTT-K71'],
        courses: [{ id: 'IT3160', course_name: 'Nhập môn trí tuệ nhân tạo', sessions: 1 }],
        sessions: [{ id: '123456-B1', course_id: 'IT3160', teacher_id: 'GV1', groups: ['CNTT-K71'], duration: 2,
          size: 30, weeks: [] }] },
      defaults: { time_limit: 3, weights: null }, limits: { time_limit_max: 60, pool_size_max: 10, runs_max: 3 },
    };
    const setScope = vi.fn();
    render(<ConstraintsStep dataset={dataset} form={defaultForm(dataset)} setForm={vi.fn()}
      options={{ time_limit: 3, pool_size: 1, seed: 1, runs: 1 }} setOptions={vi.fn()}
      weights={null} setWeights={vi.fn()} scope={{ courses: [], teachers: ['GV1'], groups: ['CNTT-K71'] }}
      setScope={setScope} onBack={vi.fn()} onStarted={vi.fn()} />);
    const course = screen.getByRole('checkbox', { name: /IT3160.*Nhập môn trí tuệ nhân tạo/ });
    expect(screen.queryByRole('spinbutton', { name: 'Seed' })).toBeNull();
    expect(screen.queryByRole('spinbutton', { name: /Số lần chạy độc lập/ })).toBeNull();
    expect(screen.getByRole('spinbutton', { name: 'Số lịch muốn nhận' })).toBeTruthy();
    expect(screen.getByRole('spinbutton', { name: 'Thời gian chạy tối đa (giây)' })).toBeTruthy();
    fireEvent.click(course);
    expect(setScope).toHaveBeenCalledWith({ courses: ['IT3160'], teachers: ['GV1'], groups: ['CNTT-K71'] });
  });
});

describe('result messages', () => {
  it.each([
    ['UNSAT', 'Không có lịch thỏa các ràng buộc.'],
    ['TIMEOUT', 'Chưa tìm được lịch trong thời gian đã đặt.'],
  ] as const)('shows actionable %s findings without search details', async (status, message) => {
    const job: Job = {
      id: 'job', dataset_id: 'data', state: 'succeeded', queued_position: null, elapsed: 1,
      time_limit: 1, error: null,
      request: { constraints: {}, options: { time_limit: 1, pool_size: 10, seed: 0, runs: 1 },
        weights: null, courses: null, groups: null, teachers: null },
      result: { status, count: 0, elapsed: 1, schedules: [], stats: {}, findings: [
        { kind: 'proof', message: 'Bất khả thi: buổi S1 không còn vị trí hợp lệ theo ràng buộc đơn biến' },
        { kind: 'evidence', message: 'Buổi S2 (môn IT3160, giảng viên GV1) bị đẩy ra 25 lần khi tìm lịch; chỉ còn 3 vị trí ứng viên; ứng viên T2/tiết 1/P1: giảng viên bận' },
      ] },
    };
    if (status === 'UNSAT') job.result!.findings.push({ kind: 'proof',
      message: 'Bất khả thi: tìm kiếm quay lui đầy đủ (42 nút) không có lịch nào thỏa mọi ràng buộc cứng' });
    vi.spyOn(api, 'job').mockResolvedValue(job);
    const { container } = render(<ResultsStep dataset={{} as Dataset} jobId="job" onEdit={vi.fn()} />);
    await screen.findByRole('alert');
    expect(screen.getAllByText(message).length).toBeGreaterThan(0);
    expect(screen.getByText(/Buổi S2.*chưa xếp được.*giảng viên bận/)).toBeTruthy();
    expect(screen.getByText(/buổi S1.*thời gian, phòng và các ràng buộc đã đặt/)).toBeTruthy();
    expect(container.textContent).not.toMatch(/LNS|quay lui|42 nút|25 lần|3 vị trí ứng viên|đơn biến/);
  });
});

describe('schedule comparison', () => {
  it('keeps the chosen view (room) when switching to another schedule', async () => {
    const dataset = {
      id: 'data', label: 'Dữ liệu', source: 'upload', kind: 'csv', formulation: 'legacy',
      dims: { days: ['T2'], periods_per_day: 4, morning_periods: 2,
        rooms: [{ id: 'D3-101', capacity: 40, type: 'normal' }, { id: 'D9-201', capacity: 40, type: 'normal' }],
        teachers: ['GV1'], groups: ['NH01'], courses: [],
        sessions: [{ id: 'S1', course_id: 'IT3160', teacher_id: 'GV1', groups: ['NH01'], duration: 1, size: 30, weeks: [] }] },
    } as unknown as Dataset;
    const summary = (rank: number) => ({ rank, cost: rank, parts: {}, stats: { groups: 1, school_days_avg: 1,
      school_days_max: 1, idle_periods: 0, room_changes: 0, days_used: 1 } });
    const job: Job = {
      id: 'job', dataset_id: 'data', state: 'succeeded', queued_position: null, elapsed: 1, time_limit: 1, error: null,
      request: { constraints: {}, options: { time_limit: 1, pool_size: 2, seed: 0, runs: 1 },
        weights: null, courses: null, groups: null, teachers: null },
      result: { status: 'FEASIBLE', count: 2, elapsed: 1, stats: {}, findings: [], schedules: [summary(1), summary(2)] },
    };
    const record = (room: string): Placement => ({ session_code: 'S1', course_code: 'IT3160', course_name: '',
      class_code: '', class_type: '', lecture: '', teacher: 'GV1', groups: ['NH01'], day: 'T2', day_index: 0,
      start_period: 1, end_period: 1, duration: 1, room, weeks: '', size: 30 });
    vi.spyOn(api, 'job').mockResolvedValue(job);
    vi.spyOn(api, 'schedules').mockImplementation(async (_id, offset) => ({ total: 2, offset, limit: 1,
      schedules: [{ ...summary(offset + 1), records: [record(offset === 0 ? 'D3-101' : 'D9-201')] }] }) as never);
    render(<ResultsStep dataset={dataset} jobId="job" onEdit={vi.fn()} />);
    const mode = await screen.findByRole('combobox', { name: 'Xem theo' }) as HTMLSelectElement;
    fireEvent.change(mode, { target: { value: 'room' } });
    expect((screen.getByRole('combobox', { name: 'Chọn đối tượng' }) as HTMLSelectElement).value).toBe('D3-101');
    fireEvent.click(screen.getByRole('button', { name: 'Lịch 2' }));
    const after = await screen.findByText('Lịch 2 — chi phí 2', { exact: false });
    expect(after).toBeTruthy();
    expect((screen.getByRole('combobox', { name: 'Xem theo' }) as HTMLSelectElement).value).toBe('room');
    expect((screen.getByRole('combobox', { name: 'Chọn đối tượng' }) as HTMLSelectElement).value).toBe('D9-201');
  });
});

describe('WeekGrid', () => {
  it('shows course, session, room and teacher in the right column and rows', () => {
    const records: Placement[] = [
      { session_code: 'S1', course_code: 'IT3160', course_name: 'Nhập môn trí tuệ nhân tạo', class_code: '123456',
        class_type: 'LT+BT', lecture: '', teacher: 'GV01', groups: ['NH01'], day: 'T3', day_index: 1, start_period: 2,
        end_period: 3, duration: 2, room: 'D3-101', weeks: '1-8', size: 40 },
    ];
    const { container } = render(<WeekGrid records={records} days={['T2', 'T3']} periods={6} morning={3}
      colors={courseColors(['IT3160'])} />);
    expect(screen.getByText('IT3160 · lớp 123456')).toBeTruthy();
    expect(screen.getByText('Nhập môn trí tuệ nhân tạo')).toBeTruthy();
    expect(screen.getByText('LT+BT · S1')).toBeTruthy();
    expect(screen.getByText('Phòng D3-101')).toBeTruthy();
    expect(screen.getByText('GV GV01')).toBeTruthy();
    expect(screen.getByText('Tuần 1-8')).toBeTruthy();
    const block = container.querySelector('.week-block') as HTMLElement;
    expect(block.style.gridColumn).toBe('3');
    expect(block.style.gridRow).toBe('3 / span 2');
    expect(screen.getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Tiết', 'T2', 'T3']);
  });
});
