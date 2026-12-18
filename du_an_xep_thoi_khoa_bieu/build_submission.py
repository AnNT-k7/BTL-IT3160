"""Build a deterministic source ZIP and verify an extracted copy.

Final build requires --sources-stable after the coordinator's explicit gate.
Example: python build_submission.py --sources-stable --verify --python .venv/Scripts/python.exe
Use --install-deps for a newly created isolated venv, rather than claiming the
selected interpreter is a clean dependency installation.
"""

from data_paths import DATA_ROOT
import argparse
import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

APP = Path(__file__).resolve().parent
REPO = APP.parent
ARCHIVE_ROOT = 'BTL-IT3160'
SKIP_DIRS = {'.git', '.venv', 'venv', 'env', '__pycache__', '.pytest_cache',
             '.mypy_cache', '.ruff_cache', '.cache', '.streamlit', 'node_modules',
             'submission_build', '.idea', '.vscode'}
# .ts/.tsx/.css/.html/.mjs: React sources; .js: the built frontend/dist bundle (never .map sourcemaps).
EXTENSIONS = {'.py', '.md', '.txt', '.json', '.csv', '.svg', '.pdf', '.png', '.jpg', '.jpeg',
              '.ts', '.tsx', '.css', '.html', '.mjs', '.js', '.ectt'}
SECRET_NAMES = {'secrets', 'secret', 'credentials', 'credential', 'token', 'tokens',
                'password', 'passwords', 'id_rsa', 'id_ed25519'}


# Exactly these non-secret TOML files (the owners' copy catalogs) are packaged. The retired
# Streamlit .streamlit/config.toml allowance is gone: nothing under .streamlit is ever selected.
ALLOWED_CONTENT = re.compile(r'^du_an_xep_thoi_khoa_bieu/content/[a-z_]+\.vi\.toml$')
# Public documents under docs/ are selected only from this explicit list (root owns their content);
# docs/history (old Streamlit documents with private-coordination links) and docs/content stay out.
PUBLIC_DOCS = frozenset(f'docs/{name}.md' for name in ('ARCHITECTURE', 'BENCHMARK-LNS'))
# Referenced material distributed separately and unchanged (its hashed results embed host paths, so it
# cannot be filtered into this archive). Links into it are reported, never silently counted as bundled.
SEPARATE_DISTRIBUTIONS = ('algorithm-comparison/',)
# Internal coordination of the website and navigation redesigns and private notes never enter the public archive.
DENIED_PREFIXES = ('coordination/website-redesign/', 'coordination/navigation-redesign/',
                   'coordination/react-fastapi-migration/')


def private_path(relative):
    return (any(p.lower() == 'private' for p in relative.parts)
            or relative.name.upper().startswith('INTERNAL-TECHNICAL-NOTES')
            or relative.as_posix().startswith(DENIED_PREFIXES))


def allowed_toml(relative):
    return bool(ALLOWED_CONTENT.match(relative.as_posix()))


def excluded(relative):
    if private_path(relative):
        return True
    if allowed_toml(relative):
        return False
    parts = relative.parts
    return (any(p in SKIP_DIRS or p.startswith('.') for p in parts)
            or relative.stem.lower() in SECRET_NAMES
            or relative.name.lower().startswith(('.env', 'secrets.', 'credentials.'))
            or relative.suffix.lower() not in EXTENSIONS)


