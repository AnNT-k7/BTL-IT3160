"""WorkspaceView and bounded data-table pages (no file bytes, no full tables per response)."""
from datetime import datetime, timezone

from timetable_ai.core import import_csv

from ..domain.state import FRESH, REPAIR, RUN_MAX, WEIGHT_MAX, build_problem, stale_parts
from ..domain.uploads import DATA_FILES, REQUIRED_FILES
from ..errors import ApiError
from .results import entry_state
from .workspace import baseline_view, edits_view, effective_settings, workspace_status

TABLE_KINDS = ('sessions', 'rooms', 'availability', 'preferences', 'locks', 'outages', 'previous')


def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec='seconds')


def data_view(workspace):
    files = sorted(workspace.upload_cache) if workspace.source == 'upload' else []
    view = {'status': workspace.candidate['status'], 'reason': workspace.candidate.get('reason'),
            'issues': workspace.candidate['issues'], 'files': files, 'required': list(REQUIRED_FILES),
            'optional': [name for name in DATA_FILES if name not in REQUIRED_FILES], 'summary': None, 'dims': None,
            'clamped': None, 'generation': workspace.data_generation}
    view['formulation'] = workspace.base.formulation if workspace.ready else ('ud2' if 'instance.ectt' in files else 'legacy')
    if view['formulation'] == 'ud2':
        view['required'], view['optional'] = ['instance.ectt'], []
    if workspace.ready:
        base = workspace.base
        view['summary'] = {'sessions': len(base.sessions), 'rooms': len(base.rooms),
                           'teachers': len({s.teacher_id for s in base.sessions}),
                           'groups': len(base.metadata.get('curricula', {})) if base.formulation == 'ud2' else len({s.group_id for s in base.sessions}), 'days': len(base.days),
                           'periods': base.periods_per_day}
        view['dims'] = {'days': list(base.days), 'periods_per_day': base.periods_per_day,
                        'room_ids': [r.room_id for r in base.rooms],
                        'teacher_ids': sorted({s.teacher_id for s in base.sessions}),
                        'session_ids': [s.session_id for s in base.sessions]}
        view['clamped'] = {'weights': any(base.weights[k] > WEIGHT_MAX for k in base.weights),
                           'time_limit': base.time_limit_seconds > RUN_MAX, 'loaded_limit': base.time_limit_seconds}
    return view


def workspace_view(workspace):
    results = {}
    if workspace.ready:
        for mode in (FRESH, REPAIR):
            entry = workspace.results.get(mode)
            if workspace.run_error.get(mode):
                results[mode] = {'result_id': None, 'state': 'SYSTEM_ERROR'}
            elif entry is not None:
                stale = stale_parts({'fingerprint': entry.parts}, workspace.parts(mode))
                results[mode] = {'result_id': entry.result_id, 'state': 'STALE' if stale else entry_state(entry)}
    active = workspace.active_job
    return {
        'id': workspace.id, 'server_epoch': workspace.epoch, 'revision': workspace.revision,
        'mode': workspace.mode, 'source': workspace.source, 'status': workspace_status(workspace),
        'data': data_view(workspace),
        'settings': effective_settings(workspace) if workspace.ready else None,
        'edits': edits_view(workspace), 'baseline': baseline_view(workspace),
        'fingerprints': workspace.fingerprints(),
        'active_job_id': active.id if active is not None and active.state not in ('succeeded', 'failed', 'cancelled')
        else None,
        'results': results, 'reset_notice': workspace.reset_notice,
        'expires_at': _iso(workspace.touched + workspace.limits.workspace_ttl),
    }


def table(workspace, kind, q, offset, limit, effective):
    if kind not in TABLE_KINDS:
        raise ApiError(404, 'not_found')
    if not workspace.ready:
        raise ApiError(409, 'not_ready')
    base = build_problem(workspace.base, workspace.edits) if effective else workspace.base
    if kind == 'sessions':
        columns = ['session_id', 'course_id', 'teacher_id', 'group_id', 'size', 'duration', 'room_type']
        rows = [[s.session_id, s.course_id, s.teacher_id, s.group_id, s.size, s.duration, s.room_type]
                for s in base.sessions]
        if base.formulation == 'ud2':
            columns += ['curriculum_ids', 'min_working_days']
            rows = [row + [', '.join(s.curriculum_ids), base.min_working_days[s.course_id]]
                    for row, s in zip(rows, base.sessions)]
    elif kind == 'rooms':
        columns = ['room_id', 'capacity', 'room_type']
        rows = [[r.room_id, r.capacity, r.room_type] for r in base.rooms]
    elif kind == 'availability':
        columns = ['teacher_id', 'day', 'period', 'available']
        rows = [[k[0], k[1], k[2], v] for k, v in sorted(base.availability.items())]
        if base.formulation == 'ud2':
            columns = ['course_id', 'day', 'period', 'available']
            rows = [[c, d, p, False] for c, d, p in sorted(base.course_unavailability)]
    elif kind == 'preferences':
        columns = ['teacher_id', 'day', 'period', 'preference']
        rows = [[k[0], k[1], k[2], v] for k, v in sorted(base.preferences.items())]
    elif kind == 'locks':
        columns = ['session_id', 'day', 'start_period', 'room_id']
        rows = [[sid, s.day, s.period, s.room_id] for sid, s in sorted(base.locked_sessions.items())]
    elif kind == 'outages':
        columns = ['room_id', 'day', 'period']
        rows = [list(k) for k in sorted(base.room_unavailability)]
    else:
        columns = ['session_id', 'day', 'start_period', 'room_id']
        previous = import_csv(workspace.dataset_previous) if workspace.dataset_previous else {}
        rows = [[sid, s.day, s.period, s.room_id] for sid, s in sorted(previous.items())]
    if q:
        needle = q.lower()
        rows = [row for row in rows if any(needle in str(value).lower() for value in row)]
    return {'kind': kind, 'columns': columns, 'rows': rows[offset:offset + limit], 'total': len(rows),
            'offset': offset, 'limit': limit}
