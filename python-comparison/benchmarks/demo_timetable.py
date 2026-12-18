from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cb_ctt.evaluator import evaluate_ud2
from cb_ctt.io_sol import read_sol
from cb_ctt.models import CBCTTInstance, CBCTTSolution
from cb_ctt.solvers.base import load_processed_instance

PROCESSED_DIR = ROOT / "data" / "cb_ctt" / "processed"
TA_PY = ROOT / "ta_py"
PY_EXE = sys.executable

SOLVER_LABELS = {
    "csp_direct_ls": "CSP Direct + LS (Python)",
    "csp_period_mrv": "CSP Period (MRV+Deg)",
    "dom_wdeg": "dom/wdeg (C++20)",
    "tabu": "Tabu Search (C++20)",
    "alns": "ALNS (Python port)",
    "lns": "LNS (Python)",
    "cpsat_8t": "CP-SAT (8 threads)",
}


def _run_solver(cfg: str, inst_name: str, time_limit: float, tmp_dir: Path) -> tuple[dict[str, Any], CBCTTSolution | None]:
    in_file = PROCESSED_DIR / f"{inst_name}.in"
    json_file = PROCESSED_DIR / f"{inst_name}.json"
    sol_path = tmp_dir / f"{inst_name}__{cfg}.sol"
    meta_path = tmp_dir / f"{inst_name}__{cfg}.json"

    if cfg == "csp_direct_ls":
        cmd = [PY_EXE, "-m", "cb_ctt.solvers.csp_direct_ls", "--input", str(json_file), "--time-limit", str(time_limit), "--seed", "0", "--threads", "1", "--out-sol", str(sol_path), "--out-meta", str(meta_path)]
    elif cfg == "csp_period_mrv":
        cmd = [PY_EXE, str(TA_PY / "csp_solver.py"), "--input", str(in_file), "--heuristic", "mrv_degree", "--stop-first", "--time-limit", str(time_limit), "--seed", "0", "--threads", "1", "--out-sol", str(sol_path), "--out-meta", str(meta_path)]
    elif cfg == "dom_wdeg":
        cmd = [PY_EXE, str(TA_PY / "csp_solver.py"), "--input", str(in_file), "--heuristic", "dom_wdeg", "--time-limit", str(time_limit), "--seed", "0", "--threads", "1", "--out-sol", str(sol_path), "--out-meta", str(meta_path)]
    elif cfg == "tabu":
        cmd = [PY_EXE, str(TA_PY / "tabu_solver.py"), "--input", str(in_file), "--time-limit", str(time_limit), "--seed", "0", "--threads", "1", "--out-sol", str(sol_path), "--out-meta", str(meta_path)]
    elif cfg in ("alns", "lns"):
        cmd = [PY_EXE, str(TA_PY / f"{cfg}_solver.py"), "--input", str(in_file), "--time-limit", str(time_limit), "--seed", "0", "--threads", "1", "--out-sol", str(sol_path), "--out-meta", str(meta_path)]
    elif cfg == "cpsat_8t":
        cmd = [PY_EXE, "-m", "cb_ctt.solvers.cpsat_solver", "--input", str(json_file), "--time-limit", str(time_limit), "--seed", "0", "--threads", "8", "--out-sol", str(sol_path), "--out-meta", str(meta_path)]
    else:
        raise ValueError(f"Unsupported demo solver: {cfg}")

    t0 = time.perf_counter()
    subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=time_limit + 10.0, check=False)
    wall = time.perf_counter() - t0
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {"status": "ERROR", "feasible": False}
    meta["solver"] = cfg
    meta["wall_seconds"] = round(wall, 3)

    sol: CBCTTSolution | None = None
    if sol_path.exists() and sol_path.read_text(encoding="utf-8").strip():
        inst = load_processed_instance(json_file)
        sol, errs = read_sol(sol_path, inst)
        rep = evaluate_ud2(inst, sol)
        meta["oracle_feasible"] = (not errs) and rep.feasible
        meta["oracle_hard_violations"] = rep.hard_violations
        meta["oracle_soft_cost"] = rep.soft_cost if meta["oracle_feasible"] else None
        meta["oracle_breakdown"] = rep.soft_breakdown()
    else:
        meta["oracle_feasible"] = False
        meta["oracle_hard_violations"] = meta.get("hard_violations", 1)
        meta["oracle_soft_cost"] = None
        meta["oracle_breakdown"] = None
    return meta, sol


