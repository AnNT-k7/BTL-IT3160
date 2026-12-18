from __future__ import annotations

import csv
import json
import subprocess
from pathlib import Path

import pytest

from cb_ctt.evaluator import evaluate_ud2
from cb_ctt.io_sol import read_sol, write_sol
from cb_ctt.parser import parse_ectt
from cb_ctt.preprocess import preprocess_directory
from cb_ctt.rooms import assign_all_rooms

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "cb_ctt" / "raw"
PROCESSED_DIR = ROOT / "data" / "cb_ctt" / "processed"
BKS_DIR = ROOT / "data" / "cb_ctt" / "bks"
VAL_DIR = ROOT / "data" / "cb_ctt" / "validator"
SUMMARY_CSV = ROOT / "data" / "cb_ctt" / "instances_summary.csv"


def test_raw_comp_instances_present_and_parseable():
    for i in range(1, 22):
        name = f"comp{i:02d}"
        candidates = [RAW_DIR / f"{name}.ectt", RAW_DIR / f"{name}.ctt"]
        found = [p for p in candidates if p.exists()]
        assert found, f"Missing raw file for {name}"
        inst = parse_ectt(found[0])
        assert inst.name == name
        assert inst.num_courses > 0
        assert inst.num_lectures == sum(c.num_lectures for c in inst.courses)
        assert inst.num_rooms > 0


def test_preprocess_outputs_consistent():
    rows = preprocess_directory(RAW_DIR, PROCESSED_DIR, SUMMARY_CSV)
    assert len(rows) >= 21
    assert SUMMARY_CSV.exists()
    with SUMMARY_CSV.open("r", encoding="utf-8") as fh:
        csv_rows = list(csv.DictReader(fh))
    assert len(csv_rows) == len(rows)

    for row in rows:
        name = row["name"]
        json_p = PROCESSED_DIR / f"{name}.json"
        in_p = PROCESSED_DIR / f"{name}.in"
        assert json_p.exists() and in_p.exists()
        payload = json.loads(json_p.read_text(encoding="utf-8"))
        assert payload["name"] == name
        assert len(payload["courses"]) == int(row["courses"])
        assert len(payload["lectures"]) == int(row["lectures"])
        # Verify canonical .in header line matches
        in_lines = in_p.read_text(encoding="utf-8").splitlines()
        assert in_lines[0] == name
        c_cnt, r_cnt, d_cnt, p_cnt, q_cnt, u_cnt = map(int, in_lines[1].split())
        assert c_cnt == int(row["courses"])
        assert r_cnt == int(row["rooms"])
        assert d_cnt == int(row["days"])
        assert p_cnt == int(row["periods_per_day"])
        assert q_cnt == int(row["curricula"])
        assert u_cnt == int(row["unavail"])


def test_bks_sol_oracle_and_validator(tmp_path):
    sol_files = sorted(BKS_DIR.glob("*.sol"))
    if not sol_files:
        pytest.skip("No .sol files downloaded in data/cb_ctt/bks yet")

    val_exe = VAL_DIR / "validator.exe"
    for sol_file in sol_files:
        inst_name = sol_file.stem.split("_")[0]
        raw_candidates = [RAW_DIR / f"{inst_name}.ectt", RAW_DIR / f"{inst_name}.ctt"]
        raw_found = [p for p in raw_candidates if p.exists()]
        if not raw_found:
            continue
        inst = parse_ectt(raw_found[0])
        sol, errs = read_sol(sol_file, inst)
        assert not errs, f"{sol_file.name}: parse errors {errs}"
        report = evaluate_ud2(inst, sol)
        assert report.hard_violations == 0, f"{sol_file.name}: hard violations {report.errors}"

        # Round-trip write_sol -> read_sol
        rt_path = tmp_path / sol_file.name
        write_sol(rt_path, inst, sol)
        sol2, errs2 = read_sol(rt_path, inst)
        assert not errs2
        report2 = evaluate_ud2(inst, sol2)
        assert report2.soft_cost == report.soft_cost

        # Cross-check with official Udine validator.exe if compiled
        if val_exe.exists():
            proc = subprocess.run(
                [str(val_exe), "UD2", str(raw_found[0]), str(rt_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            assert proc.returncode == 0, f"validator.exe failed on {sol_file.name}: {proc.stderr}"
            out_text = proc.stdout + "\n" + proc.stderr
            assert f"Total Cost = {report.soft_cost}" in out_text, (
                f"Validator mismatch on {sol_file.name}: py={report.soft_cost}, val=\n{out_text}"
            )
