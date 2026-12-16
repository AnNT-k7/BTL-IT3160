"""Build BENCHMARK_REPORT.md (repository root) from benchmark_results/results.csv.

    python -m cbctt.make_report [--csv ...] [--output ...]

Tables are generated from the CSV only. Hand-written analysis lives in
``report_notes.md`` next to this file and is inserted verbatim, so regenerating
the tables never overwrites it.
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import statistics
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
ORDER = ['cpsat', 'lns', 'tabu', 'domwdeg', 'milp']
LABEL = {'cpsat': 'CP-SAT', 'lns': 'LNS', 'tabu': 'Tabu Search', 'domwdeg': 'dom/wdeg', 'milp': 'MILP'}
# Best solutions published with the reference repository (Docheinstein/itc2007-cct,
# results/races, ~1 h of simulated annealing per instance); re-scored by our evaluator.
REFERENCE = {'comp01': 5, 'comp02': 36, 'comp03': 66, 'comp04': 37, 'comp05': 305, 'comp06': 40, 'comp07': 14}


def load(csv_path: Path):
    rows = list(csv.DictReader(csv_path.open(encoding='utf-8')))
    for r in rows:
        r['hard_i'] = int(r['hard']) if r['hard'] not in ('', None) else None
        r['soft_i'] = int(r['soft']) if r['soft'] not in ('', None) else None
        r['feasible_b'] = r['feasible'] == 'True'
        r['runtime_f'] = float(r['runtime_s'])
        r['ttb_f'] = float(r['time_to_best_s']) if r['time_to_best_s'] else None
        r['info_d'] = json.loads(r['info']) if r['info'] else {}
    return rows


def key(r):
    """Lexicographic quality: (no timetable, hard violations, soft penalty)."""
    if r['hard_i'] is None:
        return (1, 10 ** 9, 10 ** 9)
    return (0, r['hard_i'], r['soft_i'])


def fmt_soft(r):
    if r is None:
        return 'n/a'
    if r['hard_i'] is None or r['has_timetable'] != 'True':
        return 'không có lịch'
    return f"{r['soft_i']}" if r['feasible_b'] else f"({r['soft_i']})"


def build(rows, notes: str) -> str:
    by = defaultdict(dict)
    for r in rows:
        by[r['instance']][r['algorithm']] = r
    instances = sorted(by)
    algos = [a for a in ORDER if any(a in by[i] for i in instances)]
    sample = rows[0]
    tl, threads = float(sample['time_limit_s']), sample['threads']

    best_soft = {}
    ranks = defaultdict(list)
    wins = defaultdict(int)
    for i in instances:
        present = [a for a in algos if a in by[i]]
        ordered = sorted(present, key=lambda a: key(by[i][a]))
        best = key(by[i][ordered[0]])
        for a in present:
            k = key(by[i][a])
            ranks[a].append(1 + sum(1 for b in present if key(by[i][b]) < k))   # competition ranking
            if k == best and by[i][a]['feasible_b']:
                wins[a] += 1
        feas = [by[i][a]['soft_i'] for a in present if by[i][a]['feasible_b']]
        best_soft[i] = min(feas) if feas else None

    out = []
    w = out.append
    w('# Báo cáo benchmark: CP-SAT, LNS, Tabu Search, dom/wdeg và MILP trên CB-CTT (ITC-2007)\n')
    w('> Tệp này được sinh bởi `python -m cbctt.make_report` (thư mục `algorithm-comparison`) từ '
      '`algorithm-comparison/cbctt/benchmark_results/results.csv`. Phần nhận xét lấy từ '
      '`algorithm-comparison/cbctt/report_notes.md`.\n')

    w('## 1. Thiết lập thí nghiệm\n')
    w(f'- **Bộ dữ liệu:** {len(instances)} instance ITC-2007 Track 3 ({instances[0]}–{instances[-1]}), định dạng `.ctt`, '
      'lấy từ [Docheinstein/itc2007-cct](https://github.com/Docheinstein/itc2007-cct/tree/master/datasets), lưu tại '
      '`data-collected/05-cbctt-itc2007/instances/`.')
    w('- **Hàm đánh giá chung:** `cbctt/evaluator.py`, chuyển nguyên logic validator chính thức của ITC-2007 '
      '(công thức UD2). Mọi thuật toán chỉ trả về danh sách `(môn, phòng, tiết)` và **chỉ** được chấm bằng hàm này. '
      'Hàm đã được đối chiếu với 7 lời giải tham chiếu (comp01–comp07): khớp chính xác cả 7 giá trị.')
    w('  - Cứng (đếm số vi phạm): Lectures, Conflicts (cùng curriculum hoặc cùng giảng viên), Availability, RoomOccupancy.')
    w('  - Mềm (điểm phạt): RoomCapacity ×1, MinWorkingDays ×5, CurriculumCompactness (tiết bị cô lập) ×2, RoomStability ×1.')
    w(f'- **Giới hạn thời gian:** {tl:g} giây thực cho mỗi lượt (instance × thuật toán), tính cả thời gian dựng mô hình; '
      f'**{threads} luồng** cho mỗi solver; mỗi lượt chạy trong một tiến trình riêng, bị kill nếu vượt giới hạn + 60 giây.')
    seeds = sorted({r['seed'] for r in rows})
    w(f'- **Seed:** {", ".join(seeds)} (một lượt cho mỗi cặp instance × thuật toán).')
    w(f'- **Máy:** Intel Core i5-3470 (4 nhân, 3,2 GHz), 7,9 GB RAM, Windows 10, Python {platform.python_version()}, '
      'OR-Tools 9.15 (CP-SAT), HiGHS 1.16 (MILP); 3 lượt chạy song song.')
    w('- **So sánh:** trước hết theo số vi phạm cứng, sau đó theo điểm phạt mềm (thứ tự từ điển). '
      'Chỉ lịch có 0 vi phạm cứng mới là lời giải hợp lệ.\n')

    w('## 2. Tổng hợp theo thuật toán\n')
    w('| Thuật toán | Lịch hợp lệ (hard = 0) | Tốt nhất (kể cả hòa) | Hạng trung bình ↓ | Tổng vi phạm cứng | '
      'Phạt mềm trung vị (lịch hợp lệ) | Thời gian chạy TB (s) | Thời điểm tìm ra lời giải cuối, trung vị (s) |')
    w('|---|---:|---:|---:|---:|---:|---:|---:|')
    for a in algos:
        rs = [by[i][a] for i in instances if a in by[i]]
        feas = [r for r in rs if r['feasible_b']]
        hard_total = sum(r['hard_i'] for r in rs if r['hard_i'] is not None)
        no_tt = sum(1 for r in rs if r['has_timetable'] != 'True')
        ttb = [r['ttb_f'] for r in feas if r['ttb_f'] is not None]
        med_soft = statistics.median([r['soft_i'] for r in feas]) if feas else None
        hard_txt = f'{hard_total}' + (f' ({no_tt} lượt không có lịch)' if no_tt else '')
        w(f"| {LABEL[a]} | {len(feas)}/{len(rs)} | {wins[a]} | {statistics.mean(ranks[a]):.2f} | {hard_txt} | "
          f"{'—' if med_soft is None else f'{med_soft:g}'} | {statistics.mean(r['runtime_f'] for r in rs):.1f} | "
          f"{'—' if not ttb else f'{statistics.median(ttb):.1f}'} |")
    w('\n*Hạng:* với mỗi instance, xếp các thuật toán theo (vi phạm cứng, phạt mềm), đồng hạng nhận cùng hạng; '
      'sau đó lấy trung bình trên các instance. *Tổng vi phạm cứng* với lượt không có lịch được tính bằng số tiết '
      'chưa xếp (= tổng số tiết của instance).\n')

    w('## 3. Số vi phạm ràng buộc cứng\n')
    w('| Instance | ' + ' | '.join(LABEL[a] for a in algos) + ' |')
    w('|---|' + '---:|' * len(algos))
    for i in instances:
        cells = []
        for a in algos:
            r = by[i].get(a)
            if r is None:
                cells.append('n/a')
            elif r['has_timetable'] != 'True':
                cells.append(f"{r['hard_i']}*")
            else:
                cells.append('**0**' if r['hard_i'] == 0 else str(r['hard_i']))
        w(f'| {i} | ' + ' | '.join(cells) + ' |')
    w('\n`*` = không trả về lịch nào trong thời gian cho phép (mọi tiết bị tính là chưa xếp).\n')

    w('## 4. Điểm phạt ràng buộc mềm\n')
    w('Giá trị trong ngoặc là phạt mềm của lịch **chưa hợp lệ** (còn vi phạm cứng), chỉ để tham khảo. '
      '**Đậm** = tốt nhất trong 5 thuật toán. Cột *Tham chiếu* là lời giải tốt nhất công bố kèm repo '
      'Docheinstein/itc2007-cct (Simulated Annealing, khoảng 1 giờ mỗi instance), được chấm lại bằng cùng hàm đánh giá.\n')
    w('| Instance | ' + ' | '.join(LABEL[a] for a in algos) + ' | Tham chiếu |')
    w('|---|' + '---:|' * (len(algos) + 1))
    for i in instances:
        cells = []
        for a in algos:
            r = by[i].get(a)
            txt = fmt_soft(r)
            if r is not None and r['feasible_b'] and r['soft_i'] == best_soft[i]:
                txt = f'**{txt}**'
            cells.append(txt)
        w(f'| {i} | ' + ' | '.join(cells) + f" | {REFERENCE.get(i, '—')} |")
    w('')

    w('## 5. Thời gian chạy\n')
    w('Mỗi ô là `thời gian chạy / thời điểm tìm ra lời giải cuối cùng` (giây). Thời gian chạy nhỏ hơn giới hạn nghĩa là '
      'thuật toán đã dừng sớm (chứng minh tối ưu hoặc vét cạn cây tìm kiếm). `—` = không có thông tin (MILP/HiGHS '
      'không báo thời điểm có lời giải cuối, hoặc không có lời giải).\n')
    w('| Instance | ' + ' | '.join(LABEL[a] for a in algos) + ' |')
    w('|---|' + '---:|' * len(algos))
    for i in instances:
        cells = []
        for a in algos:
            r = by[i].get(a)
            if r is None:
                cells.append('n/a')
                continue
            ttb = '—' if r['ttb_f'] is None else f"{r['ttb_f']:.1f}"
            cells.append(f"{r['runtime_f']:.1f} / {ttb}")
        w(f'| {i} | ' + ' | '.join(cells) + ' |')
    w('')

    w('## 6. Trạng thái trả về và cận dưới\n')
    w('| Instance | ' + ' | '.join(LABEL[a] for a in algos) + ' | Cận dưới tốt nhất (CP-SAT/MILP) |')
    w('|---|' + '---|' * (len(algos) + 1))
    for i in instances:
        cells = [by[i][a]['status'] if a in by[i] else 'n/a' for a in algos]
        lbs = [float(by[i][a]['lower_bound']) for a in ('cpsat', 'milp')
               if a in by[i] and by[i][a]['lower_bound'] not in ('', None)]
        lb = max(lbs) if lbs else None
        w(f'| {i} | ' + ' | '.join(cells) + f" | {'—' if lb is None else f'{max(0.0, lb):g}'} |")
    w('\nCận dưới chỉ có ý nghĩa khi dương; giá trị 0 nghĩa là solver chưa chứng minh được gì hơn cận tầm thường.\n')

    if notes.strip():
        w(notes.strip() + '\n')
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--csv', type=Path, default=HERE / 'benchmark_results' / 'results.csv')
    ap.add_argument('--notes', type=Path, default=HERE / 'report_notes.md')
    ap.add_argument('--output', type=Path, default=ROOT / 'BENCHMARK_REPORT.md')
    args = ap.parse_args(argv)
    notes = args.notes.read_text(encoding='utf-8') if args.notes.exists() else ''
    args.output.write_text(build(load(args.csv), notes), encoding='utf-8')
    print('wrote', args.output)


if __name__ == '__main__':
    main()
