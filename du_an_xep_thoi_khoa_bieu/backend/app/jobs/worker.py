"""Child-process entry point for CPU jobs (spawn-safe, importable, no web imports).

The child receives an independent picklable snapshot, runs exactly the engine calls
the legacy app made, converts the outcome to plain data (no Problem objects, no
trace, no counters) and sends one pickled message through a one-way Pipe.

A watchdog thread waits on the parent process sentinel and exits the child
immediately when the parent dies, so an abruptly killed server leaves no orphan
CPU worker (daemon=True alone does not cover hard termination on Windows).
"""
import multiprocessing
import os
import pickle
import threading
import time
from multiprocessing.connection import wait

MAX_PAYLOAD = 8 * 1024 * 1024


def _watch_parent():
    parent = multiprocessing.parent_process()
    if parent is None:
        return

    def watch():
        wait([parent.sentinel])
        os._exit(70)

    threading.Thread(target=watch, name='parent-watchdog', daemon=True).start()


def slot_tuple(slot):
    return None if slot is None else (slot.day, slot.period, slot.room_id)


def plain_assignment(assignment):
    if assignment is None:
        return None
    return {sid: slot_tuple(slot) for sid, slot in assignment.items()}


def plain_changes(changes):
    if not changes:
        return None
    rows = [{'session_id': r['session_id'], 'kind': r['kind'], 'before': slot_tuple(r['before']),
             'after': slot_tuple(r['after']), 'day': r['day'], 'period': r['period'], 'room': r['room'],
             'cost': r['cost']} for r in changes['rows']]
    return {'changed_sessions': changes['changed_sessions'], 'change_cost': changes['change_cost'], 'rows': rows}


def run_solve(payload):
    from timetable_ai.core import improve_schedule, solve
    problem = payload['problem']
    started = time.perf_counter()
    result = solve(problem, 'enhanced', payload['limit'])
    optimization = None
    if payload['optimize'] and result['assignment']:
        optimization = improve_schedule(problem, result['assignment'], time_limit=payload['extra'])
        result['assignment'] = optimization['assignment']
        result['score'] = optimization['after']
    if problem.formulation == 'ud2' and result['assignment']:
        from timetable_ai.cbctt import independent_check
        independent_check(problem, result['assignment'])
    return {'status': result['status'], 'assignment': plain_assignment(result['assignment']),
            'score': result.get('score'), 'timed_out': result['status'] == 'TIMEOUT',
            'optimization': None if optimization is None else {
                'before': optimization['before'], 'after': optimization['after'], 'moves': optimization['moves']},
            'elapsed': time.perf_counter() - started}


def run_repair(payload):
    from timetable_ai.repair import repair_schedule
    started = time.perf_counter()
    result = repair_schedule(payload['problem'], payload['previous'], payload['limit'], payload['costs'])
    return {'status': result['status'], 'assignment': plain_assignment(result['assignment']),
            'optimal': bool(result['optimal']), 'timed_out': bool(result['timed_out']),
            'objective': None if result['objective'] is None else list(result['objective']),
            'changes': plain_changes(result['changes']), 'score': result['score'],
            'elapsed': time.perf_counter() - started}


def run_suggest(payload):
    from timetable_ai.diagnostics import suggest_adjustments
    from ..domain.state import describe_adjustment, numeric_proof_applicable
    problem = payload['problem']
    context = {'previous': payload['previous'], 'costs': payload['costs']} if payload['previous'] else {}
    found = suggest_adjustments(problem, payload['allowed'], payload['max_trials'], payload['time_limit'], **context)
    proposals = []
    for proposal in found:
        diff = describe_adjustment(problem, proposal['problem'])
        impact = None
        if proposal['status'] == 'FEASIBLE' and proposal.get('changes'):
            impact = {'changed': proposal['changes']['changed_sessions'], 'cost': proposal['changes']['change_cost'],
                      'optimal': bool(proposal.get('optimal')) and numeric_proof_applicable(
                          proposal['problem'], payload['costs'])}
        proposals.append({'status': proposal['status'], 'verified': bool(proposal['verified']),
                          'diff': {'unlock': list(diff['unlock']),
                                   'open_room': [list(k) for k in diff['open_room']],
                                   'open_availability': [list(k) for k in diff['open_availability']]},
                          'impact': impact})
    return {'proposals': proposals}


def run_diagnose(payload):
    from timetable_ai.diagnostics import diagnose
    from ..domain.presenters import plain_message
    messages = diagnose(payload['problem'], payload['previous'])
    return {'messages': [plain_message(m) for m in messages]}


RUNNERS = {'solve': run_solve, 'repair': run_repair, 'suggest': run_suggest, 'diagnose': run_diagnose}


def child_main(conn, kind, payload):
    _watch_parent()
    try:
        message = ('ok', RUNNERS[kind](payload))
    except BaseException as exc:  # noqa: BLE001 - only the type name crosses the boundary
        message = ('error', type(exc).__name__)
    try:
        blob = pickle.dumps(message, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception as exc:  # noqa: BLE001
        blob = pickle.dumps(('error', type(exc).__name__))
    if len(blob) > MAX_PAYLOAD:
        blob = pickle.dumps(('error', 'PayloadTooLarge'))
    try:
        conn.send_bytes(blob)
    finally:
        conn.close()


def sleep_job(conn, kind, payload):  # test helper: an importable long-running job
    _watch_parent()
    time.sleep(payload.get('seconds', 60))
    conn.send_bytes(pickle.dumps(('ok', {'slept': True})))
    conn.close()


def spin_job(conn, kind, payload):  # test helper: CPU busy loop until killed
    _watch_parent()
    end = time.time() + payload.get('seconds', 60)
    while time.time() < end:
        pass
    conn.send_bytes(pickle.dumps(('ok', {'spun': True})))
    conn.close()
