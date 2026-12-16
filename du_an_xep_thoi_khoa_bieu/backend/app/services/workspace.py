"""Authoritative in-memory workspaces: data candidate, edits, settings, baseline,
fingerprints, jobs and validated results.

Ports the legacy app.py orchestration (load_candidate/reset_for_source, edit
callbacks, run/store, baseline sources, suggestions apply, adopt) onto explicit
revisioned mutations. Pure helpers come from ``backend.app.domain.state``/``presenters``.
"""
import hashlib
import json
import secrets
import threading
import time
from dataclasses import dataclass, field

from timetable_ai.core import Slot, import_csv, validate_schedule

from ..config import Limits
from ..domain.state import (FRESH, REPAIR, apply_adjustment, build_problem, data_matches, edit_count, empty_edits,
                            fingerprint, run_config, settings_defaults, stale_parts)
from ..domain.state import workspace_status as status
from ..domain.uploads import MAX_TOTAL_BYTES, merge_batch
from ..errors import ApiError
from . import dataset

WEIGHT_KEYS = ('late_periods', 'student_gaps', 'preference_penalty')
COST_KEYS = ('day', 'period', 'room')
BASELINE_LABELS = {'dataset': 'previous.source.dataset', 'fresh_result': 'previous.source.fresh',
                   'repair_result': 'previous.source.repair', 'upload': 'previous.source.upload'}


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=list,
                                     ensure_ascii=False).encode('utf-8')).hexdigest()


def slot_dto(slot):
    return None if slot is None else {'day': slot.day, 'start_period': slot.period, 'room_id': slot.room_id}


@dataclass
class ResultEntry:
    result_id: str
    mode: str
    job_id: str
    generation: int
    parts: dict
    fingerprint: str
    signature: str
    problem: object
    previous: dict | None
    costs: dict | None
    result: dict          # normalized child output with Slot assignment
    elapsed: float
    invalid: bool = False
    reference: str | None = None
    created: float = field(default_factory=time.time)
    suggestions: dict | None = None   # {'job_id', 'status', 'items': [...]} once requested
    diagnosis: dict | None = None     # {'job_id', 'status', 'messages': [...]} once requested


@dataclass
class Workspace:
    id: str
    token: str
    epoch: str
    limits: Limits
    revision: int = 1
    mode: str = FRESH
    source: str | None = None
    upload_cache: dict = field(default_factory=dict)
    upload_problems: list = field(default_factory=list)
    candidate: dict = field(default_factory=lambda: {'status': 'NO_DATA', 'issues': []})
    base: object = None
    signature: str | None = None
    data_generation: int = 0  # bumps whenever a different dataset is committed
    dataset_previous: str | None = None
    edits: dict | None = None
    settings: dict = field(default_factory=dict)
    baseline: dict = field(default_factory=lambda: {'assignment': None, 'source': None, 'stale': False,
                                                    'rejected': False})
    baseline_diagnosis: dict | None = None
    results: dict = field(default_factory=dict)
    run_error: dict = field(default_factory=dict)
    generation: dict = field(default_factory=lambda: {FRESH: 0, REPAIR: 0})
    active_job: object = None
    jobs: dict = field(default_factory=dict)
    keys: dict = field(default_factory=dict)
    reset_notice: bool = False
    created: float = field(default_factory=time.time)
    touched: float = field(default_factory=time.time)
    lock: threading.RLock = field(default_factory=threading.RLock)

    # ------------------------------------------------------------ derived inputs
    @property
    def ready(self):
        return self.candidate['status'] == 'READY' and self.base is not None

    def bytes_held(self):
        return sum(len(v.encode('utf-8')) for v in self.upload_cache.values())

    def config(self, mode):
        return run_config(mode, self.base, self.settings)

    def effective_problem(self, mode=None):
        problem = build_problem(self.base, self.edits)
        problem.weights.update(self.config(mode or self.mode)['weights'])
        return problem

    def previous_for(self, mode):
        return self.baseline['assignment'] if mode == REPAIR else None

    def parts(self, mode):
        problem = self.effective_problem(mode)
        return fingerprint(self.signature, mode, problem, self.previous_for(mode), self.config(mode)['settings'])

    def fingerprints(self):
        if not self.ready:
            return {FRESH: None, REPAIR: None}
        return {mode: canonical_hash(self.parts(mode)) for mode in (FRESH, REPAIR)}

    def bump(self):
        self.revision += 1
        self.touched = time.time()
        self.reset_notice = False