def collect_sources(repo):
    """Allow only root documents and application sources/data/results/tests."""
    files = {}
    for current, directories, names in os.walk(repo, followlinks=False):
        directory = Path(current)
        relative_dir = directory.relative_to(repo)
        directories[:] = sorted(d for d in directories if not excluded_dir(relative_dir / d)
                                 and not (directory / d).is_symlink())
        for name in sorted(names):
            path = directory / name
            relative = path.relative_to(repo)
            if path.is_symlink() or excluded(relative):
                continue
            if len(relative.parts) == 1:
                if path.suffix.lower() not in {'.md', '.pdf'}:
                    continue
            elif relative.parts[0] != 'du_an_xep_thoi_khoa_bieu':
                authorized_reference = relative.as_posix() in {
                    'Documents/L5-6-Tim_kiem_Thoa_man_rang_buoc.pdf',
                    'Documents/L4-Tim_kiem_heuristic.pdf'}
                coordination_document = relative.parts[0] == 'coordination' and (path.suffix.lower() == '.md'
                        or path.name in {'DOCUMENT_LINK_AUDIT.json', 'audit_document_links.py'})
                public_doc = relative.as_posix() in PUBLIC_DOCS
                if not authorized_reference and not coordination_document and not public_doc:
                    continue
            content = path.read_bytes()
            if re.search(rb'(?m)^-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----\r?$', content):
                raise ValueError(f'Private key marker in candidate file: {relative}')
            files[relative.as_posix()] = content
    # The workspace owns one data tree outside the source repository. Bundle only
    # application inputs and reproducibility evidence, under the same named root.
    shared = Path(repo).parent / 'data-collected'
    comparison_plan = Path(repo).parent / 'compar_algor.md'
    if comparison_plan.is_file():
        files['compar_algor.md'] = comparison_plan.read_bytes()
    if (shared / '08-cbctt-2026').is_dir():
        # Repository guides link to the common data classification even in a
        # self-contained web distribution; the large research datasets stay separate.
        classification = shared / 'classify-explain.md'
        if classification.is_file():
            files['data-collected/classify-explain.md'] = classification.read_bytes()
        # Stored data: the CB-CTT 2026 paper instances (web samples), the tightened variants and the
        # converted 2026.2 K71 set used by the tkb20262_k71 web sample.
        for branch in ('08-cbctt-2026', '09-cbctt-ta-protocol/tight', '10-tkb-20262-chuyen-doi/tkb-20262-tcntt-k71'):
            for current, directories, names in os.walk(shared / branch):
                directories[:] = [d for d in directories if d not in SKIP_DIRS
                                  and not d.startswith('.') and d not in {'packaging_preparation'}]
                for name in names:
                    path = Path(current) / name
                    relative = Path('data-collected') / path.relative_to(shared)
                    if not path.is_symlink() and path.suffix.lower() in EXTENSIONS and not private_path(relative):
                        files[relative.as_posix()] = path.read_bytes()
        for name, content in list(files.items()):
            if name.endswith('.md'):
                text = content.decode('utf-8-sig')
                old = '../../data-collected/' if name.startswith('du_an_xep_thoi_khoa_bieu/') else '../data-collected/'
                new = '../data-collected/' if name.startswith('du_an_xep_thoi_khoa_bieu/') else 'data-collected/'
                files[name] = text.replace(old, new).encode('utf-8')
    if 'compar_algor.md' in files:
        for name in list(files):
            if name.endswith('.md') and name.startswith('du_an_xep_thoi_khoa_bieu/'):
                files[name] = files[name].replace(b'../../compar_algor.md', b'../compar_algor.md')
    return dict(sorted(files.items()))


def excluded_dir(relative):
    if private_path(relative) or (relative.as_posix() + '/').startswith(DENIED_PREFIXES + SEPARATE_DISTRIBUTIONS):
        return True
    return any(part in SKIP_DIRS or part.startswith('.') for part in relative.parts)


