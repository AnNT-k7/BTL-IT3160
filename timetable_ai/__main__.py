from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .constraints import score, validate_schedule
from .io import export_csv, load_directory
from .models import InputError
from .solver import improve_schedule, solve


def main() -> int:
    """CLI entry point for solving weekly timetable CSP instances."""
    parser = argparse.ArgumentParser(description='Xếp thời khóa biểu tuần bằng CSP')
    parser.add_argument('--data', default='data', help='Thư mục chứa dữ liệu CSV/JSON')
    parser.add_argument('--solver', choices=('baseline', 'enhanced'), default='enhanced')
    parser.add_argument('--time-limit', type=float, default=None, help='Giới hạn thời gian tìm lịch (giây)')
    parser.add_argument('--optimize', action=argparse.BooleanOptionalAction, default=True,
                        help='Chạy tìm kiếm cục bộ cải thiện điểm phạt sau khi tìm lịch')
    parser.add_argument('--opt-time-limit', type=float, default=2.0, help='Giới hạn thời gian tối ưu cục bộ (giây)')
    parser.add_argument('--output', help='Đường dẫn CSV kết quả')
    args = parser.parse_args()

    try:
        problem = load_directory(args.data)
        result = solve(problem, args.solver, args.time_limit)
        exit_status = {'FEASIBLE': 0, 'UNSAT': 3, 'TIMEOUT': 4}[result['status']]
        assignment = result['assignment']
        summary = {
            'solver': args.solver,
            'status': result['status'],
            'elapsed_seconds': round(result['elapsed_seconds'], 6),
            'nodes': result['nodes'],
            'backtracks': result['backtracks'],
            'pruned': result['pruned'],
            'hard_violations': len(validate_schedule(problem, assignment)) if assignment else '',
            'score': result['score']['total'] if assignment else '',
        }
        if assignment and args.optimize:
            improved = improve_schedule(problem, assignment, time_limit=args.opt_time_limit)
            assignment = improved['assignment']
            summary['initial_score'] = improved['before']['total']
            summary['score'] = score(problem, assignment)['total']
            summary['optimization_moves'] = improved['moves']
            summary['hard_violations'] = len(validate_schedule(problem, assignment))

        print(summary)
        if assignment:
            content = export_csv(problem, assignment)
            if args.output:
                Path(args.output).write_text(content, encoding='utf-8')
            else:
                print(content, end='')
    except (InputError, ValueError) as exc:
        print(f'Lỗi dữ liệu: {exc}', file=sys.stderr)
        return 2
    return exit_status


if __name__ == '__main__':
    raise SystemExit(main())
