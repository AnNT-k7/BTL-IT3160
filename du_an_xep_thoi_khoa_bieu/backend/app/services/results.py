"""Result projection, explanation and exports (legacy screen_results/downloads parity).

Every schedule leaves the server only after ``validate_schedule`` on the snapshot it
was produced from, and only while that snapshot still matches the current inputs.
"""
from timetable_ai.core import Slot, explain_slot, export_csv, score, validate_schedule

from ..domain import presenters as P
from ..domain.copytext import t
from ..domain.state import FRESH, REPAIR, numeric_proof_applicable, stale_parts
from ..errors import ApiError
from .workspace import current_entry, slot_dto

TASK_LABELS = {FRESH: 'task.fresh', REPAIR: 'task.repair'}
SOURCE_LABELS = {'demo': 'data.source.demo', 'repair_demo': 'data.source.repair', 'upload': 'data.source.upload'}
EXPORTS = {
    'schedule_safe.csv': ('lich_hoc_bang_tinh.csv', 'text/csv; charset=utf-8'),
    'schedule.csv': ('schedule.csv', 'text/csv; charset=utf-8'),
    'changes.csv': ('thay_doi_lich.csv', 'text/csv; charset=utf-8'),
    'report.txt': ('tom_tat_ket_qua.txt', 'text/plain; charset=utf-8'),
}


def _records(problem, assignment, locked=(), changed=()):
    sessions = {s.session_id: s for s in problem.sessions}
    out = []
    for sid, slot in sorted(assignment.items()):
        session = sessions.get(sid)
        if session is None:
            continue  # removed sessions appear in the change table only
        out.append({'session_id': sid, 'course_id': session.course_id, 'teacher_id': session.teacher_id,
                    'group_id': ', '.join(session.curriculum_ids) if problem.formulation == 'ud2' else session.group_id,
                    'curriculum_ids': list(session.curriculum_ids), 'day': slot.day, 'start_period': slot.period,
                    'duration': session.duration, 'room_id': slot.room_id,
                    'locked': sid in locked, 'changed': sid in changed})
    return out


def numeric_ok(entry):
    return entry.mode == FRESH or numeric_proof_applicable(entry.problem, entry.costs)


def entry_state(entry):
    assignment = entry.result['assignment']
    if entry.invalid:
        return 'INVALID_RESULT'
    return P.outcome_state(entry.mode, {'status': entry.result['status'], 'assignment': assignment,
                                        'optimal': entry.result.get('optimal')},
                           numeric_ok=numeric_ok(entry), valid=True)


def proof(entry):
    status = entry.result['status']
    has = bool(entry.result['assignment']) and not entry.invalid
    timed_out = bool(entry.result.get('timed_out'))
    exact = numeric_proof_applicable(entry.problem, entry.costs) if entry.mode == REPAIR else None
    if entry.mode == FRESH or not has:
        optimality = 'not_applicable'
    else:
        optimality = 'proven_exact' if entry.result.get('optimal') and exact else 'unconfirmed'
    return {'feasibility': 'validated' if has else ('proven_unsat' if status == 'UNSAT' else 'undetermined'),
            'optimality': optimality, 'search_complete': not timed_out and status != 'TIMEOUT',
            'numeric_exact': exact, 'timed_out': timed_out}


def _diagnosis_view(diagnosis):
    if diagnosis is None:
        return {'status': 'not_requested', 'job_id': None, 'proofs': [], 'evidence': []}
    return {k: diagnosis[k] for k in ('status', 'job_id', 'proofs', 'evidence')}


def _suggestions_view(suggestions):
    if suggestions is None:
        return {'status': 'not_requested', 'job_id': None, 'items': []}
    items = []
    for item in suggestions['items']:
        diff = item['diff']
        items.append({'proposal_id': item['proposal_id'], 'status': item['status'], 'verified': item['verified'],
                      'diff': {'unlock': diff['unlock'],
                               'open_room': [{'room_id': r, 'day': d, 'period': p} for r, d, p in diff['open_room']],
                               'open_availability': [{'teacher_id': x, 'day': d, 'period': p}
                                                     for x, d, p in diff['open_availability']]},
                      'description': P.describe_proposal({'unlock': diff['unlock'],
                                                          'open_room': [tuple(k) for k in diff['open_room']],
                                                          'open_availability': [tuple(k) for k in
                                                                                diff['open_availability']]}),
                      'impact': item['impact']})
    return {'status': suggestions['status'], 'job_id': suggestions['job_id'], 'items': items}


