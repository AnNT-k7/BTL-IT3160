"""Run Trung Anh's three profiles (tight, tier1, tier2) for all 27 configurations, then analyse.

Keeps Windows awake while it runs (SetThreadExecutionState, released when the process ends).
Resumable: re-running continues each profile with --resume.

    .venv/Scripts/python.exe benchmarks/run_all.py --out <results dir> [--workers 10]
"""
import argparse
import ctypes
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    for profile in ("tight", "tier1", "tier2"):
        t0 = time.time()
        print(f"=== {profile} start {time.strftime('%H:%M:%S')}", flush=True)
        rc = subprocess.call([sys.executable, str(ROOT / "benchmarks" / "run_suite.py"), "--profile", profile,
                              "--out", str(out / profile), "--workers", str(args.workers), "--resume"], cwd=ROOT)
        print(f"=== {profile} done rc={rc} in {time.time() - t0:.0f}s", flush=True)
        if rc != 0:
            return rc
    return subprocess.call([sys.executable, str(ROOT / "benchmarks" / "analyze_results.py"),
                            "--tier1", str(out / "tier1"), "--tier2", str(out / "tier2"),
                            "--tight", str(out / "tight"), "--out", str(out / "final_report")], cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
