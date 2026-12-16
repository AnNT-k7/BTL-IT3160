"""Pure workspace-state helpers: edit overlay, run fingerprints, numeric proof policy,
run configuration and the header readiness status.

Edits are an overlay on the immutable base data; each run's result stores the
fingerprint of the inputs that produced it so stale results are never shown as
current. Moved unchanged from the retired ``timetable_ui.state`` / ``timetable_ui.nav``
(widget-key draft helpers were Streamlit-only and are replaced by the React draft
model in ``frontend/src/app/drafts.ts``).
"""
from dataclasses import replace

FRESH, REPAIR = 'fresh', 'repair'
# Fingerprint parts that describe the data (not the run settings); used to tell
# whether a schedule produced earlier still refers to the current conditions.
DATA_PARTS = ('source', 'availability', 'size', 'outages', 'locks')


def slot_tuple(slot):
    return (slot.day, slot.period, slot.room_id)


def assignment_key(assignment):
    return tuple(sorted((sid, slot_tuple(slot)) for sid, slot in assignment.items())) if assignment else None


def empty_edits(base):
    return {'availability': {}, 'size': {}, 'outages_added': set(), 'outages_removed': set(),
            'locks': dict(base.locked_sessions)}


def build_problem(base, edits):
    """Apply recorded edits to a fresh copy of the base data; never mutates ``base``."""
    sessions = [replace(s, size=edits['size'].get(s.session_id, s.size)) for s in base.sessions]
    outages = (set(base.room_unavailability) - edits['outages_removed']) | edits['outages_added']
    return replace(base, sessions=sessions, availability={**base.availability, **edits['availability']},
                   preferences=dict(base.preferences), weights=dict(base.weights),
                   late_periods=None if base.late_periods is None else set(base.late_periods),
                   room_unavailability=outages, locked_sessions=dict(edits['locks']))


def fingerprint(signature, mode, problem, previous, settings):
    """Everything that determines a run's output; differences explain staleness."""
    parts = {
        'source': signature,
        'mode': mode,
        'availability': tuple(sorted(problem.availability.items())),
        'size': tuple((s.session_id, s.size) for s in problem.sessions),
        'outages': tuple(sorted(problem.room_unavailability)),
        'locks': assignment_key(problem.locked_sessions),
        'weights': tuple(sorted(problem.weights.items())),
        'settings': settings,
    }
    if mode == REPAIR:
        parts['previous'] = assignment_key(previous)
    return parts


def stale_parts(entry, current):
    if not entry:
        return []
    return [name for name in current if entry['fingerprint'].get(name) != current[name]]


def data_matches(entry, signature, problem):
    """True when a stored result was produced from the current data and conditions."""
    if not entry:
        return False
    current = fingerprint(signature, None, problem, None, None)
    return all(entry['fingerprint'].get(name) == current[name] for name in DATA_PARTS)


def edit_count(edits, base):
    return (len(edits['availability']) + len(edits['size']) + len(edits['outages_added'])
            + len(edits['outages_removed']) + len(set(edits['locks'].items()) ^ set(base.locked_sessions.items())))


def describe_adjustment(problem, candidate):
    """Structured diff between the current problem and a proposal's candidate copy."""
    return {'unlock': sorted(problem.locked_sessions.keys() - candidate.locked_sessions.keys()),
            'open_room': sorted(problem.room_unavailability - candidate.room_unavailability),
            'open_availability': sorted(key for key, value in candidate.availability.items()
                                        if value and not problem.availability.get(key, False))}


def apply_adjustment(edits, diff):
    for sid in diff['unlock']:
        edits['locks'].pop(sid, None)
    for key in diff['open_room']:
        if key in edits['outages_added']:
            edits['outages_added'].discard(key)
        else:
            edits['outages_removed'].add(key)
    for key in diff['open_availability']:
        edits['availability'][key] = True


EXACT_LIMIT = 2 ** 53


def _integral(value):
    try:
        return float(value).is_integer() and value >= 0
    except (TypeError, ValueError, OverflowError):
        return False


