
from data_paths import DATA_ROOT
import argparse
import csv
import sys
from pathlib import Path

from .core import InputError, export_csv, import_csv, load_directory, score, solve, validate_schedule
from .repair import repair_schedule


def main():
    parser = argparse.ArgumentParser(description='Xếp thời khóa biểu tuần bằng CSP')
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('solve', 'benchmark', 'repair'):
        p = sub.add_parser(command)
        p.add_argument('--data', default=str(DATA_ROOT / '03-application-data/demo'))
        p.add_argument('--time-limit', type=float)
        if command == 'repair':
            p.add_argument('--previous', required=True, help='CSV lịch cũ')
            p.add_argument('--output', required=True, help='CSV lịch sau sửa')
            p.add_argument('--changes', help='CSV bảng thay đổi')
        elif command == 'solve':
            p.add_argument('--solver', choices=('baseline', 'enhanced'), default='enhanced')
            p.add_argument('--output', help='Đường dẫn CSV kết quả')
        else:
            p.add_argument('--output', help='Đường dẫn CSV số liệu')
    args = parser.parse_args()
    try:
        problem = load_directory(args.data)
        if problem.formulation == 'ud2':
            sys.setrecursionlimit(max(sys.getrecursionlimit(), len(problem.sessions) + 256))
        if problem.formulation == 'ud2' and args.command == 'repair':
            raise InputError('CB-CTT/UD2 hiện hỗ trợ xếp lịch mới; sửa lịch dùng chế độ CSV.')
        if args.command == 'repair':
            previous = import_csv(Path(args.previous).read_text(encoding='utf-8-sig'))
            result = repair_schedule(problem, previous, args.time_limit)
            print({key: result[key] for key in ('status', 'optimal', 'timed_out', 'objective',
                                               'elapsed_seconds', 'first_solution_seconds', 'optimization_seconds')})
            if result['assignment'] is not None:
                Path(args.output).write_text(export_csv(problem, result['assignment']), encoding='utf-8')
                if args.changes:
                    with Path(args.changes).open('w', encoding='utf-8', newline='') as stream:
                        fields = ('session_id', 'kind', 'before_day', 'before_period', 'before_room',
                                  'after_day', 'after_period', 'after_room', 'cost')
                        writer = csv.DictWriter(stream, fieldnames=fields)
                        writer.writeheader()
                        for change in result['changes']['rows']:
                            row = {key: change[key] for key in ('session_id', 'kind', 'cost')}
                            for prefix in ('before', 'after'):
                                slot = change[prefix]
                                row.update({f'{prefix}_{key}': getattr(slot, attr) if slot else ''
                                            for key, attr in (('day', 'day'), ('period', 'period'), ('room', 'room_id'))})
                            writer.writerow(row)
            return {'FEASIBLE': 0, 'UNSAT': 3, 'TIMEOUT': 4}[result['status']]
        solvers = (args.solver,) if args.command == 'solve' else ('baseline', 'enhanced')
        rows = []
        exit_status = 0
        for solver in solvers:
            result = solve(problem, solver, args.time_limit)
            if args.command == 'solve':
                exit_status = {'FEASIBLE': 0, 'UNSAT': 3, 'TIMEOUT': 4}[result['status']]
            errors = validate_schedule(problem, result['assignment']) if result['assignment'] else []
            if problem.formulation == 'ud2' and result['assignment']:
                from .cbctt import independent_check
                independent_check(problem, result['assignment'])
            row = {'solver': solver, 'status': result['status'], 'elapsed_seconds': round(result['elapsed_seconds'], 6),
                   'nodes': result['nodes'], 'backtracks': result['backtracks'], 'pruned': result['pruned'],
                   'hard_violations': len(errors) if result['assignment'] else '',
                   'score': score(problem, result['assignment'])['total'] if result['assignment'] else ''}
            rows.append(row)
            print(row)
            if args.command == 'solve' and result['assignment']:
                content = export_csv(problem, result['assignment'])
                if problem.formulation == 'ud2':
                    from .cbctt import export_sol
                    if args.output and Path(args.output).suffix.lower() == '.sol':
                        content = export_sol(problem, result['assignment'])
                if args.output:
                    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
                    Path(args.output).write_text(content, encoding='utf-8')
                else:
                    print(content, end='')
        if args.command == 'benchmark' and args.output:
            with Path(args.output).open('w', encoding='utf-8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
    except (InputError, ValueError, OSError, UnicodeError) as exc:
        print(f'Lỗi dữ liệu: {exc}', file=sys.stderr)
        return 2
    return exit_status


if __name__ == '__main__':
    raise SystemExit(main())