class WorkspaceStore:
    def __init__(self, limits: Limits, epoch: str):
        self.limits = limits
        self.epoch = epoch
        # Lock order everywhere: a workspace lock may be held while taking this store lock,
        # never the reverse. Retained upload bytes are accounted here per workspace id, so the
        # global cap is checked and committed atomically.
        self.lock = threading.Lock()
        self.by_token = {}
        self.by_id = {}
        self.held = {}

    # ------------------------------------------------------------ lifecycle
    def create(self, active_ids=()):
        with self.lock:
            if len(self.by_token) >= self.limits.max_workspaces:
                idle = [w for w in self.by_token.values() if w.active_job is None]
                if not idle:
                    raise ApiError(503, 'capacity')
                victim = min(idle, key=lambda w: w.touched)
                self._drop_locked(victim)
            workspace = Workspace(id=secrets.token_hex(8), token=secrets.token_urlsafe(32), epoch=self.epoch,
                                  limits=self.limits)
            self.by_token[workspace.token] = workspace
            self.by_id[workspace.id] = workspace
            return workspace

    def find(self, token):
        if not token or len(token) > 128:
            raise ApiError(404, 'workspace_expired')
        with self.lock:
            workspace = self.by_token.get(token)
        if workspace is None:
            raise ApiError(404, 'workspace_expired')
        return workspace

    def _drop_locked(self, workspace):
        self.by_token.pop(workspace.token, None)
        self.by_id.pop(workspace.id, None)
        self.held.pop(workspace.id, None)

    def drop(self, workspace):
        with self.lock:
            self._drop_locked(workspace)

    def all(self):
        with self.lock:
            return list(self.by_token.values())

    def global_bytes(self):
        with self.lock:
            return sum(self.held.values())

    def reserve_bytes(self, workspace, total):
        """Atomically set this workspace's retained bytes to ``total``. Growth past the global cap
        is refused (503) with nothing committed. The caller holds ``workspace.lock``."""
        with self.lock:
            if self.by_id.get(workspace.id) is not workspace:
                raise ApiError(404, 'workspace_expired')
            current = self.held.get(workspace.id, 0)
            if total > current and sum(self.held.values()) - current + total > self.limits.max_global_bytes:
                raise ApiError(503, 'capacity')
            self.held[workspace.id] = total

    def release_bytes(self, workspace, total):
        """Record a decrease (file removal/clear); never re-adds a dropped workspace."""
        with self.lock:
            if self.by_id.get(workspace.id) is workspace:
                self.held[workspace.id] = min(total, self.held.get(workspace.id, 0))

    def drop_if_expired(self, workspace, now):
        """Re-check expiry under the workspace lock (order: workspace, then store) and drop."""
        with workspace.lock:
            if workspace.active_job is None and now - workspace.touched > self.limits.workspace_ttl:
                self.drop(workspace)
                return True
        return False

    def expired(self, now=None):
        now = now or time.time()
        return [w for w in self.all() if w.active_job is None and now - w.touched > self.limits.workspace_ttl]


# ---------------------------------------------------------------- revision guard

def check_revision(workspace, if_match):
    if if_match is None:
        raise ApiError(428, 'revision_required')
    value = if_match.strip()
    if value.startswith('W/'):
        value = value[2:]
    value = value.strip('"')
    if not value.isdigit() or int(value) != workspace.revision:
        raise ApiError(409, 'revision_conflict', extra={'revision': workspace.revision})


# ---------------------------------------------------------------- data candidate

def reset_for_source(workspace, evaluation):
    had_work = bool(workspace.results) or (
        workspace.edits is not None and workspace.base is not None and edit_count(workspace.edits, workspace.base) > 0)
    notice = workspace.signature is not None and had_work
    workspace.signature = evaluation['signature']
    workspace.data_generation += 1
    workspace.base = evaluation['problem']
    if workspace.base.formulation == 'ud2':
        workspace.mode = FRESH
    workspace.dataset_previous = evaluation['previous_text']
    workspace.edits = empty_edits(workspace.base)
    workspace.settings = {}
    workspace.baseline = {'assignment': None, 'source': None, 'stale': False, 'rejected': False}
    workspace.baseline_diagnosis = None
    workspace.results = {}
    workspace.run_error = {}
    return notice