def _build_html(
    inst: CBCTTInstance,
    results: list[dict[str, Any]],
    winner_cfg: str,
    winner_sol: CBCTTSolution,
) -> str:
    rep = evaluate_ud2(inst, winner_sol)
    if rep.hard_violations != 0:
        raise RuntimeError(f"Winner solution has hard violations: {rep.errors}")

    # Precompute isolated (q, day, slot) map for highlighting
    curr_occ = [[0] * inst.total_periods for _ in range(inst.num_curricula)]
    for lec in inst.lectures:
        p = winner_sol.lecture_period[lec.idx]
        for q in inst.course_curricula[lec.course_idx]:
            curr_occ[q][p] += 1

    isolated_qp: set[tuple[int, int]] = set()
    for q in range(inst.num_curricula):
        for d in range(inst.days):
            base = d * inst.periods_per_day
            for s in range(inst.periods_per_day):
                p = base + s
                if curr_occ[q][p] > 0:
                    left = s > 0 and curr_occ[q][p - 1] > 0
                    right = s + 1 < inst.periods_per_day and curr_occ[q][p + 1] > 0
                    if not left and not right:
                        isolated_qp.add((q, p))

    # Build views JSON data for Room / Curriculum / Teacher
    room_views: dict[str, dict[str, str]] = {r.room_id: {} for r in inst.rooms}
    curr_views: dict[str, dict[str, str]] = {q.curriculum_id: {} for q in inst.curricula}
    teacher_ids = sorted({c.teacher_id for c in inst.courses})
    teacher_views: dict[str, dict[str, str]] = {t: {} for t in teacher_ids}

    for lec in inst.lectures:
        p = winner_sol.lecture_period[lec.idx]
        r_idx = winner_sol.lecture_room[lec.idx]
        day, slot = inst.period_to_day_slot(p)
        key = f"{day}_{slot}"
        c = inst.courses[lec.course_idx]
        rm = inst.rooms[r_idx]
        ov = max(0, c.num_students - rm.capacity)

        badges = []
        if ov > 0:
            badges.append(f'<span class="badge warn">Quá chỗ +{ov}</span>')
        is_iso_any = any((q, p) in isolated_qp for q in inst.course_curricula[c.idx])
        if is_iso_any:
            badges.append('<span class="badge iso">Tiết cô lập</span>')
        badge_html = "".join(badges)

        room_cell = (
            f'<div class="cell-title">{html.escape(c.course_id)}</div>'
            f'<div class="cell-sub">GV: {html.escape(c.teacher_id)} · {c.num_students} SV</div>'
            f'{badge_html}'
        )
        room_views[rm.room_id][key] = room_cell

        teacher_cell = (
            f'<div class="cell-title">{html.escape(c.course_id)}</div>'
            f'<div class="cell-sub">Phòng {html.escape(rm.room_id)} ({rm.capacity} chỗ)</div>'
            f'{badge_html}'
        )
        teacher_views[c.teacher_id][key] = teacher_cell

        for q_idx in inst.course_curricula[c.idx]:
            q = inst.curricula[q_idx]
            q_badges = []
            if ov > 0:
                q_badges.append(f'<span class="badge warn">Quá chỗ +{ov}</span>')
            if (q_idx, p) in isolated_qp:
                q_badges.append('<span class="badge iso">Tiết cô lập</span>')
            curr_views[q.curriculum_id][key] = (
                f'<div class="cell-title">{html.escape(c.course_id)}</div>'
                f'<div class="cell-sub">Phòng {html.escape(rm.room_id)} · GV: {html.escape(c.teacher_id)}</div>'
                f'{"".join(q_badges)}'
            )

    rows_html = []
    for r in results:
        cfg = r["solver"]
        bd = r.get("oracle_breakdown") or {}
        is_win = cfg == winner_cfg
        cost_str = str(r["oracle_soft_cost"]) if r.get("oracle_feasible") else "TIMEOUT"
        cls = ' class="winner-row"' if is_win else ""
        rows_html.append(
            f"<tr{cls}>"
            f"<td><strong>{html.escape(SOLVER_LABELS.get(cfg, cfg))}</strong>{' 🏆' if is_win else ''}</td>"
            f"<td>{html.escape(str(r.get('status', '-')))}</td>"
            f"<td>{r.get('oracle_hard_violations', '-')}</td>"
            f"<td><strong>{cost_str}</strong></td>"
            f"<td>{bd.get('room_capacity', '-')}</td>"
            f"<td>{bd.get('min_working_days', '-')}</td>"
            f"<td>{bd.get('curriculum_compactness', '-')}</td>"
            f"<td>{bd.get('room_stability', '-')}</td>"
            f"<td>{r.get('wall_seconds', '-')}s</td>"
            f"</tr>"
        )

    payload = json.dumps(
        {
            "days": inst.days,
            "ppd": inst.periods_per_day,
            "room": room_views,
            "curriculum": curr_views,
            "teacher": teacher_views,
            "roomMeta": {r.room_id: f"Sức chứa: {r.capacity}" for r in inst.rooms},
            "currMeta": {q.curriculum_id: f"Số môn: {len(q.course_indices)}" for q in inst.curricula},
            "teacherMeta": {t: "Lịch giảng dạy tuần" for t in teacher_ids},
        },
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Demo Xếp Lịch Học CB-CTT — {html.escape(inst.name)}</title>
  <style>
    :root {{ --bg:#f7f9fc; --card:#ffffff; --ink:#1f2937; --muted:#6b7280; --accent:#2563eb; --border:#e5e7eb; --ok:#059669; }}
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:var(--bg); color:var(--ink); padding:24px; }}
    .wrap {{ max-width:1200px; margin:0 auto; }}
    h1 {{ margin:0 0 6px; font-size:1.6rem; }}
    .sub {{ color:var(--muted); margin-bottom:20px; font-size:0.95rem; }}
    .cards {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:12px; margin-bottom:20px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px 16px; }}
    .card .lbl {{ font-size:0.78rem; color:var(--muted); text-transform:uppercase; letter-spacing:0.04em; }}
    .card .val {{ font-size:1.35rem; font-weight:700; margin-top:4px; }}
    .panel {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:18px; margin-bottom:20px; overflow-x:auto; }}
    table {{ width:100%; border-collapse:collapse; font-size:0.9rem; }}
    th, td {{ border:1px solid var(--border); padding:8px 10px; text-align:left; }}
    th {{ background:#f1f5f9; font-weight:600; }}
    tr.winner-row {{ background:#ecfdf5; }}
    .controls {{ display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:14px; }}
    .tab-btn {{ padding:7px 14px; border:1px solid var(--border); background:#f8fafc; border-radius:8px; cursor:pointer; font-weight:600; }}
    .tab-btn.active {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
    select {{ padding:7px 10px; border:1px solid var(--border); border-radius:8px; font-size:0.9rem; min-width:180px; }}
    .grid-table td {{ vertical-align:top; min-width:130px; height:66px; background:#fff; }}
    .grid-table td.empty {{ background:#fafafa; color:#cbd5e1; text-align:center; vertical-align:middle; }}
    .cell-title {{ font-weight:700; color:#0f172a; font-size:0.88rem; }}
    .cell-sub {{ font-size:0.76rem; color:#475569; margin-top:2px; }}
    .badge {{ display:inline-block; margin-top:4px; margin-right:4px; padding:1px 6px; border-radius:999px; font-size:0.7rem; font-weight:600; }}
    .badge.warn {{ background:#ffedd5; color:#9a3412; }}
    .badge.iso {{ background:#fef3c7; color:#92400e; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>Demo Trực Quan Xếp Thời Khóa Biểu CB-CTT (UD2) — <code>{html.escape(inst.name)}</code></h1>
    <div class="sub">{inst.num_courses} môn · {inst.num_lectures} tiết · {inst.num_rooms} phòng · {inst.days} ngày × {inst.periods_per_day} tiết/ngày · {inst.num_curricula} chương trình</div>

    <div class="cards">
      <div class="card"><div class="lbl">Thuật toán tốt nhất</div><div class="val">{html.escape(SOLVER_LABELS.get(winner_cfg, winner_cfg))}</div></div>
      <div class="card"><div class="lbl">Vi phạm cứng (Hard)</div><div class="val" style="color:var(--ok)">{rep.hard_violations}</div></div>
      <div class="card"><div class="lbl">Tổng điểm phạt UD2</div><div class="val">{rep.soft_cost}</div></div>
      <div class="card"><div class="lbl">Phạt chi tiết (Cap / Days / Iso / Stab)</div><div class="val" style="font-size:1.05rem">{rep.room_capacity} / {rep.min_working_days} / {rep.curriculum_compactness} / {rep.room_stability}</div></div>
    </div>

    <div class="panel">
      <h2 style="margin-top:0;font-size:1.1rem">So sánh nhanh các thuật toán</h2>
      <table>
        <thead>
          <tr>
            <th>Thuật toán</th><th>Trạng thái</th><th>Vi phạm cứng</th><th>Tổng phạt</th>
            <th>RoomCap (w=1)</th><th>MinDays (w=5)</th><th>Isolated (w=2)</th><th>Stability (w=1)</th><th>Thời gian</th>
          </tr>
        </thead>
        <tbody>{''.join(rows_html)}</tbody>
      </table>
    </div>

    <div class="panel">
      <h2 style="margin-top:0;font-size:1.1rem">Thời khóa biểu chi tiết (Nghiệm tốt nhất)</h2>
      <div class="controls">
        <button class="tab-btn active" onclick="setMode('room', this)">Theo Phòng</button>
        <button class="tab-btn" onclick="setMode('curriculum', this)">Theo Chương trình</button>
        <button class="tab-btn" onclick="setMode('teacher', this)">Theo Giảng viên</button>
        <select id="entitySelect" onchange="renderGrid()"></select>
        <span id="entityInfo" style="color:var(--muted);font-size:0.88rem"></span>
      </div>
      <table class="grid-table" id="timetableGrid"></table>
    </div>
  </div>

  <script>
    const DATA = {payload};
    let currentMode = 'room';
    function setMode(mode, btn) {{
      currentMode = mode;
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      populateSelect();
      renderGrid();
    }}
    function populateSelect() {{
      const sel = document.getElementById('entitySelect');
      const keys = Object.keys(DATA[currentMode]);
      sel.innerHTML = keys.map(k => `<option value="${{k}}">${{k}}</option>`).join('');
    }}
    function renderGrid() {{
      const sel = document.getElementById('entitySelect');
      const entity = sel.value;
      const metaMap = currentMode === 'room' ? DATA.roomMeta : (currentMode === 'curriculum' ? DATA.currMeta : DATA.teacherMeta);
      document.getElementById('entityInfo').textContent = metaMap[entity] || '';
      const cells = DATA[currentMode][entity] || {{}};
      const tbl = document.getElementById('timetableGrid');
      let html = '<thead><tr><th>Tiết \\ Ngày</th>';
      for (let d = 0; d < DATA.days; d++) html += `<th>Ngày ${{d + 1}} (D${{d}})</th>`;
      html += '</tr></thead><tbody>';
      for (let s = 0; s < DATA.ppd; s++) {{
        html += `<tr><th>Tiết ${{s + 1}} (P${{s}})</th>`;
        for (let d = 0; d < DATA.days; d++) {{
          const content = cells[`${{d}}_${{s}}`];
          html += content ? `<td>${{content}}</td>` : '<td class="empty">—</td>';
        }}
        html += '</tr>';
      }}
      html += '</tbody>';
      tbl.innerHTML = html;
    }}
    populateSelect();
    renderGrid();
  </script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Live 2-minute CB-CTT comparison & HTML timetable demo")
    parser.add_argument("--instance", default="comp01", help="Instance name in data/cb_ctt/processed (e.g. toy, comp01, comp04)")
    parser.add_argument("--time-limit", type=float, default=3.0, help="Seconds per solver")
    parser.add_argument("--out", default="docs/demo_comp01.html", help="Output HTML file path")
    parser.add_argument("--include-direct-csp", action="store_true", help="Also run csp_direct_ls Python solver")
    args = parser.parse_args()

    json_file = PROCESSED_DIR / f"{args.instance}.json"
    if not json_file.exists():
        raise FileNotFoundError(f"Processed instance not found: {json_file}")
    inst = load_processed_instance(json_file)

    solvers = ["csp_period_mrv", "dom_wdeg", "tabu", "alns", "lns", "cpsat_8t"]
    if args.include_direct_csp or args.instance == "toy":
        solvers.insert(0, "csp_direct_ls")

    results: list[dict[str, Any]] = []
    solutions: dict[str, CBCTTSolution] = {}

    with tempfile.TemporaryDirectory() as td:
        tmp_dir = Path(td)
        print(f"=== Running live demo on {inst.name} ({inst.num_courses} courses, {inst.num_lectures} lectures, {inst.num_rooms} rooms) @ {args.time_limit}s ===")
        for cfg in solvers:
            meta, sol = _run_solver(cfg, args.instance, args.time_limit, tmp_dir)
            results.append(meta)
            if sol is not None and meta.get("oracle_feasible"):
                solutions[cfg] = sol
            print(
                f"  {SOLVER_LABELS.get(cfg, cfg):22s} | status={meta.get('status'):8s} | "
                f"hv={meta.get('oracle_hard_violations')} | cost={meta.get('oracle_soft_cost')} | "
                f"time={meta.get('wall_seconds')}s"
            )

    feasible_cfgs = [r for r in results if r.get("oracle_feasible") and r["solver"] in solutions]
    if not feasible_cfgs:
        print("Error: no feasible solution found across solvers.", file=sys.stderr)
        return 1

    winner_meta = min(feasible_cfgs, key=lambda r: (r["oracle_soft_cost"], r["wall_seconds"]))
    winner_cfg = winner_meta["solver"]
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(_build_html(inst, results, winner_cfg, solutions[winner_cfg]), encoding="utf-8")
    print(f"Winner: {SOLVER_LABELS.get(winner_cfg, winner_cfg)} (cost={winner_meta['oracle_soft_cost']}, hard_violations=0)")
    print(f"HTML timetable saved -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
