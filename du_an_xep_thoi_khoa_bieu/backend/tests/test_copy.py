"""Copy registry for the API and the React app: every key the new code reads exists in an
owner catalog (or the interim registry) with the placeholders the code supplies, and the
exported browser catalog is current and allow-listed."""
import ast
import re
from pathlib import Path

from backend import export_copy
from backend.app.domain.content_keys import CONTENT_FILES
from backend.app.domain.copytext import CONTENT_DIR, load_files, placeholders
from backend.app.domain.interim import INTERIM
from backend.app.errors import MESSAGE_KEYS

APP_DIR = Path(__file__).resolve().parents[2]
CONTENT, OWNERS = load_files(CONTENT_DIR)
FRONTEND = sorted((APP_DIR / 'frontend' / 'src').rglob('*.ts*'))
BACKEND = sorted((APP_DIR / 'backend' / 'app').rglob('*.py'))
# t('key', { a: 1 }) / t('key') in TSX and t('key', a=1) in Python
TS_CALL = re.compile(r"""\bt\(\s*'([a-z_]+(?:\.[A-Za-z_]+)+)'\s*(?:,\s*\{([^}]*)\})?""")
PY_CALL = re.compile(r"""\bt\(\s*'([a-z_]+(?:\.[A-Za-z_]+)+)'\s*((?:,\s*\w+=[^,)]+)*)""")


def text(key):
    return CONTENT.get(key, INTERIM.get(key))


def test_interim_is_retired_or_undelivered_only():
    assert all(key not in CONTENT for key in INTERIM), 'delivered keys must leave the interim registry'


def test_frontend_literal_keys_exist_with_placeholders():
    problems = []
    browser = export_copy.public_copy()
    for path in FRONTEND:
        for key, args in TS_CALL.findall(path.read_text(encoding='utf-8')):
            template = text(key)
            if template is None:
                problems.append((path.name, key, 'missing'))
                continue
            if key not in browser:
                problems.append((path.name, key, 'not exported to browser'))
            if '...' in (args or ''):
                continue  # spread objects: checked by the dynamic-family test below
            supplied = {part.split(':')[0].strip() for part in (args or '').split(',') if part.strip()}
            if placeholders(template) != frozenset(supplied):
                problems.append((path.name, key, sorted(placeholders(template)), sorted(supplied)))
    assert problems == []


def test_dynamic_key_families_exist():
    families = {
        'outcome.{}.title': ['NO_DATA', 'INPUT_INVALID', 'NOT_RUN', 'STALE', 'SYSTEM_ERROR', 'INVALID_RESULT', 'UNSAT',
                             'TIMEOUT', 'FEASIBLE_LOCAL', 'FEASIBLE_OPTIMAL', 'FEASIBLE_INCUMBENT'],
        'task.{}': ['fresh', 'repair'], 'task.{}.help': ['fresh', 'repair'],
        'screen.data.table.{}': ['sessions', 'rooms', 'availability', 'preferences', 'locks', 'outages', 'previous'],
        'suggest.family.{}': ['unlock', 'open_room', 'open_availability'],
        'suggest.status.{}': ['FEASIBLE', 'UNSAT', 'TIMEOUT'],
        'incident.source.{}': ['file', 'user'],
        'change.{}': ['added', 'removed', 'moved'],
        'screen.flow.status.{}': ['empty', 'invalid', 'baseline', 'pending', 'ready', 'running', 'result', 'stale', 'review', 'offline'],
        'screen.flow.route.{}': ['fresh', 'repair'],
    }
    for pattern, values in families.items():
        for value in values:
            assert text(pattern.format(value)) is not None, pattern.format(value)
    for state in families['outcome.{}.title']:
        assert text(f'outcome.{state}.meaning') and text(f'outcome.{state}.next')
    for key in ('data.summary', 'web.results.changes.summary', 'web.results.changes.costs'):
        assert text(key) is not None


def test_backend_keys_exist_with_placeholders():
    problems = []
    for path in BACKEND:
        # AST scan: exact keyword names even when values are nested calls (moved presenters).
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 't'
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                key = node.args[0].value
                template = text(key)
                supplied = {k.arg for k in node.keywords}
                if template is None or placeholders(template) != frozenset(supplied):
                    problems.append((path.name, key))
    for code, key in MESSAGE_KEYS.items():
        if text(key) is None:
            problems.append(('errors.py', key))
    assert problems == []


def test_new_namespaces_are_owned():
    owned = [ns for namespaces in CONTENT_FILES.values() for ns in namespaces]
    for prefix in ('api.error', 'web.data', 'web.setup', 'web.workspace', 'job', 'web.results', 'web.repair',
                   'diagnose'):
        assert prefix in owned


def test_exported_browser_catalog_is_current_and_allow_listed():
    assert export_copy.main(['--check']) == 0
    assert not any(key.startswith('error.') for key in export_copy.public_copy())
