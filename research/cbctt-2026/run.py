"""Run the pinned author solver from Windows/WSL or Linux and verify UD2 output."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from validate_ud2 import load_instance, validate
from dataset_paths import INSTANCES, RESULTS

ROOT = Path(__file__).resolve().parent


def linux_path(path, distro):
    if os.name != 'nt':
        return str(path.resolve())
    return subprocess.check_output(['wsl.exe', '-d', distro, '--exec', 'wslpath', '-a', '-u',
                                    str(path.resolve())], text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instance', default='comp/comp01.ectt', help='Instance path, or path within author instances/')
    parser.add_argument('--distro', default='Ubuntu-26.04')
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--method', choices=['iterations', 'time'], default='iterations')
    parser.add_argument('--evaluations', type=int, default=10000)
    parser.add_argument('--seconds', type=int, default=10, help='Upstream time budget, including initialization')
    parser.add_argument('--wall-limit', type=int, default=60, help='External limit including upstream initialization')
    parser.add_argument('--output', type=Path, help='New output directory; existing directories are refused')
    args = parser.parse_args()
    if args.seed < 0 or min(args.evaluations, args.seconds, args.wall_limit) <= 0:
        parser.error('Seed must be >= 0; budgets must be > 0')
    instance = Path(args.instance)
    if not instance.is_file():
        instance = INSTANCES / args.instance
    if not instance.is_file():
        parser.error(f'Instance not found: {instance}')
    binary = ROOT / 'build/bin/ctt'
    if not binary.is_file():
        parser.error('Solver not installed; run setup.ps1 (Windows) or setup.sh (Linux)')
    # Reject malformed input before entering the C++ parser.
    problem = load_instance(instance)
    output = args.output or RESULTS / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    schedule = output / 'schedule.sol'
    mode = 'KSA' if args.method == 'iterations' else 'KSAtb'
    command = ['timeout', '--kill-after=5s', f'{args.wall_limit}s', linux_path(binary, args.distro),
               '--main::instance', linux_path(instance, args.distro), '--main::method', f'BHC-{mode}',
               '--main::seed', str(args.seed), '--main::output_file', linux_path(schedule, args.distro),
               f'--{mode}::start_temperature', '5.394', f'--{mode}::min_temperature', '0.069',
               f'--{mode}::cooling_rate', '0.988', f'--{mode}::neighbors_accepted_ratio', '0.133',
               '--main::mwd_bias', '0.202', '--main::critical_course_bias', '0.122',
               '--main::critical_course_threshold', '3', '--main::stability_bias', '0.146',
               '--main::swap_bias', '0.803']
    if args.method == 'iterations':
        command += ['--KSA::max_evaluations', str(args.evaluations)]
    else:
        command += ['--main::timeout', str(args.seconds)]
    if os.name == 'nt':
        command = ['wsl.exe', '-d', args.distro, '--exec', *command]
    started = time.perf_counter()
    run = subprocess.run(command, capture_output=True, text=True)
    elapsed = time.perf_counter() - started
    (output / 'stdout.txt').write_text(run.stdout, encoding='utf-8')
    (output / 'stderr.txt').write_text(run.stderr, encoding='utf-8')
    result = dict(returncode=run.returncode, command=command, seed=args.seed, wall_seconds=elapsed,
                  instance=str(instance.resolve()), instance_sha256=hashlib.sha256(instance.read_bytes()).hexdigest(),
                  binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  sources=json.loads((ROOT / 'sources.lock.json').read_text(encoding='utf-8')))
    if run.returncode == 0 and schedule.is_file():
        result['validation'] = validate(problem, schedule)
        valid = result['validation']['feasible'] and result['validation']['cost_matches']
        result['status'] = 'FEASIBLE' if valid else 'INVALID_SCHEDULE'
    else:
        result['status'] = 'TIMEOUT' if run.returncode in (124, 137) else 'ERROR'
    (output / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(status=result['status'], output=str(output), validation=result.get('validation')),
                     ensure_ascii=False, indent=2))
    return 0 if result['status'] == 'FEASIBLE' else 1


if __name__ == '__main__':
    raise SystemExit(main())
