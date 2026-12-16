"""Job admission (idempotent, revision/fingerprint checked) and result publication."""
import secrets
import time

from timetable_ai.core import Slot, validate_schedule

from ..domain.state import FRESH, REPAIR, stale_parts
from ..errors import ApiError, log, new_reference
from ..jobs.manager import TERMINAL, Job, now_iso
from .results import entry_state
from .workspace import ResultEntry, canonical_hash, check_revision, current_entry, to_assignment

KIND_MODE = {'solve': FRESH, 'repair': REPAIR}


def _changes_with_slots(changes):
    if not changes:
        return None
    to_slot = lambda v: None if v is None else Slot(*v)  # noqa: E731
    return {'changed_sessions': changes['changed_sessions'], 'change_cost': changes['change_cost'],
            'rows': [{**r, 'before': to_slot(r['before']), 'after': to_slot(r['after'])} for r in changes['rows']]}


def submit(manager, workspace, if_match, key, body):
    """Returns (job, replayed). Exact replays are resolved before any current-state check."""
    limits = workspace.limits
    digest = canonical_hash(body)
    with workspace.lock:
        record = workspace.keys.get(key)
        if record is not None:
            if record['digest'] != digest:
                raise ApiError(409, 'idempotency_mismatch')
            job = workspace.jobs.get(record['job_id'])
            if job is None:
                raise ApiError(410, 'job_expired')
            return job, True
        check_revision(workspace, if_match)
        if len(workspace.keys) >= limits.max_keys_per_workspace:
            raise ApiError(409, 'key_capacity')
        if not workspace.ready:
            raise ApiError(409, 'not_ready')
        active = workspace.active_job
        if active is not None and active.state not in TERMINAL:
            raise ApiError(409, 'job_active', extra={'job_id': active.id})
        kind = body['kind']
        if workspace.base.formulation == 'ud2' and kind != 'solve':
            raise ApiError(409, 'not_ready')
        mode = KIND_MODE.get(kind, body.get('mode'))
        parts = workspace.parts(mode)
        current = canonical_hash(parts)
        if body['expected_fingerprint'] != current:
            raise ApiError(409, 'stale_input')
        context = {'signature': workspace.signature, 'parts': parts, 'fingerprint': current, 'mode': mode,
                   'kind': kind}
        if kind == 'solve':
            if workspace.mode != FRESH:
                raise ApiError(409, 'not_ready')
            problem, config = workspace.effective_problem(FRESH), workspace.config(FRESH)
            payload = {'problem': problem, 'limit': config['limit'], 'optimize': config['optimize'],
                       'extra': config['extra']}
            wall = config['limit'] + (config['extra'] or 0)
            context.update(problem=problem, previous=None, costs=None)
        elif kind == 'repair':
            if workspace.mode != REPAIR:
                raise ApiError(409, 'not_ready')
            previous = workspace.baseline['assignment']
            if not previous:
                raise ApiError(409, 'no_baseline')
            problem, config = workspace.effective_problem(REPAIR), workspace.config(REPAIR)
            payload = {'problem': problem, 'previous': dict(previous), 'limit': config['limit'],
                       'costs': dict(config['costs'])}
            wall = config['limit']
            context.update(problem=problem, previous=dict(previous), costs=dict(config['costs']))
        elif kind == 'suggest':
            entry = _failed_entry(workspace, mode, body['result_id'])
            options = body['suggest']
            payload = {'problem': entry.problem, 'previous': entry.previous if mode == REPAIR else None,
                       'costs': entry.costs, 'allowed': tuple(options['allowed']),
                       'max_trials': options['max_trials'], 'time_limit': options['time_limit']}
            wall = options['time_limit']
            context.update(result_id=entry.result_id)
        else:  # diagnose
            if body['target'] == 'result':
                entry = _failed_entry(workspace, mode, body['result_id'])
                payload = {'problem': entry.problem, 'previous': entry.previous}
                context.update(result_id=entry.result_id, target='result')
            else:
                previous = workspace.baseline['assignment']
                if mode != REPAIR or not previous:
                    raise ApiError(409, 'no_baseline')
                payload = {'problem': workspace.effective_problem(REPAIR), 'previous': dict(previous)}
                context.update(target='baseline')
            wall = limits.diagnose_wall
        generation = workspace.generation.get(mode, 0) + 1 if kind in KIND_MODE else None
        job = Job(workspace.id, kind, mode, payload, wall, context)
        if not manager.submit(job):
            raise ApiError(429, 'busy', headers={'Retry-After': '10'})
        if generation is not None:
            workspace.generation[mode] = generation
            context['generation'] = generation
        workspace.keys[key] = {'digest': digest, 'job_id': job.id}
        workspace.jobs[job.id] = job
        workspace.active_job = job
        if kind == 'suggest':
            entry.suggestions = {'status': 'running', 'job_id': job.id, 'items': []}
        elif kind == 'diagnose':
            marker = {'status': 'running', 'job_id': job.id, 'proofs': [], 'evidence': [], 'fingerprint': current}
            if context['target'] == 'result':
                entry.diagnosis = marker
            else:
                workspace.baseline_diagnosis = marker
        return job, False