def audit_document_references(files):
    """Resolve document file links against selected archive members, never host siblings."""
    records, pdf_errors = [], []
    def record(source, target, location):
        parsed = urlsplit(target)
        if parsed.scheme in ('http', 'https', 'mailto') or not parsed.path:
            return
        path = unquote(parsed.path)
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
        unsafe = bool(parsed.scheme or parsed.netloc or path.startswith(('/', '\\')) or '\\' in path
                      or resolved == '..' or resolved.startswith('../'))
        exists = not unsafe and (resolved in files or any(name.startswith(resolved.rstrip('/') + '/') for name in files))
        separate = not unsafe and not exists and (resolved + '/').startswith(SEPARATE_DISTRIBUTIONS)
        records.append({'source': source, 'target': target, 'location': location,
                        'resolved': resolved, 'inside_archive': not unsafe, 'bundled': exists,
                        'separate_distribution': separate})
    for name, content in files.items():
        if name.lower().endswith('.md'):
            text = content.decode('utf-8-sig')
            text = re.sub(r'(?ms)^```.*?^```[^\n]*', '', text)
            for match in re.finditer(r'!?\[[^\]]*\]\((<[^>]+>|[^)]+)\)', text):
                record(name, match[1].strip('<>'), 'Markdown')
    pdf_files = [name for name in files if name.lower().endswith('.pdf')]
    try:
        import io
        from pypdf import PdfReader
    except ImportError:
        pdf_errors = [{'error': 'pypdf unavailable; PDF annotation links not checked'}] if pdf_files else []
    else:
        for name in pdf_files:
            try:
                for number, page in enumerate(PdfReader(io.BytesIO(files[name])).pages, 1):
                    for reference in page.get('/Annots', []):
                        annotation = reference.get_object()
                        action = annotation.get('/A')
                        if not action:
                            continue
                        action = action.get_object()
                        target = action.get('/URI') if action.get('/S') == '/URI' else action.get('/F')
                        if isinstance(target, dict):
                            target = target.get('/UF', target.get('/F'))
                        if target:
                            record(name, str(target), f'PDF page {number}')
            except Exception as exc:
                pdf_errors.append({'source': name, 'error': f'{type(exc).__name__}: {exc}'})
    return {'local_references': records,
            'unresolved': [r for r in records if not r['bundled'] and not r['separate_distribution']],
            'separate_distribution_links': [r for r in records if r['separate_distribution']],
            'pdf_files_scanned': len(pdf_files), 'pdf_scan_errors': pdf_errors}


