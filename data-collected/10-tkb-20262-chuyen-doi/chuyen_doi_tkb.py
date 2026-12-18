"""Chuyển TKB dự kiến (xlsx của nhà trường) sang bộ dữ liệu đầu vào của dự án IT3160.

Chạy:  python chuyen_doi_tkb.py <file.xlsx> <thư_mục_ra> [--khoa TCNTT] [--khoa-hoc K71] [--anh-xa bảng_đổi_mã.csv]

Quy đổi (xem README.md sinh kèm trong bộ dữ liệu):
  - Tiết: 12 tiết/ngày (sáng 1-6, chiều 7-12), thứ 2..7 -> T2..T7. Buổi tối (7 dòng) bị loại.
  - Buổi dài > 2 tiết được tách thành các buổi 2 tiết (+1 tiết lẻ), vì dự án chỉ nhận duration 1 hoặc 2.
  - Giữ mã/tên học phần, mã/loại lớp, nhãn nhóm và phòng gốc; giảng viên không có trong file gốc nên được suy ra.
"""
import argparse
import csv
import json
import io
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

import pandas as pd

DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7']
PERIODS = 12
CAP_CLASSES_PER_TEACHER = 6
CAP_COURSES_PER_TEACHER = 3
CAPACITY_LADDER = [30, 40, 50, 60, 70, 80, 100, 120, 150, 200, 250, 300, 400]


WEEK_FIXES = []


def normalize_weeks(text):
    """Chuẩn hóa chuỗi tuần; khoảng ngược (ví dụ 39-30, gõ nhầm chữ số hàng chục) được sửa và ghi lại."""
    parts = []
    for part in str(text).split(','):
        part = part.strip()
        if '-' in part:
            a, b = (int(x) for x in part.split('-'))
            if a > b:
                if a - 10 > b:
                    raise ValueError(f'khoảng tuần ngược không sửa được: {text}')
                WEEK_FIXES.append((str(text), part, f'{a - 10}-{b}'))
                a -= 10
            part = f'{a}-{b}'
        if part:
            parts.append(part)
    return ','.join(parts)


def parse_weeks(text):
    out = set()
    for part in str(text).split(','):
        if '-' in part:
            a, b = part.split('-')
            out.update(range(int(a), int(b) + 1))
        elif part:
            out.add(int(part))
    return frozenset(out)


def load_source(path):
    df = pd.read_excel(path, header=4, dtype=str)
    # Apply the same NFC/trim rule as the application without changing letter case.
    for column in df.columns:
        df[column] = df[column].map(lambda value: unicodedata.normalize('NFC', value).strip()
                                  if isinstance(value, str) else value)
    df = df[df['Mã_lớp'].notna()].copy()
    evening = df['Kíp'].str.lower() == 'tối'
    dropped_evening = int(evening.sum())
    df = df[~evening].copy()
    df['shf'] = df['Kíp'].str.lower().map({'sáng': 0, 'chiều': 1})
    df['bd'] = df['BĐ'].astype(int)
    df['kt'] = df['KT'].astype(int)
    df['s'] = df['shf'] * 6 + df['bd']
    df['e'] = df['shf'] * 6 + df['kt']
    df['day'] = 'T' + df['Thứ']
    df['Tuần'] = df['Tuần'].map(normalize_weeks)
    df['W'] = df['Tuần'].map(parse_weeks)
    df['size'] = df['SL_Max'].astype(float).astype(int)
    df['cls'] = df['Mã_lớp'].astype(int)
    df['tn'] = df['Cần_TN'].eq('TN')
    return df, dropped_evening


def clash(a, b):
    """a, b: dict(day, s, e, W) -> trùng thứ, tiết và có tuần chung."""
    return a['day'] == b['day'] and a['s'] <= b['e'] and b['s'] <= a['e'] and bool(a['W'] & b['W'])


def class_rows(df):
    return {c: g.sort_values(['Buổi_số', 's']).to_dict('records') for c, g in df.groupby('cls')}


def assign_groups(df, rows_by_class):
    """Nhãn Ghi_chú -> nhóm. Các lớp cùng nhãn mà trùng giờ (cùng tuần) là lớp song song cho các tập sinh viên
    khác nhau, nên tách thành nhóm con để nhóm không tự mâu thuẫn với lịch gốc."""
    labels = {}
    for c, rows in rows_by_class.items():
        labels.setdefault(rows[0]['Ghi_chú'].strip(), []).append(c)
    group_of, n_sub = {}, 0
    for i, label in enumerate(sorted(labels), 1):
        subgroups = []  # list of list of class ids
        for c in sorted(labels[label]):
            for k, members in enumerate(subgroups):
                if not any(clash(r1, r2) for m in members for r1 in rows_by_class[m] for r2 in rows_by_class[c]):
                    members.append(c)
                    group_of[c] = label + (f'-{k + 1}' if k else '')
                    break
            else:
                subgroups.append([c])
                k = len(subgroups) - 1
                group_of[c] = label + (f'-{k + 1}' if k else '')
        n_sub += len(subgroups)
    return group_of, len(labels), n_sub