def result_view(workspace, mode):
    view = {'mode': mode, 'state': None, 'result_id': None, 'reference': None, 'stale_parts': [],
            'solver_status': None, 'proof': None, 'elapsed': None, 'schedule': None, 'quality': None,
            'improvement': None, 'previous_utility': None, 'changes': None, 'costs': None, 'formula_risk': False,
            'diagnosis': None, 'suggestions': None}
    if not workspace.ready:
        view['state'] = workspace.candidate['status']
        return view
    reference = workspace.run_error.get(mode)
    entry = workspace.results.get(mode)
    if reference:
        view.update(state='SYSTEM_ERROR', reference=reference)
        return view
    if entry is None:
        view['state'] = 'NOT_RUN'
        return view
    view['result_id'] = entry.result_id
    changed = stale_parts({'fingerprint': entry.parts}, workspace.parts(mode))
    if changed:
        view.update(state='STALE', stale_parts=changed)
        return view
    state = entry_state(entry)
    view.update(state=state, reference=entry.reference, solver_status=entry.result['status'], proof=proof(entry),
                elapsed=round(entry.elapsed, 3), costs=entry.costs)
    if state in ('UNSAT', 'TIMEOUT'):
        view['diagnosis'] = _diagnosis_view(entry.diagnosis)
        view['suggestions'] = _suggestions_view(entry.suggestions)
        return view
    if state == 'INVALID_RESULT':
        return view
    problem, assignment, previous = entry.problem, entry.result['assignment'], entry.previous
    if validate_schedule(problem, assignment):  # defence in depth: never display an invalid schedule
        view.update(state='INVALID_RESULT', proof=None)
        return view
    changes = entry.result.get('changes')
    changed_ids = {r['session_id'] for r in changes['rows'] if r['kind'] in ('changed', 'added')} if changes else set()
    locked = set(problem.locked_sessions)
    view['schedule'] = {'days': list(problem.days), 'periods_per_day': problem.periods_per_day,
                        'records': _records(problem, assignment, locked, changed_ids),
                        'previous_records': _records(problem, previous, locked) if previous else None}
    view['quality'] = P.quality(problem, score(problem, assignment))
    optimization = entry.result.get('optimization')
    if optimization:
        view['improvement'] = {'before': optimization['before']['total'], 'after': optimization['after']['total']}
    if mode == REPAIR and previous and not validate_schedule(problem, previous):
        view['previous_utility'] = score(problem, previous)['total']
    if changes:
        counts = P.change_counts(changes)
        view['changes'] = {'counts': counts, 'rows': [
            {'session_id': r['session_id'], 'kind': r['kind'], 'before': slot_dto(r['before']),
             'after': slot_dto(r['after']), 'day': r['day'], 'period': r['period'], 'room': r['room'],
             'cost': r['cost']} for r in changes['rows']]}
    view['formula_risk'] = P.has_formula_risk(problem, assignment)
    return view


def explain(workspace, mode, request):
    entry = current_entry(workspace, mode)
    problem = entry.problem
    if (request['session_id'] not in {s.session_id for s in problem.sessions} or request['day'] not in problem.days
            or request['room_id'] not in {r.room_id for r in problem.rooms}
            or not 1 <= request['start_period'] <= problem.periods_per_day):
        raise ApiError(422, 'edit_reference')
    reasons = explain_slot(problem, entry.result['assignment'], request['session_id'],
                           Slot(request['day'], request['start_period'], request['room_id']))
    return {'allowed': not reasons, 'reasons': reasons}


def export(workspace, mode, name, confirm_formula=False):
    if name not in EXPORTS:
        raise ApiError(404, 'not_found')
    entry = current_entry(workspace, mode)
    problem, assignment = entry.problem, entry.result['assignment']
    if validate_schedule(problem, assignment):
        raise ApiError(409, 'result_not_current')
    state = entry_state(entry)
    if state not in ('FEASIBLE_LOCAL', 'FEASIBLE_OPTIMAL', 'FEASIBLE_INCUMBENT'):
        raise ApiError(409, 'result_not_current')
    changes = entry.result.get('changes')
    if name == 'schedule_safe.csv':
        records = P.schedule_records(problem, assignment, set(problem.locked_sessions))
        content = P.spreadsheet_csv(P.day_list(problem, records))
    elif name == 'schedule.csv':
        if P.has_formula_risk(problem, assignment) and not confirm_formula:
            raise ApiError(409, 'formula_confirm')
        content = export_csv(problem, assignment)
    elif name == 'changes.csv':
        if not changes:
            raise ApiError(404, 'not_found')
        content = P.spreadsheet_csv(P.change_rows(changes))
    else:
        quality = P.quality(problem, score(problem, assignment))
        content = P.user_report(task=t(TASK_LABELS[mode]), source=t(SOURCE_LABELS[workspace.source]), state=state,
                                quality_values=quality, counts=P.change_counts(changes), elapsed=entry.elapsed,
                                sessions=len(assignment))
    filename, media = EXPORTS[name]
    return content, filename, media
