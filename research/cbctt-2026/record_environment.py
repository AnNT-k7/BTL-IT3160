"""Record the actual build environment and downloaded archive hashes."""
import hashlib
import json
from pathlib import Path
import platform
import subprocess
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent


def capture(*command):
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def main():
    binary = ROOT / 'build/bin/ctt'
    data = {
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'platform': platform.platform(),
        'os_release': Path('/etc/os-release').read_text(),
        'compiler': capture('g++', '--version').splitlines()[0],
        'make': capture('make', '--version').splitlines()[0],
        'boost': capture('dpkg-query', '-W', 'libboost-program-options-dev'),
        'sources': json.loads((ROOT / 'sources.lock.json').read_text()),
        'build_flags': '-std=c++17 -O3 -DENHANCED (author Makefile)',
        'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
        'archives': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in sorted((ROOT / 'downloads').glob('*.tar.gz'))},
    }
    packages = ROOT / 'build/r-packages.tsv'
    if packages.exists():
        data['r'] = capture('Rscript', '--version')
        data['r_packages'] = packages.read_text()
    out = ROOT / 'build/environment.json'
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    print(out)


if __name__ == '__main__':
    main()