def build_archive(repo, output):
    files = collect_sources(repo)
    if not files:
        raise ValueError('No source files selected')
    manifest = {'format': 1, 'archive_root': ARCHIVE_ROOT,
                'files': {name: {'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content)}
                          for name, content in files.items()}}
    files['SUBMISSION_MANIFEST.json'] = (json.dumps(manifest, sort_keys=True, indent=2) + '\n').encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, content in sorted(files.items()):
            entry = zipfile.ZipInfo(f'{ARCHIVE_ROOT}/{name}', (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, content, compresslevel=9)
    return manifest


def extract_verified(archive_path, destination):
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError('Duplicate archive path')
        for name in names:
            path = PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name or path.parts[0] != ARCHIVE_ROOT:
                raise ValueError('Unsafe archive path')
            mode = archive.getinfo(name).external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ValueError('Archive contains symlink')
        archive.extractall(destination)
    repo = destination / ARCHIVE_ROOT
    manifest = json.loads((repo / 'SUBMISSION_MANIFEST.json').read_text(encoding='utf-8'))
    expected_names = {f'{ARCHIVE_ROOT}/{name}' for name in manifest['files']} | {f'{ARCHIVE_ROOT}/SUBMISSION_MANIFEST.json'}
    if set(names) != expected_names:
        raise ValueError('Archive and manifest membership differ')
    for name, expected in manifest['files'].items():
        content = (repo / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != expected['sha256'] or len(content) != expected['bytes']:
            raise ValueError(f'Source hash mismatch: {name}')
    return repo


# Positive proof that the retired Streamlit interface is gone (no skip counts as a UI run).
NO_STREAMLIT_PROBE = r'''
import ast, importlib.util, pathlib, re, sys
root = pathlib.Path('.')
gone = [p for p in ('app.py', 'timetable_ui', '.streamlit') if (root / p).exists()]
assert not gone, f'retired UI paths present: {gone}'
for name in ('requirements.txt', 'requirements-dev.txt'):
    assert not re.search(r'(?im)^\s*streamlit\b', (root / name).read_text(encoding='utf-8')), name
imports = []
for path in root.rglob('*.py'):
    if any(part in ('.venv', 'node_modules', 'results') for part in path.parts):
        continue
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
            [node.module or ''] if isinstance(node, ast.ImportFrom) else []
        imports += [f'{path}: {n}' for n in names if n.split('.')[0] in ('streamlit', 'timetable_ui')]
assert not imports, imports
import run_app, backend.app.main, backend.app.jobs.worker
backend.app.main.create_app()
assert not [m for m in sys.modules if m.split('.')[0] in ('streamlit', 'timetable_ui')]
print('no-streamlit: paths, requirements, imports and loaded modules clean;',
      'streamlit installed in this interpreter:', importlib.util.find_spec('streamlit') is not None)
if '--clean-env' in sys.argv:
    assert importlib.util.find_spec('streamlit') is None, 'streamlit present in the clean install'
'''

# Starts the extracted built launcher (python run_app.py --port N), checks the built page and the
# API on loopback, then stops the whole process tree.
LAUNCH_PROBE = r'''
import os, socket, subprocess, sys, time, urllib.request
with socket.socket() as sock:
    sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
env = dict(os.environ, PYTHONIOENCODING='cp1252')
process = subprocess.Popen([sys.executable, 'run_app.py', '--port', str(port)], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=env)
try:
    line = process.stdout.readline().decode('utf-8')
    assert line.startswith(f'Mở http://127.0.0.1:{port} trong trình duyệt'), line
    deadline = time.time() + 30
    while True:
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=2) as response:
                assert response.status == 200
            break
        except OSError:
            if time.time() > deadline or process.poll() is not None:
                raise
            time.sleep(0.2)
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=5) as response:
        page = response.read().decode('utf-8')
    assert response.status == 200 and '<div id="root"' in page and '/assets/' in page, page[:200]
    print('launcher served built page and API on 127.0.0.1:%d' % port)
finally:
    if os.name == 'nt':
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(process.pid)], capture_output=True, check=False)
    else:
        process.terminate()
    process.wait(15)
'''


def verify_archive(archive_path, python, install_deps=False):
    report = {'archive_sha256': hashlib.sha256(archive_path.read_bytes()).hexdigest(),
              'dependency_environment': 'new isolated venv with requirements install' if install_deps
              else 'selected existing interpreter; extracted directory only', 'checks': []}
    with tempfile.TemporaryDirectory(prefix='it3160_submission_') as temporary:
        directory = Path(temporary)
        repo = extract_verified(archive_path, directory)
        app = repo / 'du_an_xep_thoi_khoa_bieu'
        archive_data = repo / 'data-collected'
        report['manifest_files'] = len(json.loads((repo / 'SUBMISSION_MANIFEST.json').read_text())['files'])
        members = json.loads((repo / 'SUBMISSION_MANIFEST.json').read_text())['files']
        report['document_links'] = audit_document_references({name: (repo / name).read_bytes() for name in members})
        python = str(Path(python).resolve())
        environment = dict(os.environ)
        for key in list(environment):
            if key.startswith('PYTHON'):
                del environment[key]
        def run(name, arguments, expected=0, timeout=180, program=None, cwd=None):
            command = [*program, *arguments] if program else [python, '-B', '-s', '-X', 'utf8', *arguments]
            cwd = cwd or app
            try:
                result = subprocess.run(command, cwd=cwd, env=environment, capture_output=True,
                                        text=True, encoding='utf-8', errors='replace', timeout=timeout)
                item = {'name': name, 'command': command, 'cwd': str(cwd), 'expected_exit': expected, 'exit': result.returncode,
                        'stdout': result.stdout, 'stderr': result.stderr, 'passed': result.returncode == expected}
            except (subprocess.TimeoutExpired, OSError) as exc:
                item = {'name': name, 'command': command, 'passed': False, 'error': str(exc)}
            report['checks'].append(item)
            return item
        if install_deps:
            environment_dir = directory / 'verification_venv'
            if not run('create isolated venv', ['-m', 'venv', str(environment_dir)])['passed']:
                report['passed'] = False
                return report
            python = str(environment_dir / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python'))
            if not run('install requirements', ['-m', 'pip', 'install', '-r', 'requirements-dev.txt',
                       '--timeout', '15', '--retries', '0', '--only-binary=:all:'], timeout=600)['passed']:
                report['passed'] = False
                return report
        run('interpreter', ['-c', 'import sys; print(sys.version); print(sys.executable)'])
        run('dependency consistency', ['-m', 'pip', 'check'])
        run('installed package versions', ['-m', 'pip', 'freeze'])
        paper_instance = str(archive_data / '08-cbctt-2026/instances/comp/comp01.ectt')
        run('CLI solve', ['-m', 'timetable_ai', 'solve', '--data', paper_instance, '--time-limit', '20', '--output', 'solve.csv'])
        run('verify CLI exports', ['-c', "from pathlib import Path; from timetable_ai.cbctt import load_cbctt; "
             "from timetable_ai.core import import_csv,validate_schedule; "
             f"p=load_cbctt({paper_instance!r}); assert not validate_schedule(p,import_csv(Path('solve.csv').read_text())); "
             "print('ok')"])
        run('CLI missing data', ['-m', 'timetable_ai', 'solve', '--data', str(archive_data / 'DOES_NOT_EXIST')], expected=2)
        # an infeasible input built in memory by the test helper (no stored generated data)
        run('write UNSAT input', ['-c', "import sys; sys.path.insert(0,'tests'); from pathlib import Path; "
             "from support import csv_files; d=Path('unsat_input'); d.mkdir(exist_ok=True); "
             "[(d/n).write_text(t, encoding='utf-8') for n,t in csv_files(overload=True).items()]"])
        run('CLI UNSAT', ['-m', 'timetable_ai', 'solve', '--data', 'unsat_input'], expected=3)
        run('CLI timeout', ['-m', 'timetable_ai', 'solve', '--data', paper_instance, '--time-limit', '0'], expected=4)
        run('unittest extracted tree', ['-m', 'unittest', 'discover', '-s', 'tests', '-v'])
        run('API app factory', ['-c', 'from backend.app.main import create_app; print(len(create_app().routes))'])
        run('built frontend present', ['-c', "from pathlib import Path; d=Path('frontend/dist'); "
             "assert (d/'index.html').is_file() and not list(d.rglob('*.map'))"])
        run('no Streamlit (paths, requirements, imports, loaded modules)',
            ['-c', NO_STREAMLIT_PROBE, *(['--clean-env'] if install_deps else [])])
        run('backend tests', ['-m', 'pytest', 'backend/tests', '-q', '-p', 'no:cacheprovider'], timeout=600)
        run('extracted launcher serves built UI and API', ['-c', LAUNCH_PROBE], timeout=120)
        # The React sources are rebuilt and tested from the extracted tree (a dist that merely exists
        # is never counted as a UI run). A missing npm is a failed check, not a skip.
        npm = shutil.which('npm')
        frontend = app / 'frontend'
        if npm is None:
            report['checks'].append({'name': 'frontend toolchain', 'passed': False, 'error': 'npm not found'})
        else:
            for name, arguments, timeout in (('frontend clean install', ['ci', '--no-audit', '--no-fund'], 900),
                                             ('frontend typecheck', ['run', 'typecheck'], 300),
                                             ('frontend unit tests', ['run', 'test'], 600),
                                             ('frontend production build', ['run', 'build'], 600)):
                if not run(name, arguments, timeout=timeout, program=[npm], cwd=frontend)['passed']:
                    break
            else:
                run('rebuilt frontend has no sourcemaps', ['-c', "from pathlib import Path; d=Path('frontend/dist'); "
                     "assert (d/'index.html').is_file() and not list(d.rglob('*.map'))"])
        report['passed'] = all(item['passed'] for item in report['checks'])
        # A PDF that could not be scanned for annotation links (including a missing pypdf) fails verification.
        report['passed'] = (report['passed'] and not report['document_links']['unresolved']
                            and not report['document_links']['pdf_scan_errors'])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources-stable', action='store_true', help='explicit coordinator/core stability gate received')
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--install-deps', action='store_true')
    parser.add_argument('--python', default=sys.executable)
    parser.add_argument('--output', type=Path, default=(DATA_ROOT / '05-results/submission_build/submission.zip'))
    args = parser.parse_args()
    if not args.sources_stable:
        parser.error('Final packaging requires explicit --sources-stable confirmation')
    if args.install_deps and not args.verify:
        parser.error('--install-deps requires --verify')
    output = args.output.resolve()
    if output.exists():
        parser.error('Output already exists; choose a new path to preserve the previous package')
    manifest = build_archive(REPO, output)
    print(f'Built {output} with {len(manifest["files"])} hashed source files')
    if args.verify:
        report = verify_archive(output, args.python, args.install_deps)
        report_path = output.with_suffix('.verification.json')
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
        print(f'Extracted verification passed={report["passed"]}; report: {report_path}')
        return 0 if report['passed'] else 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