def assign_teachers(rows_by_class):
    """Gán giảng viên theo lớp, mỗi khoa một nhóm giảng viên: không trùng giờ theo lịch gốc, ưu tiên người đã dạy
    cùng học phần, tối đa 6 lớp và 3 học phần cho một giảng viên."""
    pools = defaultdict(list)
    teacher_of, counter = {}, 0
    order = sorted(rows_by_class, key=lambda c: (rows_by_class[c][0]['Trường_Viện_Khoa'], rows_by_class[c][0]['Mã_HP'], c))
    for c in order:
        rows = rows_by_class[c]
        faculty, course = rows[0]['Trường_Viện_Khoa'], rows[0]['Mã_HP']
        pool = pools[faculty]
        ok = [t for t in pool if t['load'] < CAP_CLASSES_PER_TEACHER
              and (course in t['courses'] or len(t['courses']) < CAP_COURSES_PER_TEACHER)
              and not any(clash(r, b) for r in rows for b in t['busy'])]
        same = [t for t in ok if course in t['courses']]
        pick = min(same, key=lambda t: t['load']) if same else (min(ok, key=lambda t: t['load']) if ok else None)
        if pick is None:
            counter += 1
            pick = {'id': f'GV-{counter:04d}', 'load': 0, 'courses': set(), 'busy': [], 'sat': False}
            pool.append(pick)
        pick['load'] += 1
        pick['courses'].add(course)
        pick['busy'].extend(rows)
        pick['sat'] = pick['sat'] or any(r['day'] == 'T7' for r in rows)
        teacher_of[c] = pick['id']
    teachers = {t['id']: t for pool in pools.values() for t in pool}
    return teacher_of, teachers


def room_tables(df):
    used = df[df['Phòng'] != 'x']
    rooms = sorted(used['Phòng'].unique())
    original = {r: r for r in rooms}
    out = []
    for r in rooms:
        g = used[used['Phòng'] == r]
        need = int(g['size'].max())
        cap = next((c for c in CAPACITY_LADDER if c >= need), need)
        out.append({'room_id': r, 'capacity': cap, 'room_type': 'lab' if g['tn'].any() else 'normal'})
    return out, original


def build(df, name):
    rows_by_class = class_rows(df)
    group_of, n_labels, n_groups = assign_groups(df, rows_by_class)
    teacher_of, teachers = assign_teachers(rows_by_class)
    rooms, room_map = room_tables(df)
    courses = set(df['Mã_HP'])
    sessions, mapping = [], []
    for c in sorted(rows_by_class):
        for n, r in enumerate(rows_by_class[c], 1):
            length = r['e'] - r['s'] + 1
            pieces = [2] * (length // 2) + ([1] if length % 2 else [])
            for k, d in enumerate(pieces):
                sid = f"{r['Mã_lớp']}-B{n}" + ('abc'[k] if len(pieces) > 1 else '')
                sessions.append({'session_id': sid, 'course_id': r['Mã_HP'],
                                 'course_name': r['Tên_HP'], 'class_code': r['Mã_lớp'], 'class_type': r['Loại_lớp'],
                                 'teacher_id': teacher_of[c],
                                 'group_id': group_of[c], 'size': r['size'], 'duration': d,
                                 'room_type': 'lab' if r['tn'] else '', 'weeks': r['Tuần']})
                mapping.append({'day': r['day'], 'start_period': r['s'] + 2 * k, 'session_id': sid, 'lop_goc': c, 'ma_hp_goc': r['Mã_HP'], 'thu_goc': r['day'],
                                'tiet_goc': f"{r['s']}-{r['e']}", 'tuan_goc': r['Tuần'], 'phong_goc': r['Phòng'],
                                'phong_moi': room_map.get(r['Phòng'], '')})
    availability = []
    for tid in sorted(teachers):
        for day in DAYS:
            for p in range(1, PERIODS + 1):
                ok = day != 'T7' or teachers[tid]['sat']
                availability.append({'teacher_id': tid, 'day': day, 'period': p, 'available': 'true' if ok else 'false'})
    config = {'days': DAYS, 'periods_per_day': PERIODS, 'late_periods': [11, 12],
              'weights': {'late_periods': 1, 'student_gaps': 1, 'preference_penalty': 1},
              'time_limit_seconds': 30,
              'data_note': f'{name}: chuyển đổi từ TKB dự kiến kỳ 20262 (cập nhật 04/12/2026); '
                           'giữ mã/tên học phần, mã/loại lớp, nhãn nhóm và phòng gốc; '
                           'giảng viên GV-xxxx, nhóm con và loại/sức chứa phòng được suy ra.'}
    stats = {'dong_nguon': len(df), 'lop': len(rows_by_class), 'buoi': len(sessions), 'hoc_phan': len(courses),
             'nhom_nhan': n_labels, 'nhom': n_groups, 'giang_vien': len(teachers), 'phong': len(rooms),
             'phong_lab': sum(r['room_type'] == 'lab' for r in rooms),
             'buoi_tn': sum(s['room_type'] == 'lab' for s in sessions),
             'buoi_tach': sum(1 for s in sessions if s['session_id'][-1] in 'abc'),
             'dong_phong_x': int((df['Phòng'] == 'x').sum())}
    return sessions, rooms, availability, config, mapping, stats


def write_csv(path, rows, fields, extra=False):
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction='ignore' if extra else 'raise')
        w.writeheader()
        w.writerows(rows)