def _failed_entry(workspace, mode, result_id):
    entry = workspace.results.get(mode)
    if entry is None or entry.result_id != result_id or entry.invalid:
        raise ApiError(409, 'result_not_current')
    if stale_parts({'fingerprint': entry.parts}, workspace.parts(mode)):
        raise ApiError(409, 'result_not_current')
    if entry_state(entry) not in ('UNSAT', 'TIMEOUT'):
        raise ApiError(409, 'result_not_current')
    return entry


def publish(store, job, data):
    """Called by the job monitor (never the event loop) once per settled job."""
    with store.lock:
        workspace = store.by_id.get(job.workspace_id)
    if workspace is None:
        return
    context = job.context
    with workspace.lock:
        if workspace.active_job is job:
            workspace.active_job = None
        if job.kind in KIND_MODE:
            _publish_run(workspace, job, data, context)
        elif job.kind == 'suggest':
            _publish_suggest(workspace, job, data, context)
        else:
            _publish_diagnose(workspace, job, data, context)


def _same_dataset(workspace, context):
    return workspace.signature == context['signature'] and workspace.ready


def _publish_run(workspace, job, data, context):
    mode = context['mode']
    job.outcome = {'published': False}
    if not _same_dataset(workspace, context):
        return
    existing = workspace.results.get(mode)
    if existing is not None and existing.generation > context['generation']:
        return
    if data is None and job.state == 'cancelled':
        return
    if data is None:
        reference = (job.error or {}).get('reference') or new_reference()
        job.error = {**(job.error or {}), 'reference': reference}
        workspace.results.pop(mode, None)
        workspace.run_error[mode] = reference
        return
    assignment = to_assignment(data['assignment'])
    result = {'status': data['status'], 'assignment': assignment, 'timed_out': data.get('timed_out', False),
              'optimal': data.get('optimal'), 'score': data.get('score'), 'optimization': data.get('optimization'),
              'changes': _changes_with_slots(data.get('changes')), 'objective': data.get('objective')}
    invalid, reference = False, None
    if assignment is not None and validate_schedule(context['problem'], assignment):
        invalid, reference = True, new_reference()
        log.error('event=invalid_result ref=%s', reference)
    entry = ResultEntry(result_id=secrets.token_urlsafe(12), mode=mode, job_id=job.id,
                        generation=context['generation'], parts=context['parts'], fingerprint=context['fingerprint'],
                        signature=context['signature'], problem=context['problem'], previous=context['previous'],
                        costs=context['costs'], result=result, elapsed=data['elapsed'], invalid=invalid,
                        reference=reference)
    workspace.results[mode] = entry
    workspace.run_error.pop(mode, None)
    job.result_id = entry.result_id
    job.outcome = {'published': True, 'solver_status': data['status']}


def _publish_suggest(workspace, job, data, context):
    entry = workspace.results.get(context['mode'])
    if entry is None or entry.result_id != context['result_id']:
        return
    if data is None:
        entry.suggestions = {'status': 'cancelled' if job.state == 'cancelled' else 'failed', 'job_id': job.id,
                             'items': []}
        return
    items = [{**item, 'proposal_id': secrets.token_urlsafe(9)} for item in data['proposals']]
    entry.suggestions = {'status': 'done', 'job_id': job.id, 'items': items,
                         'fingerprint': context['fingerprint']}
    job.result_id = entry.result_id


def _split(messages):
    proofs = [m for m in messages if m.startswith('Bất khả thi')]
    return proofs, [m for m in messages if not m.startswith('Bất khả thi')]


def _publish_diagnose(workspace, job, data, context):
    if data is not None:
        proofs, evidence = _split(data['messages'])
        marker = {'status': 'done', 'job_id': job.id, 'proofs': proofs, 'evidence': evidence,
                  'fingerprint': context['fingerprint']}
    else:
        marker = {'status': 'cancelled' if job.state == 'cancelled' else 'incomplete', 'job_id': job.id,
                  'proofs': [], 'evidence': [], 'fingerprint': context['fingerprint']}
    if context.get('target') == 'result':
        entry = workspace.results.get(context['mode'])
        if entry is not None and entry.result_id == context['result_id']:
            entry.diagnosis = marker
    elif workspace.baseline_diagnosis and workspace.baseline_diagnosis.get('job_id') == job.id:
        workspace.baseline_diagnosis = marker


def job_view(manager, workspace, job):
    position = manager.queued_position(job) if job.state == 'queued' else None
    error = None
    if job.error:
        code = job.error.get('code', 'crash')
        error = {'code': code, 'reference': job.error.get('reference')}
    return {'id': job.id, 'kind': job.kind, 'mode': job.mode, 'state': job.state,
            'workspace_id': workspace.id, 'server_epoch': workspace.epoch,
            'input_fingerprint': job.context['fingerprint'],
            'submitted_at': now_iso(job.submitted), 'started_at': job.started and now_iso(job.started),
            'finished_at': job.finished and now_iso(job.finished), 'queued_position': position,
            'result_id': job.result_id, 'solver_status': (job.outcome or {}).get('solver_status'),
            'published': (job.outcome or {}).get('published'), 'error': error,
            'elapsed': round((job.finished or time.time()) - job.started, 1) if job.started else None}


def find_job(workspace, job_id):
    with workspace.lock:
        job = workspace.jobs.get(job_id)
    if job is None:
        raise ApiError(404, 'not_found')
    return job


__all__ = ['submit', 'publish', 'job_view', 'find_job', 'current_entry']
