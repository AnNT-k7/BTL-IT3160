"""Benchmark: retired backtracking + local search ("old") vs the LNS core, on the application
datasets and the generated suite-v1 (families room/time/linked/boundary/unsat_cut).

    python benchmarks/lns_vs_old.py --out results/lns_vs_old --time 5 --seeds 3 --workers 4

The old implementation is extracted with ``git archive`` from commit OLD_COMMIT of the
BTL-IT3160 repository (last commit before LNS); the LNS is the current working tree.
Each run is a separate process. Every returned schedule is re-validated and scored by the
*current* ``core.validate_schedule``/``core.score`` (dataset objective: late periods,
student gaps, teacher preferences) so both implementations are judged identically.
Scenario ``options`` runs LNS only, with user options the old solver cannot express.
"""
import argparse
import csv
import json
import statistics
import subprocess
import sys
import tarfile
import tempfile
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]            # folder holding python-comparison and data-collected
REPO = ROOT if (ROOT / 'du_an_xep_thoi_khoa_bieu').is_dir() else ROOT / 'BTL-IT3160'
APP = REPO / 'du_an_xep_thoi_khoa_bieu'
DATA = ROOT / 'data-collected'
OLD_COMMIT = '80c8981'
WORKER = Path(__file__).with_name('lns_vs_old_worker.py')
FAMILIES = ('room', 'time', 'linked', 'boundary', 'unsat_cut')
APP_SETS = ('backtracking', 'small', 'demo', 'tight_demo', 'large', 'unsat')
OPTIONS = {'w_days': 2.0, 'w_room_changes': 1.0, 'max_gaps_per_day': 2}

sys.path.insert(0, str(APP))
from timetable_ai.core import Slot, load_directory, score, validate_schedule  # noqa: E402
from timetable_ai.lns import Constraints, evaluate, violations  # noqa: E402


def instances():
    out = [(f'app/{name}', DATA / '03-application-data' / name) for name in APP_SETS]
    suite = DATA / '02-generated-harder-data' / 'suite-v1'
    for case in sorted(p.name for p in suite.iterdir() if p.is_dir()):
        if case.rsplit('_s', 1)[0].rsplit('_L', 1)[0] in FAMILIES:
            out.append((f'suite/{case}', suite / case / 'input'))
    return out


def extract_old(target):
    target.mkdir(parents=True, exist_ok=True)
    blob = subprocess.run(['git', '-C', str(REPO), 'archive', OLD_COMMIT, 'du_an_xep_thoi_khoa_bieu/timetable_ai'],
                          capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(blob)) as archive:
        archive.extractall(target, filter='data')
    return target / 'du_an_xep_thoi_khoa_bieu'


def call(args):
    proc = subprocess.run([sys.executable, str(WORKER), *args], capture_output=True, text=True, timeout=600,
                          encoding='utf-8')
    if proc.returncode != 0:
        return {'status': 'CRASH', 'error': proc.stderr[-400:], 'schedules': []}
    return json.loads(proc.stdout.strip().splitlines()[-1])


