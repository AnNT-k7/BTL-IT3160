"""Child-process entry point for solver jobs (spawn-safe, importable, no web imports).

The child receives a picklable snapshot (problem, constraints, options), runs the
encode -> LNS -> decode pipeline (``timetable_ai.pipeline``) and sends one pickled message
of plain data through a one-way Pipe. Only original text crosses the boundary: schedule
rows come from ``ScheduleView`` and findings are already rendered with original names. A watchdog
thread exits the child when the parent dies, so a killed server leaves no orphan worker.
Cancelling a job terminates this process; the UI thread is never involved.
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


def run_lns(payload):
    from timetable_ai.lns import SolveOptions
    from timetable_ai.pipeline import solve
    from timetable_ai.presenter import view_dict
    started = time.perf_counter()
    result = solve(payload['problem'], payload['constraints'], SolveOptions(**payload['options']))
    schedules = [{'rank': item['rank'], 'cost': item['cost'], 'parts': item['parts'], 'stats': item['stats'],
                  'sections': item['sections'], 'view': view_dict(item['view']),
                  'assignment': {sid: (s.day, s.period, s.room_id) for sid, s in item['assignment'].items()}}
                 for item in result['schedules']]
    stats = result['stats']
    return {'status': result['status'], 'schedules': schedules, 'findings': result['findings'],
            'stats': {key: stats.get(key) for key in ('iterations', 'restarts', 'improvements', 'time_to_first',
                                                      'runs', 'destroy_weights', 'repair_weights', 'destroy_uses',
                                                      'repair_uses', 'min_distance', 'pool_offered',
                                                      'pool_rejected_similar', 'exact', 'trace')},
            'elapsed': time.perf_counter() - started}


RUNNERS = {'solve': run_lns}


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
