"""Canonical workspace data paths and extraction of pinned author instances."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
# Data sits at the repository root, or beside the repository in a workspace checkout.
DATA_ROOT = next((parent / 'data-collected' for parent in ROOT.parents[1:3] if (parent / 'data-collected').is_dir()),
                 ROOT.parents[1] / 'data-collected')
INSTANCES = DATA_ROOT / '08-cbctt-2026' / 'instances'
RESULTS = DATA_ROOT / '05-results' / 'cbctt-2026'


def install_instances(source):
    source = Path(source).resolve()
    lock = json.loads((ROOT / 'sources.lock.json').read_text(encoding='utf-8'))
    revision = lock['solver']['commit']
    paths = subprocess.check_output(['git', '-C', str(source), 'ls-tree', '-r', '--name-only',
                                     revision, '--', 'instances'], text=True).splitlines()
    records = {}
    for name in paths:
        relative = Path(name).relative_to('instances')
        destination = (INSTANCES / relative).resolve()
        if not destination.is_relative_to(INSTANCES.resolve()):
            raise ValueError(f'Unsafe instance path: {name}')
        data = subprocess.check_output(['git', '-C', str(source), 'show', f'{revision}:{name}'])
        if destination.exists():
            # Preserve the original Windows checkout bytes, including CRLF.
            if destination.read_bytes().replace(b'\r\n', b'\n') != data.replace(b'\r\n', b'\n'):
                raise ValueError(f'Existing dataset differs from pinned source: {destination}')
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        records[relative.as_posix()] = hashlib.sha256(destination.read_bytes()).hexdigest()
    if not records:
        raise ValueError('Pinned source contains no instances')
    manifest = {'source': lock['solver'], 'files': records}
    (INSTANCES.parent / 'source.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    license_text = subprocess.check_output(['git', '-C', str(source), 'show', f'{revision}:LICENSE.txt'])
    (INSTANCES.parent / 'LICENSE.txt').write_bytes(license_text)
    print(f'{len(records)} author data files verified at {INSTANCES}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', type=Path)
    args = parser.parse_args()
    if args.install:
        install_instances(args.install)
    else:
        print(INSTANCES)
