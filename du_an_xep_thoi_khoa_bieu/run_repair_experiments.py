"""Paired, failure-inclusive experiments against a saved source snapshot."""

from data_paths import DATA_ROOT
import argparse
import csv
import hashlib
import importlib
import itertools
import json
import math
import platform
import random
import subprocess
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

from timetable_ai.core import Problem, Room, Session, Slot

ROOT = Path(__file__).resolve().parent
CONFIGS = {'baseline': {'use_mrv': False, 'use_degree': False, 'use_forward_checking': False},
           'mrv': {'use_mrv': True, 'use_degree': False, 'use_forward_checking': False},
           'mrv_degree': {'use_mrv': True, 'use_degree': True, 'use_forward_checking': False},
           'enhanced': {}}


def instance(count, seed, difficulty='open', room_count=2, overlap='high'):
    """Plant feasible interacting schedules with variable rooms and group overlap."""
    rng = random.Random(seed)
    days, periods = ['T2', 'T3', 'T4', 'T5'], 6
    sessions, previous = [], {}
    rooms = [Room(f'R{i+1}', 25 if i == 0 else 40, 'normal') for i in range(room_count)]
    for i in range(count):
        duration = 2 if difficulty == 'tight' and (i // 2) % 3 == 0 else 1
        sid, teacher = f'S{i:02}', f'T{i % 3}'
        group = f'G{i % (2 if overlap == "high" else 4)}'
        session = Session(sid, f'HP{i % 4}', teacher, group, 20 + i % 2 * 5, duration, 'normal')
        placed = False
        for day, period, room in itertools.product(days, range(1, periods - duration + 2), rooms):
            occupied = set(range(period, period + duration))
            if any(day == previous[other.session_id].day
                   and occupied & set(range(previous[other.session_id].period, previous[other.session_id].period + other.duration))
                   and (room.room_id == previous[other.session_id].room_id
                        or teacher == other.teacher_id or group == other.group_id) for other in sessions):
                continue
            previous[sid] = Slot(day, period, room.room_id)
            placed = True
            break
        if not placed:
            raise ValueError('Planted horizon exhausted')
        sessions.append(session)
    availability = {(f'T{i}', day, p): difficulty == 'open' or rng.random() < .15
                    for i in range(3) for day in days for p in range(1, periods + 1)}
    for session in sessions:
        slot = previous[session.session_id]
        for p in range(slot.period, slot.period + session.duration):
            availability[(session.teacher_id, slot.day, p)] = True
    preferences = {key: rng.randrange(4) for key in availability}
    problem = Problem(sessions, rooms, days, periods,
                      availability, preferences,
                      {'late_periods': 1, 'student_gaps': 1, 'preference_penalty': 1}, 1)
    return problem, previous


def scenario_set(base, initial):
    def incident(amount, families):
        blocked, availability = set(), dict(base.availability)
        for session in base.sessions[:amount]:
            pos = initial[session.session_id]
            if 'room' in families:
                blocked.update((pos.room_id, pos.day, p) for p in range(pos.period, pos.period + session.duration))
            if 'teacher' in families:
                availability[(session.teacher_id, pos.day, pos.period)] = False
        chosen = {s.session_id for s in base.sessions[:amount]}
        sessions = [replace(s, size=35) if 'size' in families and s.session_id in chosen else s for s in base.sessions]
        return replace(base, sessions=sessions, availability=availability, room_unavailability=blocked)
    room = incident(1, ('room',))
    return {'unchanged': base, 'room': room, 'teacher': incident(1, ('teacher',)),
            'size': incident(1, ('size',)), 'combined': incident(1, ('room', 'teacher', 'size')),
            'combined_2': incident(2, ('room', 'teacher', 'size')),
            'combined_3': incident(3, ('room', 'teacher', 'size')),
            'locked_unsat': replace(room, locked_sessions={'S00': initial['S00']}), 'zero_budget': base}


def serializable(problem, previous):
    result = asdict(problem)
    for key in ('availability', 'preferences'):
        result[key] = [list(k) + [v] for k, v in sorted(getattr(problem, key).items())]
    result['room_unavailability'] = sorted(problem.room_unavailability)
    result['late_periods'] = sorted(problem.late_periods) if problem.late_periods is not None else None
    result['previous'] = {sid: asdict(slot) for sid, slot in sorted(previous.items())}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--time-limit', type=float, default=.1)
    parser.add_argument('--repeats', type=int, default=2)
    parser.add_argument('--output', type=Path, default=(DATA_ROOT / '05-results/application') / 'repair_audit')
    args = parser.parse_args()
    if not math.isfinite(args.time_limit) or args.time_limit < 0 or args.repeats < 1:
        parser.error('time-limit must be finite/nonnegative; repeats must be positive')
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error('output must be empty; preserve earlier measurements with a new directory')
    output.mkdir(parents=True, exist_ok=True)
    snapshot = output / 'source_snapshot'
    package = snapshot / 'timetable_ai'
    package.mkdir(parents=True)
    sources = {}
    for source in [Path(__file__), ROOT / 'analyze_repair_experiments.py', *sorted((ROOT / 'timetable_ai').iterdir())]:
        if source.is_file() and source.suffix == '.py':
            content = source.read_bytes()
            relative = source.relative_to(ROOT)
            target = snapshot / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            sources[str(relative)] = hashlib.sha256(content).hexdigest()
    (snapshot / '__init__.py').write_text('', encoding='utf-8')
    sys.path.insert(0, str(output))
    core = importlib.import_module('source_snapshot.timetable_ai.core')
    repair = importlib.import_module('source_snapshot.timetable_ai.repair')
    global Problem, Room, Session, Slot
    Problem, Room, Session, Slot = core.Problem, core.Room, core.Session, core.Slot
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    environment = {'revision': revision, 'source_sha256': sources, 'python': sys.version,
                   'platform': platform.platform(), 'time_limit': args.time_limit, 'repeats': args.repeats,
                   'seeds': [3161, 3162, 3163], 'counts': [6, 12, 18], 'difficulties': ['open', 'tight'],
                   'room_counts': [1, 2, 3], 'overlaps': ['low', 'high'],
                   'scenarios': ['unchanged', 'room', 'teacher', 'size', 'combined', 'combined_2', 'combined_3', 'locked_unsat', 'zero_budget'],
                   'algorithms': [*CONFIGS, 'enhanced_local', 'repair'],
                   'configs': CONFIGS, 'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                   'command': sys.argv, 'note': 'Simulated planted connected inputs; exact source and all scenario inputs saved. '
                   'Fresh solvers stop at first solution; repair optimizes until proof/deadline. '
                   'enhanced_local receives remaining total budget; its before/after are paired.'}
    (output / 'environment.json').write_text(json.dumps(environment, indent=2), encoding='utf-8')
    rows = []
    for count in environment['counts']:
        for difficulty, room_count, overlap in itertools.product(environment['difficulties'], environment['room_counts'], environment['overlaps']):
            for seed in environment['seeds']:
                base, initial = instance(count, seed, difficulty, room_count, overlap)
                if core.validate_schedule(base, initial):
                    raise RuntimeError('Invalid planted timetable')
                scenarios = scenario_set(base, initial)
                for name, problem in scenarios.items():
                    key = f'{count}_{difficulty}_r{room_count}_{overlap}_{seed}_{name}'
                    payload = json.dumps(serializable(problem, initial), sort_keys=True, indent=2)
                    (output / f'{key}_input.json').write_text(payload, encoding='utf-8')
                    input_hash = hashlib.sha256(payload.encode()).hexdigest()
                    budget = 0 if name == 'zero_budget' else args.time_limit
                    for repeat in range(args.repeats):
                        algorithms = [*CONFIGS, 'repair']
                        algorithms = algorithms[repeat % len(algorithms):] + algorithms[:repeat % len(algorithms)]
                        for algorithm in algorithms:
                            start = time.perf_counter()
                            try:
                                result = (repair.repair_schedule(problem, initial, budget) if algorithm == 'repair'
                                          else core.solve(problem, time_limit=budget, **CONFIGS[algorithm]))
                                error = ''
                            except Exception as exc:
                                result = {'status': 'ERROR', 'assignment': None, 'elapsed_seconds': time.perf_counter() - start}
                                error = f'{type(exc).__name__}: {exc}'

                            def record(label, result, optimization=0, before_score='', before_changed=''):
                                assignment = result['assignment']
                                violations = core.validate_schedule(problem, assignment) if assignment is not None else None
                                changes = repair.change_summary(initial, assignment) if assignment is not None else None
                                artifact = f'{key}_{repeat}_{label}.csv'
                                if assignment is not None:
                                    (output / artifact).write_text(core.export_csv(problem, assignment), encoding='utf-8')
                                rows.append({'sessions': count, 'difficulty': difficulty, 'seed': seed, 'repeat': repeat,
                                             'scenario': name, 'room_count': room_count, 'overlap': overlap,
                                             'incident_count': 3 if name == 'combined_3' else 2 if name == 'combined_2' else 0 if name in ('unchanged', 'zero_budget') else 1,
                                             'input_file': f'{key}_input.json', 'input_sha256': input_hash, 'algorithm': label, 'budget': budget,
                                             'status': result['status'], 'error': error, 'optimal': result.get('optimal', False),
                                             'timed_out': result.get('timed_out', result['status'] == 'TIMEOUT'),
                                             'elapsed_seconds': result['elapsed_seconds'],
                                             'first_solution_seconds': result.get('first_solution_seconds', result['elapsed_seconds'] if assignment is not None else ''),
                                             'optimization_seconds': optimization if label == 'enhanced_local' else result.get('optimization_seconds', 0),
                                             'changed_sessions': changes['changed_sessions'] if changes else '',
                                             'change_cost': changes['change_cost'] if changes else '',
                                             'score': core.score(problem, assignment)['total'] if assignment is not None else '',
                                             'score_before_local': before_score, 'changed_before_local': before_changed,
                                             'hard_violations': len(violations) if violations is not None else '',
                                             'value_attempts': result.get('value_attempts', ''),
                                             'schedule': artifact if assignment is not None else ''})
                            record(algorithm, result)
                            if algorithm == 'enhanced':
                                local = dict(result)
                                local_start = time.perf_counter()
                                before_score = before_changed = ''
                                if result['assignment'] is not None:
                                    before_score = core.score(problem, result['assignment'])['total']
                                    before_changed = repair.change_summary(initial, result['assignment'])['changed_sessions']
                                    try:
                                        improved = core.improve_schedule(problem, result['assignment'],
                                                                         max(0, budget - result['elapsed_seconds']))
                                        local['assignment'] = improved['assignment']
                                    except Exception as exc:
                                        local.update(status='ERROR', assignment=None)
                                        error = f'{type(exc).__name__}: {exc}'
                                optimization = time.perf_counter() - local_start
                                local['elapsed_seconds'] = result['elapsed_seconds'] + optimization
                                local['first_solution_seconds'] = result['elapsed_seconds'] if result['assignment'] is not None else ''
                                record('enhanced_local', local, optimization, before_score, before_changed)
    with (output / 'measurements.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    environment['live_sources_changed_during_run'] = [name for name, digest in sources.items()
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest]
    environment['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    (output / 'environment.json').write_text(json.dumps(environment, indent=2), encoding='utf-8')
    print(f'Wrote {len(rows)} measurements to {output}; failures retained; sources snapshotted')


if __name__ == '__main__':
    main()