def refresh_candidate(workspace):
    """Re-evaluate the selected source; commit a new dataset generation when content changed."""
    if workspace.source is None:
        workspace.candidate = {'status': 'NO_DATA', 'issues': []}
        return False
    files = dict(workspace.upload_cache) if workspace.source == 'upload' else dataset.read_sample(workspace.source)
    evaluation = dataset.evaluate(workspace.source, files, workspace.upload_problems, workspace.limits)
    workspace.candidate = {'status': evaluation['status'], 'issues': evaluation['issues'],
                           'reason': evaluation.get('reason')}
    if evaluation['status'] != 'READY':
        return False
    notice = False
    if workspace.signature != evaluation['signature']:
        notice = reset_for_source(workspace, evaluation)
    return notice


def select_sample(workspace, name):
    workspace.source = name
    workspace.mode = dataset.SAMPLE_TASK[name]
    workspace.upload_problems = []
    notice = refresh_candidate(workspace)
    if name == 'repair_demo' and workspace.ready and workspace.dataset_previous is not None:
        set_baseline(workspace, import_csv(workspace.dataset_previous), 'dataset')
    return notice


def upload_files(workspace, batch, store):
    cache, problems = merge_batch(workspace.upload_cache, batch)
    total = sum(len(v.encode('utf-8')) for v in cache.values())
    added = total - workspace.bytes_held()
    if added > 0 and store.global_bytes() + added > store.limits.max_global_bytes:
        raise ApiError(503, 'capacity')  # fast path only; the reservation below is authoritative
    store.reserve_bytes(workspace, total)
    workspace.upload_cache = cache
    workspace.upload_problems = problems
    workspace.source = 'upload'
    return refresh_candidate(workspace)


def remove_upload(workspace, name, store=None):
    workspace.upload_cache.pop(name, None)
    if store is not None:
        store.release_bytes(workspace, workspace.bytes_held())
    workspace.upload_problems = []  # an explicit removal resolves the rejected batch
    if workspace.source == 'upload':
        return refresh_candidate(workspace)
    return False


def clear_uploads(workspace, store=None):
    workspace.upload_cache = {}
    if store is not None:
        store.release_bytes(workspace, 0)
    workspace.upload_problems = []
    if workspace.source == 'upload':
        return refresh_candidate(workspace)
    return False


# ---------------------------------------------------------------- settings

def effective_settings(workspace):
    defaults = settings_defaults(workspace.base)
    value = lambda key: workspace.settings.get(key, defaults[key])  # noqa: E731
    return {'weights': {k: float(value(f'w_weight_{k}')) for k in WEIGHT_KEYS},
            'fresh': {'limit': float(value('w_limit')), 'optimize': bool(value('w_optimize')),
                      'improve_limit': float(value('w_opt_limit'))},
            'repair': {'limit': float(value('w_repair_limit')),
                       'costs': {k: float(value(f'w_cost_{k}')) for k in COST_KEYS}}}


def put_settings(workspace, settings):
    if workspace.base.formulation == 'ud2' and settings['weights'] != effective_settings(workspace)['weights']:
        raise ApiError(422, 'edit_reference')
    values = {f'w_weight_{k}': float(settings['weights'][k]) for k in WEIGHT_KEYS}
    values.update({'w_limit': float(settings['fresh']['limit']), 'w_optimize': bool(settings['fresh']['optimize']),
                   'w_opt_limit': float(settings['fresh']['improve_limit']),
                   'w_repair_limit': float(settings['repair']['limit'])})
    values.update({f'w_cost_{k}': float(settings['repair']['costs'][k]) for k in COST_KEYS})
    workspace.settings = values


# ---------------------------------------------------------------- edits (legacy callback semantics)

def _stored_entries(edits):
    return (len(edits['availability']) + len(edits['size']) + len(edits['outages_added'])
            + len(edits['outages_removed']) + len(edits['locks']))


