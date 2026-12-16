"""Write the allow-listed public Vietnamese copy used by the React app.

Usage: python -m backend.export_copy  (writes frontend/src/copy/vi.json)

Only namespaces the browser renders are exported; server-only templates (input
diagnostics, report text) stay on the server and arrive already rendered.
"""
import json
import sys

from .app.config import APP_DIR
from .app.domain.copytext import public_catalog

PUBLIC_PREFIXES = (
    'app.', 'nav.', 'screen.', 'outcome.', 'view.', 'export.', 'settings.', 'task.', 'data.', 'run.', 'result.',
    'web.', 'job.', 'metric.', 'change.', 'incident.', 'suggest.', 'diagnose.', 'cancel.', 'api.error.',
    'explain.', 'previous.', 'ud2.',
)
TARGET = APP_DIR / 'frontend' / 'src' / 'copy' / 'vi.json'


def public_copy():
    return {k: v for k, v in public_catalog().items() if k.startswith(PUBLIC_PREFIXES)}


def render():
    return json.dumps(public_copy(), ensure_ascii=False, indent=1, sort_keys=True) + '\n'


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    text = render()
    if '--check' in argv:
        current = TARGET.read_text(encoding='utf-8') if TARGET.exists() else ''
        if current != text:
            print('vi.json is out of date; run python -m backend.export_copy')
            return 1
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text, encoding='utf-8')
    print(f'wrote {len(public_copy())} keys')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