def numeric_proof_applicable(problem, costs):
    """Whether the repair optimality proof carries over exactly to the numbers shown.

    The repair objective (moved sessions, change cost, weighted utility) is compared
    as floating-point sums, including partial sums used for pruning. With
    non-negative integer weights/costs whose largest possible totals stay below
    2**53, every such sum is an exact integer, so the backend's proof is exact.
    Conservative upper bounds (independent review finding 1):
      change cost  <= sessions x (day + period + room)
      late         <= sum of durations x late weight
      preference   <= sum of durations x max preference value x preference weight
      gaps         <= groups x days x periods_per_day x gap weight
    Anything else is presented as valid but unconfirmed (never as a timeout).
    """
    weights = problem.weights
    costs = costs or {}
    values = [weights.get(k, 1.0) for k in ('late_periods', 'student_gaps', 'preference_penalty')]
    values += list(costs.values())
    if not all(_integral(v) for v in values) or not all(_integral(v) for v in problem.preferences.values()):
        return False
    durations = sum(s.duration for s in problem.sessions)
    max_preference = max(problem.preferences.values(), default=0)
    groups = len({s.group_id for s in problem.sessions})
    change_bound = len(problem.sessions) * int(sum(costs.values()))
    utility_bound = (durations * int(weights.get('late_periods', 1.0))
                     + durations * int(max_preference) * int(weights.get('preference_penalty', 1.0))
                     + groups * len(problem.days) * problem.periods_per_day * int(weights.get('student_gaps', 1.0)))
    return change_bound < EXACT_LIMIT and utility_bound < EXACT_LIMIT


# ---------------------------------------------------------------- run configuration

WEIGHT_KEYS = ('late_periods', 'student_gaps', 'preference_penalty')
COST_KEYS = ('day', 'period', 'room')
COST_DEFAULTS = {'day': 3.0, 'period': 2.0, 'room': 1.0}
RUN_MAX, IMPROVE_MAX, WEIGHT_MAX = 60.0, 10.0, 100.0
IMPROVE_DEFAULT = 2.0


def settings_defaults(base):
    """The single default table for every solver setting of one dataset.

    Keys are the persisted setting names (``w_*``) that ``run_config`` reads, so the
    effective configuration (and therefore the fingerprint) has one default source.
    """
    limit = min(float(base.time_limit_seconds), RUN_MAX)
    defaults = {f'w_weight_{key}': min(float(base.weights.get(key, 1.0)), WEIGHT_MAX) for key in WEIGHT_KEYS}
    defaults.update({'w_limit': limit, 'w_optimize': True, 'w_opt_limit': IMPROVE_DEFAULT, 'w_repair_limit': limit})
    defaults.update({f'w_cost_{key}': value for key, value in COST_DEFAULTS.items()})
    return defaults


def run_config(mode, base, values):
    """Effective solver configuration from persisted setting values (any mapping)."""
    defaults = settings_defaults(base)

    def value(key):
        return values.get(key, defaults[key]) if hasattr(values, 'get') else defaults[key]

    weights = {key: float(value(f'w_weight_{key}')) for key in WEIGHT_KEYS}
    if mode == FRESH:
        limit, optimize = float(value('w_limit')), bool(value('w_optimize'))
        extra = float(value('w_opt_limit')) if optimize else None
        return {'mode': mode, 'weights': weights, 'limit': limit, 'optimize': optimize, 'extra': extra,
                'costs': None, 'settings': ('enhanced', limit, optimize, extra)}
    limit = float(value('w_repair_limit'))
    costs = {key: float(value(f'w_cost_{key}')) for key in COST_KEYS}
    return {'mode': mode, 'weights': weights, 'limit': limit, 'optimize': False, 'extra': None, 'costs': costs,
            'settings': (limit, tuple(sorted(costs.items())))}


# ---------------------------------------------------------------- readiness status

STATUSES = ('NO_DATA', 'INPUT_INVALID', 'READY', 'RESULT', 'STALE', 'ERROR', 'DRAFTS', 'BASELINE')


def workspace_status(data_status, *, error=False, drafts=False, has_result=False, stale=False, baseline=True):
    """One readiness word for the header; data problems take precedence over everything else.

    READY means the selected task can actually be run now: valid data, no unapplied
    drafts and, for a repair, a chosen old schedule (``baseline``).
    """
    if data_status in ('NO_DATA', 'INPUT_INVALID'):
        return data_status
    if error:
        return 'ERROR'
    if drafts:
        return 'DRAFTS'
    if has_result and not stale:
        return 'RESULT'
    if not baseline:
        return 'BASELINE'
    return 'STALE' if has_result else 'READY'