def lock_positions(workspace):
    """Positions a session may be locked at: repair → baseline; fresh → data-matching fresh result."""
    if workspace.mode == REPAIR:
        return dict(workspace.baseline['assignment'] or {}), 'previous', False
    entry = workspace.results.get(FRESH)
    assignment = entry.result['assignment'] if entry and not entry.invalid else None
    if not assignment:
        return {}, 'fresh', False
    usable = data_matches({'fingerprint': entry.parts}, workspace.signature, workspace.effective_problem(FRESH))
    return (dict(assignment) if usable else {}), 'fresh', not usable


def apply_ops(workspace, ops):
    """Apply typed ops atomically: validate all against a working copy, then commit."""
    import copy
    base = workspace.base
    if base.formulation == 'ud2':
        raise ApiError(422, 'edit_reference')
    edits = copy.deepcopy(workspace.edits)
    days = set(base.days)
    periods = range(1, base.periods_per_day + 1)
    rooms = {r.room_id for r in base.rooms}
    teachers = {s.teacher_id for s in base.sessions}
    sessions = {s.session_id: s for s in base.sessions}

    def bad():
        raise ApiError(422, 'edit_reference')

    for op in ops:
        kind = op['op']
        if kind == 'reset':
            edits = empty_edits(base)
        elif kind == 'availability_set':
            key = (op['teacher_id'], op['day'], op['period'])
            if key[0] not in teachers or key[1] not in days or key[2] not in periods:
                bad()
            if base.availability.get(key, False) == op['available']:
                edits['availability'].pop(key, None)
            else:
                edits['availability'][key] = op['available']
        elif kind == 'size_set':
            sid = op['session_id']
            if sid not in sessions:
                bad()
            if op['size'] == sessions[sid].size:
                edits['size'].pop(sid, None)
            else:
                edits['size'][sid] = op['size']
        elif kind == 'outage_add':
            if op['room_id'] not in rooms or op['day'] not in days or any(p not in periods for p in op['periods']):
                bad()
            for period in op['periods']:
                key = (op['room_id'], op['day'], period)
                edits['outages_removed'].discard(key)
                if key not in base.room_unavailability:
                    edits['outages_added'].add(key)
        elif kind == 'outage_reopen':
            effective = (set(base.room_unavailability) - edits['outages_removed']) | edits['outages_added']
            for cell in op['cells']:
                key = (cell['room_id'], cell['day'], cell['period'])
                if key not in effective:
                    bad()
                if key in edits['outages_added']:
                    edits['outages_added'].discard(key)
                else:
                    edits['outages_removed'].add(key)
        elif kind == 'unlock':
            for sid in op['session_ids']:
                if sid not in edits['locks']:
                    bad()
                edits['locks'].pop(sid, None)
        elif kind == 'lock':
            sid = op['session_id']
            positions, _, _ = lock_positions(workspace)
            if sid not in sessions or sid not in positions or sid in edits['locks']:
                raise ApiError(422, 'lock_unavailable')
            edits['locks'][sid] = positions[sid]
        if _stored_entries(edits) > workspace.limits.max_edit_entries:
            raise ApiError(422, 'edit_limit')
    workspace.edits = edits


def edits_view(workspace):
    if not workspace.ready:
        return None
    base, edits = workspace.base, workspace.edits
    problem = workspace.effective_problem()
    by_id = {s.session_id: s for s in base.sessions}
    sizes = []
    for sid, size in sorted(edits['size'].items()):
        session = by_id[sid]
        fits = any(r.capacity >= size and (not session.room_type or r.room_type == session.room_type)
                   for r in base.rooms)
        sizes.append({'session_id': sid, 'before': session.size, 'after': size, 'fits': fits})
    positions, origin, lock_stale = lock_positions(workspace)
    session_ids = {s.session_id for s in base.sessions}
    lockable = sorted(set(positions) & session_ids - set(edits['locks']))
    return {
        'count': edit_count(edits, base),
        'availability': [{'teacher_id': k[0], 'day': k[1], 'period': k[2], 'available': v}
                         for k, v in sorted(edits['availability'].items())],
        'sizes': sizes,
        'outages': [{'room_id': r, 'day': d, 'period': p,
                     'source': 'file' if (r, d, p) in base.room_unavailability else 'user'}
                    for r, d, p in sorted(problem.room_unavailability)],
        'locks': [{'session_id': sid, 'slot': slot_dto(slot),
                   'source': 'file' if base.locked_sessions.get(sid) == slot else 'user'}
                  for sid, slot in sorted(edits['locks'].items())],
        'lock_candidates': [{'session_id': sid, 'slot': slot_dto(positions[sid])} for sid in lockable],
        'lock_origin': origin,
        'lock_stale': lock_stale,
    }


