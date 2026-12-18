"""One benchmark run in an isolated interpreter (both implementations define ``timetable_ai``).

Usage: python lns_vs_old_worker.py --impl old|lns|exact --code DIR --data PATH --seed N --time T [--options JSON]

``--code`` is the directory holding the ``timetable_ai`` package of that implementation.
Prints one JSON object; schedules are lists of [session_id, day, start_period, room_id].
Scoring and validation are done by the parent with the current core, never here.
"""
import argparse
import json
import sys
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--impl', choices=('old', 'lns', 'exact'), required=True)
    parser.add_argument('--code', required=True)
    parser.add_argument('--data', required=True)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--time', type=float, default=5.0)
    parser.add_argument('--options', default='{}')
    parser.add_argument('--pool', type=int, default=10)
    args = parser.parse_args()
    sys.path.insert(0, args.code)
    from timetable_ai.core import load_directory

    problem = load_directory(args.data)
    started = time.perf_counter()
    out = {'impl': args.impl, 'seed': args.seed}
    if args.impl == 'old':
        # The retired pipeline of the web app: enhanced backtracking (MRV + degree + forward
        # checking) followed by first-improvement local search (moves, then swaps).
        from timetable_ai.core import improve_schedule, solve
        result = solve(problem, 'enhanced', args.time)
        first = time.perf_counter() - started
        assignment = result['assignment']
        if assignment:
            assignment = improve_schedule(problem, assignment, time_limit=args.time)['assignment']
        out.update(status=result['status'], first=first if assignment else None,
                   schedules=[[[sid, s.day, s.period, s.room_id] for sid, s in sorted(assignment.items())]]
                   if assignment else [], iterations=None)
    elif args.impl == 'lns':
        from timetable_ai.lns import Constraints, SolveOptions, solve
        cons = Constraints.from_dict(json.loads(args.options), problem)
        result = solve(problem, cons, SolveOptions(time_limit=args.time, seed=args.seed, pool_size=args.pool,
                                                   explain=False))
        out.update(status=result['status'], first=result['stats']['time_to_first'],
                   schedules=[[[sid, s.day, s.period, s.room_id] for sid, s in sorted(sch['assignment'].items())]
                              for sch in result['schedules']],
                   iterations=result['stats']['iterations'], restarts=result['stats']['restarts'],
                   costs=[sch['cost'] for sch in result['schedules']])
    else:
        from timetable_ai.lns import Constraints, Instance, exact_solve
        from timetable_ai.lns.exact import search_space
        cons = Constraints.from_dict(json.loads(args.options), problem)
        inst = Instance(problem, cons)
        if search_space(inst) > 1e9:
            out.update(status='SKIPPED', schedules=[], complete=False)
        else:
            result = exact_solve(inst, k=1, time_limit=args.time)
            out.update(status=result['status'], complete=result['complete'], nodes=result['nodes'],
                       optimum=result['schedules'][0][0] if result['schedules'] else None, schedules=[])
    out['elapsed'] = time.perf_counter() - started
    print(json.dumps(out))


if __name__ == '__main__':
    main()
