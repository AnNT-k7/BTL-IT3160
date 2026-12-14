"""The one loader for user-facing Vietnamese copy (server side and exported catalog).

Content lives in flat quoted-key TOML files owned by the content writers
(``content/input.vi.toml``, ``content/results.vi.toml``). They are parsed with the
standard-library ``tomllib`` (data only, never executed). ``t(key, **kw)`` formats a
string with named placeholders only; catalog texts win over ``INTERIM`` texts.

Strict mode (tests, or ``TIMETABLE_COPY_STRICT=1``) raises on a missing key or a
placeholder mismatch. In normal use a safe neutral fallback is returned and only an
event code is logged: never the key name, a module name or a path.
"""
import logging
import os
import string
import tomllib
from functools import lru_cache
from pathlib import Path

from .content_keys import CONTENT_FILES
from .interim import INTERIM

CONTENT_DIR = Path(__file__).resolve().parents[3] / 'content'
FALLBACK = '…'
_log = logging.getLogger('timetable_api.copy')
_strict = os.environ.get('TIMETABLE_COPY_STRICT') == '1'


class CopyError(KeyError):
    pass


def set_strict(value):
    global _strict
    _strict = bool(value)


def placeholders(template_text):
    """Named placeholders of a template; positional or attribute fields are rejected."""
    names = set()
    for _, field, _, _ in string.Formatter().parse(template_text):
        if field is None:
            continue
        if not field.isidentifier():
            raise CopyError('placeholder must be a plain name')
        names.add(field)
    return frozenset(names)


def load_files(directory=None):
    """Return ({key: text}, {key: owner file}); duplicate keys across files are an error."""
    directory = Path(directory) if directory else CONTENT_DIR
    merged, owners = {}, {}
    for name in CONTENT_FILES:
        path = directory / name
        if not path.is_file():
            continue
        with path.open('rb') as stream:
            data = tomllib.load(stream)
        for key, value in data.items():
            if not isinstance(value, str):
                raise CopyError(f'non-string content value in {name}')
            if key in merged:
                raise CopyError(f'duplicate content key across files: {key}')
            merged[key] = value
            owners[key] = name
    return merged, owners


@lru_cache(maxsize=1)
def catalog():
    try:
        return load_files()[0]
    except (OSError, tomllib.TOMLDecodeError, CopyError):
        if _strict:
            raise
        _log.error('event=copy_load_failed')
        return {}


def template(key):
    text = catalog().get(key)
    if text is None:
        text = INTERIM.get(key)
    if text is None:
        if _strict:
            raise CopyError(key)
        _log.warning('event=copy_missing')
    return text


def t(key, **values):
    text = template(key)
    if text is None:
        return FALLBACK
    try:
        expected = placeholders(text)
        if expected != set(values):
            raise CopyError('placeholder mismatch')
        return text.format(**{name: values[name] for name in expected})
    except (CopyError, ValueError, KeyError, IndexError):
        if _strict:
            raise
        _log.warning('event=copy_format_failed')
        return FALLBACK


def public_catalog():
    """Every UI text the browser may show: both catalogs plus interim keys.

    The catalogs contain only public Vietnamese UI copy (no internal notes), so all
    of their keys are exported; catalog texts override interim texts.
    """
    merged = dict(INTERIM)
    merged.update(catalog())
    return dict(sorted(merged.items()))
