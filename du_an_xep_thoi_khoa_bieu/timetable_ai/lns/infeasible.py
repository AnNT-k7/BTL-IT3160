"""Explain why no feasible schedule was found.

Three kinds of findings, each tagged so the UI can present them differently:

- ``proof``: a sound necessary-condition failure (from ``diagnostics.diagnose`` or the
  checks below). One proof is enough to say the instance is infeasible.
- ``culprit``: a user option whose removal makes a schedule appear (re-solved and
  validated), i.e. the option conflicts with the data or with other options.
- ``evidence``: sessions the search could not place most often, with the reason
  reported by ``core.explain_slot`` for their best value. Hints, not proofs.

Messages never format an entity name themselves: they carry ``refs`` tokens that the
presenter resolves with the Catalog, because the solver only sees integer IDs.
"""
from __future__ import annotations

from ..core import Slot, explain_slot
from ..diagnostics import diagnose
from ..refs import token as T
from .constraints import HALF_LABEL, HARD_LABELS, Constraints, slot_rejection, student_groups


def _finding(kind, message, **extra):
    return {'kind': kind, 'message': message, **extra}


def option_label(cons: Constraints, name: str) -> str:
    value = getattr(cons, name)
    label = HARD_LABELS[name]
    if name == 'blocked_halves':
        return label + ' ' + ', '.join(f'{HALF_LABEL[h]} {T("d", d)}' for d, h in value)
    if name in ('excluded_rooms',):
        return f'{label} {", ".join(T("r", r) for r in value)}'
    if name == 'teacher_days_off':
        return label + ' ' + ', '.join(f'{T("t", t)}/{T("d", d)}' for t, d in value)
    if name == 'pinned':
        return label + ' ' + ', '.join(T('s', sid) for sid in sorted(value))
    return f'{label} {value}'


def static_findings(inst) -> list[dict]:
    """Proofs available without search: dataset proofs and user-option domain wipe-outs."""
    problem, cons = inst.problem, inst.cons
    findings = [_finding('proof', m) for m in diagnose(problem, T) if m.startswith('Bất khả thi')]
    from ..core import domain
    for i, session in enumerate(inst.sessions):
        if inst.values[i] or (inst.option[i] is None and not inst.base_size[i]):
            continue  # dataset-level empty domains are already reported by diagnose()
        reasons = {}
        for m in inst.var_members[i]:
            for slot in domain(problem, inst.members[m]):
                reason = slot_rejection(problem, cons, inst.members[m], slot)
                reasons[reason] = reasons.get(reason, 0) + 1
        names = [option_label(cons, r) for r in HARD_LABELS if r in reasons]
        if inst.option[i] is not None:
            course, group = inst.option[i]
            findings.append(_finding(
                'proof', f'Bất khả thi: học phần {T("c", course)} của nhóm {T("g", group)} không còn lớp nào xếp được '
                         f'(các lớp có buổi trùng nhau hoặc bị loại bởi ràng buộc tùy chọn: {"; ".join(names) or "không"})',
                options=[r for r in HARD_LABELS if r in reasons]))
            continue
        findings.append(_finding(
            'proof', f'Bất khả thi: buổi {T("s", session.session_id)} (môn {T("c", session.course_id)}, nhóm '
                     f'{"/".join(T("q" if problem.formulation == "ud2" else "g", g) for g in student_groups(problem, session)) or T("g", session.group_id)}) '
                     f'không còn vị trí hợp lệ sau ràng buộc tùy chọn: {"; ".join(names)}', session_id=session.session_id,
            options=[r for r in HARD_LABELS if r in reasons]))
    # Per student group: required periods vs. what max_days x max_periods_per_day allows.
    if cons.max_days is not None or cons.max_periods_per_day is not None:
        need, weekly = {}, set()
        for i in range(inst.n):
            members = inst.var_members[i]
            if inst.option[i] is None:
                per_group = {g: inst.mdur[members[0]] for g in inst.mgroups[members[0]]}
            else:  # lower bound: the shortest class of the option group
                per_group = {}
                for value in inst.values[i]:
                    total = {}
                    for m, _ in value:
                        for g in inst.mgroups[m]:
                            total[g] = total.get(g, 0) + inst.mdur[m]
                    for g, t in total.items():
                        per_group[g] = min(per_group.get(g, t), t)
            for g, t in per_group.items():
                need[g] = need.get(g, 0) + t
            for m in members:
                if inst.members[m].weeks:
                    weekly.update(inst.mgroups[m])
        days = cons.max_days if cons.max_days is not None else len(problem.days)
        per_day = cons.max_periods_per_day if cons.max_periods_per_day is not None else problem.periods_per_day
        for g in sorted(need):
            if g not in weekly and need[g] > days * per_day:
                findings.append(_finding(
                    'proof', f'Bất khả thi: nhóm {T("q" if problem.formulation == "ud2" else "g", g)} cần {need[g]} tiết/tuần nhưng ràng buộc chỉ cho '
                             f'{days} ngày × {per_day} tiết = {days * per_day} tiết',
                    options=[n for n in ('max_days', 'max_periods_per_day') if getattr(cons, n) is not None]))
    return findings


def evidence_findings(inst, failures: dict, limit: int = 5) -> list[dict]:
    """Hardest-to-place sessions and why their least-blocked value fails (empty schedule context)."""
    problem = inst.problem
    out = []
    for i, count in sorted(failures.items(), key=lambda item: (-item[1], inst.ids[item[0]]))[:limit]:
        session = inst.sessions[i]
        detail = ''
        if inst.option[i] is not None:
            course, group = inst.option[i]
            out.append(_finding('evidence', f'Học phần {T("c", course)} của nhóm {T("g", group)} (chọn một trong '
                                            f'{len(set(inst.sections[i]))} lớp) bị đẩy ra {count} lần khi tìm lịch; '
                                            f'còn {len(inst.values[i])} phương án lớp-vị trí'))
            continue
        if inst.values[i]:
            slot = inst.slot(i, 0)
            reasons = explain_slot(problem, {}, session.session_id, Slot(slot.day, slot.period, slot.room_id), T)
            detail = (f'; ứng viên {T("d", slot.day)}/tiết {slot.period}/{T("r", slot.room_id)}'
                      + (f': {reasons[0]}' if reasons else ''))
        out.append(_finding('evidence', f'Buổi {T("s", session.session_id)} (môn {T("c", session.course_id)}, giảng viên '
                                        f'{T("t", session.teacher_id)}) bị đẩy ra {count} lần khi tìm lịch; chỉ còn '
                                        f'{len(inst.values[i])} vị trí ứng viên{detail}',
                            session_id=session.session_id))
    return out
