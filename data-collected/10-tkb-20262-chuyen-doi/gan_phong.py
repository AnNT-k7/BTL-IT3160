"""Cách dùng: python gan_phong.py <thư_mục_bộ_dữ_liệu> <lich_ra.csv>

Gán phòng trên giờ gốc (thứ/tiết giữ nguyên, chỉ gán lại phòng) để chứng minh bộ dữ liệu có nghiệm khả thi
và cho một lịch không trùng phòng. Tham lam theo thời gian, rồi sửa các buổi còn lại bằng đường tăng (đổi phòng)."""
import os, sys, csv
from pathlib import Path
# Thư mục ứng dụng: biến môi trường TIMETABLE_APP_DIR, mặc định BTL-IT3160/du_an_xep_thoi_khoa_bieu cạnh data-collected.
APP = os.environ.get('TIMETABLE_APP_DIR') or str(Path(__file__).resolve().parents[2] / 'BTL-IT3160' / 'du_an_xep_thoi_khoa_bieu')
sys.path.insert(0, APP)
from timetable_ai.core import load_directory, validate_schedule, export_csv, Slot
d, out = sys.argv[1], sys.argv[2]
p = load_directory(d); S = {s.session_id: s for s in p.sessions}
m = list(csv.DictReader(open(Path(d) / 'gio_goc.csv', encoding='utf-8')))
info = {}
for r in m:
    s = S[r['session_id']]; start = int(r['start_period'])
    info[s.session_id] = (r['day'], start, start + s.duration - 1, set(s.weeks) or set(range(1, 61)))
rooms = {r.room_id: r for r in p.rooms}
order_rooms = sorted(p.rooms, key=lambda r: (r.room_type == 'lab', r.capacity))
compat = {s.session_id: [r.room_id for r in order_rooms if r.capacity >= s.size and (not s.room_type or r.room_type == s.room_type)]
          for s in p.sessions}
occ = {r.room_id: {} for r in p.rooms}   # room -> {sid: True}
where = {}

def clash(a, b):
    da, sa, ea, wa = info[a]; db, sb, eb, wb = info[b]
    return da == db and sa <= eb and sb <= ea and bool(wa & wb)

def blockers(sid, room):
    return [o for o in occ[room] if clash(sid, o)]

def put(sid, room):
    occ[room][sid] = True; where[sid] = room

def drop(sid):
    del occ[where[sid]][sid]; del where[sid]

def place(sid, depth, seen):
    for room in compat[sid]:
        if not blockers(sid, room):
            put(sid, room); return True
    if depth == 0: return False
    for room in compat[sid]:
        bl = blockers(sid, room)
        if len(bl) != 1 or bl[0] in seen: continue
        other = bl[0]; drop(other); put(sid, room)
        if place(other, depth - 1, seen | {sid, other}): return True
        drop(sid); put(other, room)
    return False

ids = sorted(info, key=lambda i: (info[i][0], info[i][1], -S[i].size))
fail = [i for i in ids if not place(i, 0, set())]
print('greedy failed', len(fail))
for i in list(fail):
    if place(i, 3, {i}): fail.remove(i)
print('after repair failed', len(fail), fail[:5])
if not fail:
    asg = {i: Slot(info[i][0], info[i][1], where[i]) for i in ids}
    errs = validate_schedule(p, asg); print('violations', len(errs), errs[:5])
    open(out, 'w', encoding='utf-8').write(export_csv(p, asg))
