"""Encode -> solve -> decode: the only way the CLI and the web app run the solver.

1. ``encoding.build_catalog`` numbers the original records and builds the integer-only
   problem; user options typed with original names are resolved and encoded.
2. ``lns.solve`` runs on that problem; it never sees a name and does not import this
   module or the presenter.
3. The results are decoded with the same Catalog: assignments back to original codes
   (for validation and the importable CSV), ``ScheduleView`` for display, messages with
   original names.
"""
from __future__ import annotations

from .core import Problem
from .encoding import Catalog, build_catalog, resolve_constraints
from .lns import Constraints, SolveOptions, solve as solve_ids
from .presenter import schedule_view


def prepare(problem: Problem, constraints=None) -> tuple[Catalog, Constraints]:
    """Catalog plus validated constraints (original names). ``constraints``: dict as typed by
    users, an already validated ``Constraints`` with original names, or None."""
    catalog = build_catalog(problem)
    if isinstance(constraints, Constraints):
        cons = constraints.validated(problem)
    else:
        cons = resolve_constraints(catalog, constraints)
    return catalog, cons


def solve(problem: Problem, constraints=None, options: SolveOptions | None = None, should_stop=None,
          catalog: Catalog | None = None) -> dict:
    """Same result keys as ``lns.solve``, but every value is in original text:

    - ``schedules[i]['assignment']``: {session code: Slot(day name, period, room code)};
    - ``schedules[i]['sections']``: {"course/group": class code};
    - ``schedules[i]['view']``: ``ScheduleView``;
    - ``findings``: messages naming courses, classes, teachers, rooms as in the input.
    """
    if catalog is None:
        catalog, cons = prepare(problem, constraints)
    else:
        cons = constraints if isinstance(constraints, Constraints) else resolve_constraints(catalog, constraints)
    result = solve_ids(catalog.encoded, catalog.encode_constraints(cons), options, should_stop)
    schedules = []
    for rank, item in enumerate(result['schedules'], 1):
        view = schedule_view(catalog, item['assignment'], rank=rank, cost=item['cost'], parts=item['parts'],
                             stats=item['stats'], sections=item['sections'])
        schedules.append({
            'rank': rank, 'cost': item['cost'], 'parts': item['parts'], 'stats': item['stats'],
            'assignment': catalog.decode_assignment(item['assignment']),
            'sections': {f'{c.course_code}/{c.group}': c.class_code for c in view.chosen_classes},
            'view': view,
        })
    return {
        'status': result['status'],
        'schedules': schedules,
        'assignment': schedules[0]['assignment'] if schedules else None,
        'score': result['score'],
        'findings': [catalog.decode_finding(f) for f in result['findings']],
        'stats': result['stats'],
        'elapsed_seconds': result['elapsed_seconds'],
        'constraints': cons,
    }