def judge(name, path, scenario, run):
    problem = load_directory(path)
    cons = Constraints.from_dict(OPTIONS if scenario == 'options' else {}, problem)
    costs, invalid = [], 0
    for rows in run.get('schedules', []):
        assignment = {sid: Slot(day, period, room) for sid, day, period, room in rows}
        if validate_schedule(problem, assignment) or violations(problem, cons, assignment):
            invalid += 1
            continue
        costs.append(evaluate(problem, cons, assignment)['total'] if scenario == 'options'
                     else score(problem, assignment)['total'])
    return {'instance': name, 'scenario': scenario, 'impl': run['impl'] if 'impl' in run else '?',
            'seed': run.get('seed'), 'status': run['status'], 'best': min(costs) if costs else '',
            'schedules': len(costs), 'invalid': invalid, 'first': run.get('first') if run.get('first') is not None else '',
            'elapsed': round(run.get('elapsed', 0), 3), 'iterations': run.get('iterations') or '',
            'sessions': len(problem.sessions)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default='results/lns_vs_old')
    parser.add_argument('--time', type=float, default=5.0)
    parser.add_argument('--seeds', type=int, default=3)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--exact-time', type=float, default=60.0)
    parser.add_argument('--summarize-only', action='store_true', help='rebuild summary.md from runs.csv')
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.summarize_only:
        with (out / 'runs.csv').open(encoding='utf-8') as stream:
            rows = [{k: (float(v) if k in ('best', 'first', 'elapsed') and v not in ('', None)
                         else int(v) if k in ('schedules', 'invalid', 'sessions') else v) for k, v in r.items()}
                    for r in csv.DictReader(stream)]
        (out / 'summary.md').write_text(summarize(rows, args), encoding='utf-8')
        return
    old_code = extract_old(Path(tempfile.mkdtemp(prefix='old_timetable_')))
    jobs = []
    for name, path in instances():
        common = ['--data', str(path), '--time', str(args.time)]
        jobs.append((name, path, 'dataset', ['--impl', 'old', '--code', str(old_code), *common]))
        for seed in range(args.seeds):
            jobs.append((name, path, 'dataset', ['--impl', 'lns', '--code', str(APP), '--seed', str(seed), *common]))
            if name.startswith('app/'):
                jobs.append((name, path, 'options', ['--impl', 'lns', '--code', str(APP), '--seed', str(seed),
                                                     '--options', json.dumps(OPTIONS), *common]))
        if name.startswith('app/'):
            jobs.append((name, path, 'dataset', ['--impl', 'exact', '--code', str(APP), '--data', str(path),
                                                 '--time', str(args.exact_time)]))
    print(f'{len(jobs)} runs', flush=True)

    def work(job):
        name, path, scenario, argv = job
        run = call(argv)
        run.setdefault('impl', argv[1])
        row = judge(name, path, scenario, run)
        if run['impl'] == 'exact':
            row.update(best=run.get('optimum') if run.get('optimum') is not None else '',
                       status=run['status'] + ('' if run.get('complete') else ' (incomplete)'))
        print(row['instance'], row['scenario'], row['impl'], row['seed'], row['status'], row['best'],
              row['schedules'], flush=True)
        return row

    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(work, jobs))
    fields = list(rows[0])
    with (out / 'runs.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (out / 'summary.md').write_text(summarize(rows, args), encoding='utf-8')
    print((out / 'summary.md').read_text(encoding='utf-8'))


def summarize(rows, args):
    by = {}
    for r in rows:
        by.setdefault((r['instance'], r['scenario']), []).append(r)
    family = lambda name: name.split('/')[1] if name.startswith('app/') else name.split('/')[1].rsplit('_s', 1)[0]  # noqa
    lines = [f'# Benchmark: thuật toán cũ vs LNS (ngân sách {args.time:g}s/lượt, LNS {args.seeds} seed)', '',
             'Chi phí = mục tiêu của bộ dữ liệu (`core.score`: tiết muộn, tiết trống nhóm, ưu tiên GV); thấp hơn là tốt hơn.',
             'Thuật toán cũ = quay lui MRV + degree + forward checking rồi tìm kiếm cục bộ move/swap '
             f'(commit `{OLD_COMMIT}`); chạy một lần vì tất định. LNS: trung vị và tốt nhất trên các seed.', '',
             '| Bộ | Buổi | Cũ: trạng thái | Cũ: chi phí | Cũ: s | LNS: khả thi/seed | LNS: chi phí trung vị (tốt nhất) '
             '| LNS: số lịch | LNS: s tới lịch đầu | Tối ưu (exact) | Vi phạm cứng |', '|' + '---|' * 11]
    totals = {'old_unsat': 0, 'lns_unsat': 0, 'old_timeout': 0, 'old_feasible': 0, 'lns_feasible': 0, 'wins': 0, 'ties': 0, 'losses': 0, 'instances': 0,
              'invalid': 0, 'lns_schedules': [], 'old_first': [], 'lns_first': []}
    for (name, scenario), group in sorted(by.items()):
        if scenario != 'dataset':
            continue
        old = next(r for r in group if r['impl'] == 'old')
        lns = [r for r in group if r['impl'] == 'lns']
        exact = next((r for r in group if r['impl'] == 'exact'), None)
        lns_costs = [r['best'] for r in lns if r['best'] != '']
        totals['instances'] += 1
        totals['invalid'] += old['invalid'] + sum(r['invalid'] for r in lns)
        totals['old_feasible'] += old['best'] != ''
        totals['old_unsat'] += old['status'] == 'UNSAT'
        totals['old_timeout'] += old['status'] == 'TIMEOUT'
        totals['lns_unsat'] += all(r['status'] == 'UNSAT' for r in lns)
        totals['lns_feasible'] += bool(lns_costs)
        if old['first'] != '':
            totals['old_first'].append(old['first'])
        totals['lns_first'] += [r['first'] for r in lns if r['first'] != '']
        totals['lns_schedules'] += [r['schedules'] for r in lns]
        if lns_costs and old['best'] != '':
            med = statistics.median(lns_costs)
            key = 'wins' if med < old['best'] - 1e-9 else 'losses' if med > old['best'] + 1e-9 else 'ties'
            totals[key] += 1
        elif lns_costs:
            totals['wins'] += 1
        elif old['best'] != '':
            totals['losses'] += 1
        lns_cell = f'{statistics.median(lns_costs):g} ({min(lns_costs):g})' if lns_costs else '—'
        first = statistics.median([r['first'] for r in lns if r['first'] != '']) if lns_costs else None
        lines.append(f"| {name} | {old['sessions']} | {old['status']} | {old['best'] if old['best'] != '' else '—'} | "
                     f"{old['elapsed']:.2f} | {len(lns_costs)}/{len(lns)} | {lns_cell} | "
                     f"{statistics.median([r['schedules'] for r in lns]):g} | "
                     f"{'—' if first is None else f'{first:.3f}'} | "
                     f"{'—' if exact is None else (exact['best'] if exact['best'] != '' else exact['status'])} | "
                     f"{old['invalid'] + sum(r['invalid'] for r in lns)} |")
    lines += ['', '## Tổng hợp', '',
              f"- Số bộ: {totals['instances']}. Có lịch: cũ {totals['old_feasible']}, LNS {totals['lns_feasible']}.",
              f"- Chứng minh vô nghiệm: cũ {totals['old_unsat']}, LNS {totals['lns_unsat']} (mọi seed); "
              f"cũ hết giờ không kết luận {totals['old_timeout']} bộ.",
              f"- So chi phí (trung vị LNS vs cũ): LNS tốt hơn {totals['wins']}, bằng {totals['ties']}, kém hơn {totals['losses']}.",
              f"- Số lịch khả thi khác nhau trả về mỗi lượt: cũ 1; LNS trung vị "
              f"{statistics.median(totals['lns_schedules']):g}, lớn nhất {max(totals['lns_schedules'])}.",
              f"- Thời gian tới lịch khả thi đầu tiên (trung vị): cũ {statistics.median(totals['old_first']):.3f}s, "
              f"LNS {statistics.median(totals['lns_first']):.3f}s.",
              f"- Lịch vi phạm ràng buộc cứng sau khi kiểm tra lại: {totals['invalid']}.", '',
              '## Kịch bản có ràng buộc tùy chọn (chỉ LNS)', '',
              f'Tùy chọn: `{json.dumps(OPTIONS)}` — thuật toán cũ không biểu diễn được.', '',
              '| Bộ | Khả thi/seed | Chi phí trung vị | Số lịch trung vị | Vi phạm cứng |', '|---|---|---|---|---|']
    for (name, scenario), group in sorted(by.items()):
        if scenario != 'options':
            continue
        costs = [r['best'] for r in group if r['best'] != '']
        lines.append(f"| {name} | {len(costs)}/{len(group)} | {statistics.median(costs) if costs else '—'} | "
                     f"{statistics.median([r['schedules'] for r in group]):g} | {sum(r['invalid'] for r in group)} |")
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    main()
