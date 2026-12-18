"""Command line: ``python -m timetable_ai solve|benchmark``.

    solve      LNS on one dataset; prints the status and the best schedule (or writes it).
    benchmark  several seeds on one dataset; one CSV row per seed.

Exit codes: 0 feasible, 2 input error, 3 proven infeasible, 4 no schedule within the budget.
"""
from data_paths import DATA_ROOT
import argparse
import csv
import json
import sys
from pathlib import Path

from .core import InputError, export_csv, load_directory, validate_schedule
from .lns import SolveOptions
from .pipeline import prepare, solve
from .presenter import table_rows

EXIT = {'FEASIBLE': 0, 'UNSAT': 3, 'TIMEOUT': 4, 'CANCELLED': 4}


def _constraints(args):
    if not args.constraints:
        return {}
    text = Path(args.constraints).read_text(encoding='utf-8') if not args.constraints.lstrip().startswith('{') \
        else args.constraints
    return json.loads(text)


def main():
    parser = argparse.ArgumentParser(description='Xếp thời khóa biểu bằng tìm kiếm lân cận lớn (LNS)')
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('solve', 'benchmark'):
        p = sub.add_parser(command)
        p.add_argument('--data', default=str(DATA_ROOT / '08-cbctt-2026/instances/comp/comp01.ectt'))
        p.add_argument('--time-limit', type=float, default=None, help='giây (mặc định: time_limit_seconds của bộ)')
        p.add_argument('--iterations', type=int, help='giới hạn số vòng LNS (tái lập độc lập với tốc độ máy)')
        p.add_argument('--constraints', help='JSON (chuỗi hoặc đường dẫn) các ràng buộc tùy chọn')
        p.add_argument('--schedules', type=int, default=5, help='số lịch khác nhau cần giữ')
        if command == 'solve':
            p.add_argument('--seed', type=int, default=0)
            p.add_argument('--output', help='CSV (hoặc .sol với CB-CTT) của lịch tốt nhất')
            p.add_argument('--all-output', help='thư mục ghi mọi lịch: lich_1.csv, lich_2.csv, ...')
            p.add_argument('--table', help='CSV dễ đọc của lịch tốt nhất (mã/tên học phần, mã lớp, thứ, tiết, phòng, ...)')
        else:
            p.add_argument('--seeds', type=int, default=3)
            p.add_argument('--output', help='CSV số liệu')
    args = parser.parse_args()
    try:
        problem = load_directory(args.data)
        catalog, constraints = prepare(problem, _constraints(args))
        limit = float(problem.time_limit_seconds) if args.time_limit is None else args.time_limit
        seeds = [args.seed] if args.command == 'solve' else list(range(args.seeds))
        rows, exit_status = [], 0
        for seed in seeds:
            result = solve(problem, constraints, SolveOptions(time_limit=limit, max_iterations=args.iterations,
                                                              seed=seed, pool_size=args.schedules), catalog=catalog)
            for item in result['schedules']:
                if validate_schedule(problem, item['assignment']):
                    raise RuntimeError('lịch trả về vi phạm ràng buộc cứng')
            stats = result['stats']
            row = {'seed': seed, 'status': result['status'], 'schedules': len(result['schedules']),
                   'best_cost': result['schedules'][0]['cost'] if result['schedules'] else '',
                   'iterations': stats.get('iterations'), 'restarts': stats.get('restarts'),
                   'time_to_first': stats.get('time_to_first'),
                   'elapsed_seconds': round(result['elapsed_seconds'], 4)}
            rows.append(row)
            print(row, file=sys.stderr if args.command == 'solve' and not args.output else sys.stdout)
            if args.command == 'benchmark':
                continue
            exit_status = EXIT.get(result['status'], 4)
            for finding in result['findings']:
                print(f"[{finding['kind']}] {finding['message']}", file=sys.stderr)
            if not result['schedules']:
                continue
            best = result['schedules'][0]['assignment']
            content = export_csv(problem, best)
            if problem.formulation == 'ud2':
                from .cbctt import export_sol, independent_check
                independent_check(problem, best)
                if args.output and Path(args.output).suffix.lower() == '.sol':
                    content = export_sol(problem, best)
            if args.table:
                Path(args.table).parent.mkdir(parents=True, exist_ok=True)
                with Path(args.table).open('w', encoding='utf-8-sig', newline='') as stream:
                    csv.writer(stream).writerows(table_rows(result['schedules'][0]['view']))
            if args.output:
                Path(args.output).parent.mkdir(parents=True, exist_ok=True)
                Path(args.output).write_text(content, encoding='utf-8')
            else:
                print(content, end='')
            if args.all_output:
                folder = Path(args.all_output)
                folder.mkdir(parents=True, exist_ok=True)
                for rank, item in enumerate(result['schedules'], 1):
                    (folder / f'lich_{rank}.csv').write_text(export_csv(problem, item['assignment']), encoding='utf-8')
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