def validate_conversion(sessions, rooms, availability, config):
    """Reject invalid/case-colliding original codes before replacing any generated file."""
    app = Path(__file__).resolve().parents[2] / 'BTL-IT3160' / 'du_an_xep_thoi_khoa_bieu'
    if str(app) not in sys.path:
        sys.path.insert(0, str(app))
    from timetable_ai.core import load_text
    from timetable_ai.encoding import build_catalog

    files = {'config.json': json.dumps(config, ensure_ascii=False)}
    for name, rows in [('sessions', sessions), ('rooms', rooms), ('availability', availability)]:
        if not rows:
            raise ValueError(f'{name}: bộ dữ liệu rỗng')
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        files[name + '.csv'] = out.getvalue()
    return build_catalog(load_text(files))


def write_all(out, sessions, rooms, availability, config, mapping, mapping_path=None):
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / 'sessions.csv', sessions,
              ['session_id', 'course_id', 'course_name', 'class_code', 'class_type',
               'teacher_id', 'group_id', 'size', 'duration', 'room_type', 'weeks'])
    write_csv(out / 'rooms.csv', rooms, ['room_id', 'capacity', 'room_type'])
    write_csv(out / 'availability.csv', availability, ['teacher_id', 'day', 'period', 'available'])
    (out / 'config.json').write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
    with pd.ExcelWriter(out / 'du_lieu.xlsx', engine='openpyxl') as xw:
        pd.DataFrame(sessions).to_excel(xw, sheet_name='sessions', index=False)
        pd.DataFrame(rooms).to_excel(xw, sheet_name='rooms', index=False)
        pd.DataFrame(availability).to_excel(xw, sheet_name='availability', index=False)
        cfg = [('days', ','.join(config['days'])), ('periods_per_day', config['periods_per_day']),
               ('late_periods', ','.join(map(str, config['late_periods']))),
               ('time_limit_seconds', config['time_limit_seconds'])]
        pd.DataFrame(cfg, columns=['key', 'value']).to_excel(xw, sheet_name='config', index=False)
    write_csv(out / 'gio_goc.csv', mapping, ['session_id', 'day', 'start_period'], extra=True)
    if mapping_path:   # optional provenance table; not needed to recover original codes
        write_csv(Path(mapping_path), mapping,
                  ['session_id', 'lop_goc', 'ma_hp_goc', 'thu_goc', 'tiet_goc', 'tuan_goc', 'phong_goc', 'phong_moi'], extra=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('xlsx')
    ap.add_argument('out')
    ap.add_argument('--khoa')
    ap.add_argument('--khoa-hoc')
    ap.add_argument('--anh-xa', help='ghi thêm bảng đối chiếu buổi với dòng nguồn vào tệp này (tùy chọn)')
    a = ap.parse_args()
    df, dropped = load_source(a.xlsx)
    if a.khoa:
        df = df[df['Trường_Viện_Khoa'] == a.khoa]
    if a.khoa_hoc:
        df = df[df['Khóa'].str.fullmatch(a.khoa_hoc)]
    out = Path(a.out)
    parts = build(df, out.name)
    validate_conversion(*parts[:4])
    write_all(out, *parts[:5], mapping_path=a.anh_xa)
    print(json.dumps({**parts[5], 'dong_toi_bi_loai': dropped, 'sua_tuan': sorted(set(WEEK_FIXES))}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
