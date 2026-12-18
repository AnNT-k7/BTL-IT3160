"""Contextual diagnostics and explicitly permitted, independently re-solved proposals."""
from dataclasses import replace
import math
import time

from .core import domain, explain_slot, solve, validate_schedule
from .repair import repair_schedule


def diagnose(problem, previous=None):
    """Necessary-condition checks and concrete per-session evidence.

    Every "Bất khả thi" line is a sound proof of infeasibility; the other lines are
    local evidence (not a minimal unsatisfiable core)."""
    messages = []
    session_ids = {s.session_id for s in problem.sessions}
    if previous:
        for sid in sorted(previous.keys() - session_ids):
            messages.append(f'{sid}: có trong lịch cũ nhưng đã bị xóa khỏi dữ liệu mới')
        for sid in sorted(session_ids - previous.keys()):
            messages.append(f'{sid}: buổi mới, chưa có vị trí trong lịch cũ')
    empty_domain = set()
    for session in problem.sessions:
        if previous and session.session_id in previous:
            reasons = explain_slot(problem, previous, session.session_id, previous[session.session_id])
            messages.extend(f'{session.session_id}: {reason}' for reason in reasons)
        if not domain(problem, session):
            empty_domain.add(session.session_id)
            lock = problem.locked_sessions.get(session.session_id)
            detail = f' (bị khóa tại {lock.day}/tiết {lock.period}/phòng {lock.room_id})' if lock else ''
            messages.append(f'Bất khả thi: {session.session_id} không còn vị trí hợp lệ theo ràng buộc đơn biến{detail}')
    for teacher in sorted({s.teacher_id for s in problem.sessions}):
        required = sum(s.duration for s in problem.sessions if s.teacher_id == teacher)
        available = sum(problem.availability.get((teacher, day, period), False)
                        for day in problem.days for period in range(1, problem.periods_per_day + 1))
        if required > available:
            messages.append(f'Bất khả thi: giảng viên {teacher} cần {required} tiết nhưng chỉ rảnh {available} tiết')
    total_periods = len(problem.days) * problem.periods_per_day
    if problem.formulation == 'ud2':
        # Lectures of one course, or of one curriculum, must all use different periods.
        for course in sorted({s.course_id for s in problem.sessions}):
            required = sum(s.duration for s in problem.sessions if s.course_id == course)
            usable = total_periods - sum(key[0] == course for key in problem.course_unavailability)
            if required > usable:
                messages.append(f'Bất khả thi: môn {course} cần {required} tiết nhưng chỉ được xếp trong {usable} tiết')
        for curriculum in sorted({c for s in problem.sessions for c in s.curriculum_ids}):
            required = sum(s.duration for s in problem.sessions if curriculum in s.curriculum_ids)
            if required > total_periods:
                messages.append(f'Bất khả thi: curriculum {curriculum} cần {required} tiết '
                                f'nhưng tuần chỉ có {total_periods} tiết')
    else:
        for group in sorted({s.group_id for s in problem.sessions}):
            required = sum(s.duration for s in problem.sessions if s.group_id == group)
            if required > total_periods:
                messages.append(f'Bất khả thi: nhóm {group} cần {required} tiết nhưng tuần chỉ có {total_periods} tiết')
    for room_type in sorted({s.room_type for s in problem.sessions if s.room_type}):
        required = sum(s.duration for s in problem.sessions if s.room_type == room_type)
        usable = sum(1 for r in problem.rooms if r.room_type == room_type
                     for day in problem.days for period in range(1, problem.periods_per_day + 1)
                     if (r.room_id, day, period) not in problem.room_unavailability)
        if required > usable:
            messages.append(f'Bất khả thi: loại phòng {room_type} cần {required} tiết-phòng nhưng chỉ còn {usable}')
    return messages


def _copy(problem, **changes):
    """Independent copy so candidates never share mutable containers with the input."""
    fields = {'availability': dict(problem.availability), 'preferences': dict(problem.preferences),
              'weights': dict(problem.weights), 'room_unavailability': set(problem.room_unavailability),
              'locked_sessions': dict(problem.locked_sessions), 'sessions': list(problem.sessions),
              'rooms': list(problem.rooms), 'days': list(problem.days),
              'late_periods': None if problem.late_periods is None else set(problem.late_periods)}
    fields.update(changes)
    return replace(problem, **fields)


