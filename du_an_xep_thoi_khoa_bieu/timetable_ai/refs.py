"""Entity references inside human-readable messages.

Messages produced while solving (infeasibility proofs, evidence, slot explanations) name
sessions, courses, teachers, rooms, ... The solver works on integer IDs, so it must not
format those names itself: it writes a *token* ``⟦kind:value⟧`` and the presenter replaces
each token with the original text from the Catalog (``Catalog.render``).

Kinds: ``s`` session, ``c`` course, ``t`` teacher, ``g`` student group, ``q`` curriculum,
``r`` room, ``d`` day, ``x`` section (class code), ``y`` room type.

``plain`` renders a reference directly (used when a message is built for an un-encoded
problem, e.g. by tests or by the loader); ``render`` turns tokens back into text.
"""
from __future__ import annotations

import re

KINDS = ('s', 'c', 't', 'g', 'q', 'r', 'd', 'x', 'y')
TOKEN = re.compile(r'⟦([a-z]):([^⟦⟧]*)⟧')


def token(kind: str, value) -> str:
    if kind not in KINDS:
        raise ValueError(f'unknown reference kind {kind!r}')
    return f'⟦{kind}:{value}⟧'


def plain(kind: str, value) -> str:
    return str(value)


def render(text: str, resolve=None) -> str:
    """Replace every token by ``resolve(kind, value_text)`` (default: the value itself)."""
    if resolve is None:
        return TOKEN.sub(lambda m: m.group(2), text)
    return TOKEN.sub(lambda m: resolve(m.group(1), m.group(2)), text)


def has_tokens(text: str) -> bool:
    return bool(TOKEN.search(text))