# ---------------------------------------------------------------- baseline

def set_baseline(workspace, assignment, source, stale=False):
    workspace.baseline = {'assignment': dict(assignment), 'source': source, 'stale': stale, 'rejected': False}
    workspace.baseline_diagnosis = None


def select_baseline(workspace, source):
    if source == 'dataset':
        if workspace.dataset_previous is None:
            raise ApiError(422, 'not_ready')
        set_baseline(workspace, import_csv(workspace.dataset_previous), 'dataset')
        return
    mode = FRESH if source == 'fresh_result' else REPAIR
    entry = workspace.results.get(mode)
    if not entry or entry.invalid or not entry.result['assignment']:
        raise ApiError(422, 'not_ready')
    matches = data_matches({'fingerprint': entry.parts}, workspace.signature, workspace.effective_problem(mode))
    set_baseline(workspace, entry.result['assignment'], source, stale=not matches)


def reject_baseline(workspace):
    workspace.baseline = {'assignment': None, 'source': None, 'stale': False, 'rejected': True}
    workspace.baseline_diagnosis = None


def clear_baseline(workspace):
    workspace.baseline = {'assignment': None, 'source': None, 'stale': False, 'rejected': False}
    workspace.baseline_diagnosis = None


def baseline_view(workspace):
    previous = workspace.baseline['assignment']
    view = {'status': 'selected' if previous else ('rejected' if workspace.baseline['rejected'] else 'none'),
            'source': workspace.baseline['source'], 'stale': workspace.baseline['stale'],
            'count': len(previous) if previous else 0, 'removed': [], 'added': [], 'valid': None,
            'dataset_available': workspace.dataset_previous is not None, 'diagnosis': None}
    if previous and workspace.ready:
        problem = workspace.effective_problem(REPAIR)
        known = {s.session_id for s in problem.sessions}
        view['removed'] = sorted(previous.keys() - known)
        view['added'] = sorted(known - previous.keys())
        view['valid'] = not validate_schedule(problem, previous)
        diagnosis = workspace.baseline_diagnosis
        if diagnosis and diagnosis.get('fingerprint') == canonical_hash(workspace.parts(REPAIR)):
            view['diagnosis'] = {k: diagnosis[k] for k in ('status', 'job_id', 'proofs', 'evidence')}
    return view


def adopt_result(workspace, mode):
    if workspace.ready and workspace.base.formulation == 'ud2':
        raise ApiError(409, 'not_ready')
    entry = current_entry(workspace, mode)
    set_baseline(workspace, entry.result['assignment'], 'fresh_result' if mode == FRESH else 'repair_result')
    workspace.mode = REPAIR


# ---------------------------------------------------------------- results

def current_entry(workspace, mode):
    """The mode's result if it exists, is valid and matches the current inputs; else 409."""
    entry = workspace.results.get(mode)
    if not workspace.ready or entry is None or entry.invalid or not entry.result['assignment']:
        raise ApiError(409, 'result_not_current')
    if stale_parts({'fingerprint': entry.parts}, workspace.parts(mode)):
        raise ApiError(409, 'result_not_current')
    return entry


def entry_is_current(workspace, entry):
    return workspace.ready and not stale_parts({'fingerprint': entry.parts}, workspace.parts(entry.mode))


def apply_proposal(workspace, entry, diff):
    apply_adjustment(workspace.edits, {
        'unlock': list(diff['unlock']),
        'open_room': [tuple(k) for k in diff['open_room']],
        'open_availability': [tuple(k) for k in diff['open_availability']]})


def to_assignment(plain):
    return None if plain is None else {sid: Slot(day, period, room) for sid, (day, period, room) in plain.items()}


def workspace_status(workspace):
    entry = workspace.results.get(workspace.mode) if workspace.ready else None
    stale = bool(entry and stale_parts({'fingerprint': entry.parts}, workspace.parts(workspace.mode)))
    return status(workspace.candidate['status'], error=bool(workspace.run_error.get(workspace.mode)),
                  has_result=bool(entry), stale=stale,
                  baseline=workspace.mode == FRESH or bool(workspace.baseline['assignment']))