def suggest_adjustments(problem, allowed=(), max_trials=10, time_limit=2, *, previous=None, costs=None):
    """Only test user-authorized families; never mutate the supplied problem.

    Supported families: unlock, open_room, open_availability. Each candidate is
    applied to a copy and re-solved within an equal share of the remaining budget
    (re-repaired against ``previous`` when given, so the change cost is shown).
    ``verified`` is True only when a schedule was found and re-validated; a
    timeout is reported as undetermined, never as "no adjustment exists". Results
    are bounded candidate checks, not a minimal unsatisfiable core or an
    exhaustive list of repairs.
    """
    if set(allowed) - {'unlock', 'open_room', 'open_availability'}:
        raise ValueError('Loại điều chỉnh không được hỗ trợ')
    if isinstance(max_trials, bool) or not isinstance(max_trials, int) or max_trials < 0:
        raise ValueError('max_trials phải là số nguyên không âm')
    try:
        bad_limit = isinstance(time_limit, bool) or not math.isfinite(time_limit) or time_limit < 0
    except TypeError:
        bad_limit = True
    if bad_limit:
        raise ValueError('time_limit phải hữu hạn và không âm')
    # The deadline covers preparation (domain checks, ranking, candidate list) as
    # well as re-solving. If preparation alone exhausts it, nothing was tried and
    # the empty list means "undetermined", never "no adjustment exists".
    deadline = time.perf_counter() + time_limit
    if max_trials == 0 or not allowed:
        return []

    class _Expired(Exception):
        pass

    def check_time():
        if time.perf_counter() >= deadline:
            raise _Expired

    try:
        # Try the adjustments most likely to matter first: those touching sessions with
        # no valid position, locks, or overloaded teachers; then everything else.
        sessions_by_teacher = {}
        for s in problem.sessions:
            sessions_by_teacher.setdefault(s.teacher_id, []).append(s)
        stuck = set()
        for s in problem.sessions:
            check_time()
            try:
                if not domain(problem, s, deadline):
                    stuck.add(s.session_id)
            except TimeoutError:
                raise _Expired from None
        focus_teachers = {s.teacher_id for s in problem.sessions if s.session_id in stuck or s.session_id in problem.locked_sessions}
        for teacher, owned in sessions_by_teacher.items():
            check_time()
            free = sum(problem.availability.get((teacher, d, p), False)
                       for d in problem.days for p in range(1, problem.periods_per_day + 1))
            if sum(s.duration for s in owned) > free:
                focus_teachers.add(teacher)
        duration = {s.session_id: s.duration for s in problem.sessions}
        anchors = dict(previous or {})
        anchors.update(problem.locked_sessions)
        focus_slots = {(slot.room_id, slot.day, p) for sid, slot in anchors.items()
                       for p in range(slot.period, slot.period + duration.get(sid, 1))}

        # Candidates are generated in priority order and generation stops once
        # max_trials are collected, so preparation never enumerates the full space.
        candidates = []

        def full():
            return len(candidates) >= max_trials

        if 'unlock' in allowed:
            for sid in sorted(problem.locked_sessions, key=lambda k: (k not in stuck, k)):
                if full():
                    break
                candidates.append((f'Gỡ khóa {sid}', lambda sid=sid: _copy(
                    problem, locked_sessions={k: v for k, v in problem.locked_sessions.items() if k != sid})))
        if 'open_room' in allowed and not full():
            for key in sorted(problem.room_unavailability, key=lambda k: (k not in focus_slots, k)):
                if full():
                    break
                check_time()
                candidates.append((f'Mở phòng {key}', lambda key=key: _copy(
                    problem, room_unavailability=problem.room_unavailability - {key})))
        if 'open_availability' in allowed and not full():
            for teacher in sorted(sessions_by_teacher, key=lambda t: (t not in focus_teachers, t)):
                for day in problem.days:
                    for period in range(1, problem.periods_per_day + 1):
                        if full():
                            break
                        check_time()
                        key = (teacher, day, period)
                        if not problem.availability.get(key, False):
                            candidates.append((f'Mở giờ rảnh {key}', lambda key=key: _copy(
                                problem, availability={**problem.availability, key: True})))
    except _Expired:
        return []

    proposals = []
    budget = min(max_trials, len(candidates))
    for index, (description, build) in enumerate(candidates[:budget]):
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            break
        candidate = build()
        share = remaining / (budget - index)
        if previous is not None:
            result = repair_schedule(candidate, previous, time_limit=share, costs=costs)
        else:
            result = solve(candidate, time_limit=share)
        if result['assignment'] is not None and validate_schedule(candidate, result['assignment']):
            raise RuntimeError('Đề xuất có lịch không hợp lệ')
        verified = result['status'] == 'FEASIBLE'
        conclusion = ('khả thi (đã giải lại và kiểm tra)' if verified
                      else 'vẫn vô nghiệm (đã chứng minh)' if result['status'] == 'UNSAT'
                      else 'chưa xác định (hết thời gian)')
        proposals.append({'description': description, 'status': result['status'],
                          'assignment': result['assignment'], 'problem': candidate,
                          'verified': verified, 'conclusion': conclusion,
                          'changes': result.get('changes'), 'objective': result.get('objective'),
                          'optimal': result.get('optimal')})
    return proposals
