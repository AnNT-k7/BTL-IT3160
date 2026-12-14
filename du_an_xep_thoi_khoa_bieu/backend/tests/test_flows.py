"""Business-flow replacements for the retired Streamlit AppTest suites.

Each test names the old test(s) it replaces (tests/test_navigation.py NavigationFlowTests,
tests/test_ui.py UITests, tests/test_exposure.py ExposureTests and the AppTest probes of
tests/test_website_security.py). They drive the real FastAPI app with real spawned solver
jobs; only failure injection uses the job-publish seam, because solver work runs in a child
process that in-process patches cannot reach. Screen-only behaviour (one pane at a time,
drafts, layout) is covered by frontend/tests (vitest) and frontend/tests/e2e (browser).
"""
import io
import logging
import os
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from timetable_ai.core import Slot, import_csv, load_directory, load_text, validate_schedule

from backend.app.config import DATA_DIR
from backend.app.domain.state import build_problem, empty_edits
from backend.app.services import runs

from .conftest import Session

APP_DIR = Path(__file__).resolve().parents[2]
REPAIR_DEMO = DATA_DIR / 'repair_demo'
# Internal terms, paths and engine details that must never reach the browser.
BANNED = ('MRV', 'forward checking', 'constraint_checks', 'value_attempts', 'accepted_assignments', 'backtracks',
          'bound_prunes', 'Slot(', "('", 'Traceback', 'File "', 'timetable_ai', 'timetable_ui', '.py', 'objective',
          'room_unavailable:', 'teacher_conflict', 'missing:', 'CANARY', 'SYNTHETIC_SECRET', str(APP_DIR),
          str(APP_DIR).replace('\\', '/'), str(Path.home()))


# ------------------------------------------------------------------ helpers
def sample(s, name):
    s.mutate('POST', '/api/workspace/data/sample', json={'name': name})
    return s.workspace


def set_mode(s, mode):
    s.mutate('PUT', '/api/workspace/mode', json={'mode': mode})


def settings(s, change):
    body = s.workspace['settings']
    change(body)
    s.mutate('PUT', '/api/workspace/settings', json=body)


def edit(s, *ops, expect=200):
    return s.mutate('PATCH', '/api/workspace/edits', expect=expect, json={'ops': list(ops)})


def upload(s, files):
    payload = [('files', (name, io.BytesIO(content), 'text/csv')) for name, content in files.items()]
    return s.mutate('POST', '/api/workspace/data/files', files=payload)


def baseline(s, source, expect=200):
    return s.mutate('PUT', '/api/workspace/baseline', json={'source': source}, expect=expect)


def run(s, kind='solve', key=None):
    mode = 'fresh' if kind == 'solve' else 'repair'
    job = s.submit({'kind': kind, 'expected_fingerprint': s.workspace['fingerprints'][mode]},
                   key or f'{kind}-{s.workspace["revision"]}')
    return s.wait(job['id'])


def refused(s, kind='solve'):
    """A run request on the current inputs is refused (no job is created)."""
    mode = 'fresh' if kind == 'solve' else 'repair'
    fingerprint = s.workspace['fingerprints'].get(mode) or '0' * 64
    response = s.client.post('/api/workspace/jobs', json={'kind': kind, 'expected_fingerprint': fingerprint},
                             headers={**s.match(), 'Idempotency-Key': f'refused-{s.workspace["revision"]}'})
    return response.status_code in (409, 422), response


def view(s, mode='fresh'):
    return s.client.get(f'/api/workspace/results/{mode}', headers=s.headers).json()


def export(s, mode, name):
    return s.client.get(f'/api/workspace/results/{mode}/export/{name}', headers=s.headers)


def files_of(folder, names=None):
    return {p.name: p.read_bytes() for p in sorted(Path(folder).iterdir())
            if p.suffix in ('.csv', '.json') and (names is None or p.name in names)}


def assert_clean(texts):
    for text in texts:
        for token in BANNED:
            assert token not in text, token


def records(v):
    return {r['session_id']: (r['day'], r['start_period'], r['room_id']) for r in v['schedule']['records']}


# ------------------------------------------------------------------ data entry and readiness
def test_valid_upload_runs(session):
    """Replaces NavigationFlowTests.test_flow02_valid_upload."""
    upload(session, files_of(REPAIR_DEMO))
    assert session.workspace['data']['status'] == 'READY' and session.workspace['status'] in ('READY', 'BASELINE')
    set_mode(session, 'fresh')
    job = run(session)
    assert job['state'] == 'succeeded' and job['solver_status'] == 'FEASIBLE'


def test_invalid_upload_then_single_file_correction(session):
    """Replaces test_flow03_invalid_upload_then_correct_then_continue and
    UITests.test_invalid_upload_keeps_other_files_and_correction_replaces_one."""
    good = files_of(REPAIR_DEMO, ('sessions.csv', 'rooms.csv', 'availability.csv', 'config.json'))
    broken = b'room_id,capacity,room_type\nR,=HYPERLINK("http://canary.invalid"),normal\n'
    response = upload(session, {**good, 'rooms.csv': broken})
    data = session.workspace['data']
    assert data['status'] == 'INPUT_INVALID' and session.workspace['status'] == 'INPUT_INVALID'
    assert any(i['file'] == 'rooms.csv' for i in data['issues'])
    assert 'canary' not in response.text.lower()  # the bad value itself is never reflected
    assert set(data['files']) == set(good)  # every file kept for correction
    assert refused(session)[0]  # nothing runs on invalid data
    upload(session, {'rooms.csv': good['rooms.csv']})
    assert session.workspace['data']['status'] == 'READY'
    set_mode(session, 'fresh')
    assert run(session)['solver_status'] == 'FEASIBLE'


@pytest.mark.parametrize('bad', [
    {'rooms.csv': b'\xff\xfe\xfa'}, {'rooms.csv': b'x' * (2 * 1024 * 1024 + 1)},
    [('rooms.csv', b'a'), ('rooms.csv', b'b')], {'notes.csv': b'x'}], ids=['encoding', 'oversize', 'duplicate',
                                                                          'unsupported'])
def test_rejected_replacement_blocks_the_retained_dataset(client, bad):
    """Replaces UITests.test_rejected_replacement_blocks_the_retained_old_dataset and
    test_website_security.test_rejected_replacement_blocks_old_dataset."""
    s = Session(client)
    good = files_of(REPAIR_DEMO, ('sessions.csv', 'rooms.csv', 'availability.csv', 'config.json'))
    upload(s, good)
    assert s.workspace['data']['status'] == 'READY'
    batch = bad if isinstance(bad, list) else list(bad.items())
    payload = [('files', (name, io.BytesIO(content), 'text/csv')) for name, content in batch]
    s.mutate('POST', '/api/workspace/data/files', files=payload)
    assert s.workspace['data']['status'] == 'INPUT_INVALID'
    assert set(s.workspace['data']['files']) == set(good)  # retained for correction
    assert refused(s)[0] and s.workspace['fingerprints']['fresh'] is None  # old data cannot run or export
    upload(s, {'rooms.csv': good['rooms.csv']})  # a clean correction lifts the barrier
    assert s.workspace['data']['status'] == 'READY'


def test_removing_a_file_rejudges_the_remaining_set(session):
    """Replaces the remove/re-add part of UITests.test_rejected_replacement_blocks_the_retained_old_dataset."""
    good = files_of(REPAIR_DEMO, ('sessions.csv', 'rooms.csv', 'availability.csv', 'config.json'))
    upload(session, good)
    session.mutate('DELETE', '/api/workspace/data/files/config.json')
    data = session.workspace['data']
    assert data['status'] == 'INPUT_INVALID' and any(i['file'] == 'config.json' for i in data['issues'])
    assert refused(session)[0]
    upload(session, {'config.json': good['config.json']})
    assert session.workspace['data']['status'] == 'READY'


def test_upload_rejects_unknown_duplicate_oversize_and_bad_encoding(session):
    """Replaces UITests.test_upload_rejects_unknown_duplicate_oversize_and_bad_encoding."""
    batch = [('../evil.csv', b'x'), ('rooms.csv', b'a'), ('rooms.csv', b'b'), ('sessions.csv', b'\xff\xfe\xfa'),
             ('availability.csv', b'x' * (2 * 1024 * 1024 + 1))]
    payload = [('files', (name, io.BytesIO(content), 'text/csv')) for name, content in batch]
    response = session.mutate('POST', '/api/workspace/data/files', files=payload)
    data = session.workspace['data']
    assert data['files'] == []
    codes = {i['code'] for i in data['issues']}
    assert {'upload.unsupported', 'upload.duplicate_file', 'upload.encoding', 'upload.oversize_file'} <= codes
    assert any(i['file'] == 'sessions.csv' for i in data['issues'] if i['code'] == 'upload.encoding')
    assert 'evil' not in response.text
    upload(session, {'config.json': b'{}'})
    session.mutate('DELETE', '/api/workspace/data/files')
    assert session.workspace['data']['files'] == [] and session.workspace['data']['status'] == 'NO_DATA'


def test_empty_workspace_lists_required_files_templates_and_cannot_run(client):
    """Replaces UITests.test_empty_upload_shows_checklist_templates_and_no_run."""
    s = Session(client)
    upload(s, {'rooms.csv': b'room_id,capacity,room_type\nR,20,normal\n'})
    data = s.workspace['data']
    assert data['status'] != 'READY' and set(data['required']) == {'sessions.csv', 'rooms.csv', 'availability.csv',
                                                                    'config.json'}
    assert refused(s)[0]
    assert client.get('/api/samples/templates.zip').status_code == 200
    other = Session(client)  # separate workspaces never share the upload cache
    assert other.workspace['data']['files'] == [] and other.workspace['data']['status'] == 'NO_DATA'


def test_template_bundle_folders_each_load_unmodified(client):
    """Replaces UITests.test_template_bundle_folders_each_load_unmodified and
    test_website_security.test_download_template_is_a_coherent_dataset."""
    archive = zipfile.ZipFile(io.BytesIO(client.get('/api/samples/templates.zip').content))
    folders = {}
    for name in archive.namelist():
        prefix, folder, filename = name.split('/')
        assert prefix == 'mau_du_lieu'
        folders.setdefault(folder, {})[filename] = archive.read(name).decode('utf-8-sig')
    assert set(folders) == {'xep_lich_moi', 'sua_lich'}
    for files in folders.values():
        problem = load_text(files)
        assert problem.sessions
        if 'previous.csv' in files:
            assert set(import_csv(files['previous.csv'])) <= {s.session_id for s in problem.sessions}
    assert 'previous.csv' in folders['sua_lich']


def test_sample_choice_sets_task_source_and_baseline(session):
    """Replaces UITests.test_sample_buttons_choose_task_source_and_previous."""
    ws = sample(session, 'repair_demo')
    assert (ws['mode'], ws['source']) == ('repair', 'repair_demo')
    assert ws['baseline']['status'] == 'selected' and ws['baseline']['source'] == 'dataset'
    ws = sample(session, 'demo')
    assert (ws['mode'], ws['source']) == ('fresh', 'demo')


def test_changing_data_source_resets_results_edits_and_settings(session):
    """Replaces test_flow06_changing_data_after_a_result_drops_it and
    UITests.test_changing_data_source_resets_results_and_edits_with_notice."""
    sample(session, 'repair_demo')
    set_mode(session, 'fresh')
    run(session)
    settings(session, lambda b: b['weights'].update(student_gaps=4.0))
    sample(session, 'demo')
    ws = session.workspace
    assert ws['reset_notice'] is True and ws['results'] == {} and ws['baseline']['status'] == 'none'
    assert ws['settings']['weights']['student_gaps'] == 1.0
    assert view(session)['state'] == 'NOT_RUN' and export(session, 'fresh', 'schedule.csv').status_code == 409


def test_new_workspace_starts_clean(client):
    """Replaces test_flow16_new_session_starts_clean_and_says_so."""
    first = Session(client)
    sample(first, 'repair_demo')
    run(first, 'repair')
    fresh = Session(client)
    assert fresh.workspace['results'] == {} and fresh.workspace['data']['files'] == []
    assert fresh.workspace['source'] is None and fresh.token != first.token


# ------------------------------------------------------------------ settings, staleness, round trips
def test_settings_change_stales_and_reverting_restores(session):
    """Replaces test_flow07_changing_settings_after_a_result_marks_it_stale_and_reversion_restores."""
    sample(session, 'repair_demo')
    set_mode(session, 'fresh')
    original = session.workspace['settings']['fresh']['limit']
    run(session)
    settings(session, lambda b: b['fresh'].update(limit=original + 1))
    v = view(session)
    assert v['state'] == 'STALE' and 'settings' in v['stale_parts'] and session.workspace['status'] == 'STALE'
    assert export(session, 'fresh', 'schedule_safe.csv').status_code == 409
    settings(session, lambda b: b['fresh'].update(limit=original))
    assert view(session)['state'] == 'FEASIBLE_LOCAL'
    assert export(session, 'fresh', 'schedule_safe.csv').status_code == 200


def test_mode_switches_keep_files_settings_and_results(session):
    """Replaces test_flow04_round_trip_keeps_files_settings_drafts_filters_and_results (server part;
    drafts and filters: frontend/tests/drafts.test.tsx and flows-browser.mjs)."""
    upload(session, files_of(REPAIR_DEMO))
    set_mode(session, 'fresh')
    settings(session, lambda b: (b['weights'].update(student_gaps=3.0), b['fresh'].update(limit=4.0, optimize=False)))
    run(session)
    result_id = view(session)['result_id']
    files = list(session.workspace['data']['files'])
    for mode in ('repair', 'fresh', 'repair', 'fresh'):
        set_mode(session, mode)
    ws = session.refresh()
    assert ws['data']['files'] == files
    assert ws['settings']['weights']['student_gaps'] == 3.0
    assert (ws['settings']['fresh']['limit'], ws['settings']['fresh']['optimize']) == (4.0, False)
    assert view(session)['result_id'] == result_id and view(session)['state'] == 'FEASIBLE_LOCAL'


def test_reads_and_mode_switches_never_start_work(client):
    """Replaces test_flow05_navigation_filters_and_task_switches_never_run_heavy_work
    (and, with test_api.test_idempotent_replay_and_mismatch, test_run_request_is_consumed_once)."""
    s = Session(client)
    sample(s, 'repair_demo')
    run(s, 'repair')
    workspace = client.app.state.runtime.store.find(s.token)
    jobs = dict(workspace.jobs)
    for _ in range(2):
        for mode in ('fresh', 'repair'):
            view(s, mode)
            set_mode(s, mode)
        for kind in ('sessions', 'rooms', 'availability'):
            client.get(f'/api/workspace/data/tables/{kind}', headers=s.headers)
        client.get('/api/workspace/baseline', headers=s.headers)
        s.refresh()
    assert workspace.jobs == jobs and s.workspace['active_job_id'] is None


def test_stale_after_weight_size_availability_and_mode_changes(session):
    """Replaces UITests.test_stale_after_weight_size_availability_and_mode_changes."""
    sample(session, 'repair_demo')
    set_mode(session, 'fresh')
    assert run(session)['solver_status'] == 'FEASIBLE'
    settings(session, lambda b: b['weights'].update(late_periods=5.0))
    assert 'weights' in view(session)['stale_parts']
    run(session)
    assert view(session)['stale_parts'] == []
    edit(session, {'op': 'size_set', 'session_id': 'A', 'size': 30})
    assert 'size' in view(session)['stale_parts']
    assert run(session)['solver_status'] == 'UNSAT'  # no room seats 30
    assert view(session)['state'] == 'UNSAT'
    edit(session, {'op': 'size_set', 'session_id': 'A', 'size': 10})
    assert session.workspace['edits']['sizes'] == []  # back to the file value: no edit remains
    edit(session, {'op': 'availability_set', 'teacher_id': 'TA', 'day': 'T2', 'period': 3, 'available': False})
    assert session.workspace['edits']['availability'] == [{'teacher_id': 'TA', 'day': 'T2', 'period': 3,
                                                           'available': False}]
    assert 'availability' in view(session)['stale_parts']
    run(session)
    fresh_id = view(session)['result_id']
    set_mode(session, 'repair')
    assert view(session, 'repair')['state'] == 'NOT_RUN'  # the other task's result is never shown
    set_mode(session, 'fresh')
    assert view(session)['result_id'] == fresh_id and view(session)['stale_parts'] == []


# ------------------------------------------------------------------ outcomes
def test_unsat_after_size_edit_has_no_export(session):
    """Replaces test_flow09_proved_infeasible."""
    sample(session, 'repair_demo')
    set_mode(session, 'fresh')
    edit(session, {'op': 'size_set', 'session_id': 'A', 'size': 30})
    assert run(session)['solver_status'] == 'UNSAT'
    v = view(session)
    assert v['state'] == 'UNSAT' and v['proof']['feasibility'] == 'proven_unsat'
    assert v['diagnosis'] is not None and v['suggestions'] is not None  # diagnosis/suggestions stay reachable
    assert export(session, 'fresh', 'schedule.csv').status_code == 409


def test_fresh_time_limit_zero_is_timeout_not_unsat(session):
    """Replaces test_flow10_time_limit_reached and UITests.test_fresh_timeout_is_not_unsat."""
    sample(session, 'demo')
    settings(session, lambda b: b['fresh'].update(limit=0))
    assert run(session)['solver_status'] == 'TIMEOUT'
    v = view(session)
    assert v['state'] == 'TIMEOUT' and v['proof']['feasibility'] == 'undetermined'
    assert export(session, 'fresh', 'schedule_safe.csv').status_code == 409


def test_repair_timeout_without_incumbent_is_undetermined(session):
    """Replaces UITests.test_repair_timeout_without_incumbent_is_reported_as_undetermined."""
    sample(session, 'repair_demo')
    settings(session, lambda b: b['repair'].update(limit=0))
    assert run(session, 'repair')['solver_status'] == 'TIMEOUT'
    v = view(session, 'repair')
    assert v['state'] == 'TIMEOUT' and v['proof']['feasibility'] == 'undetermined'
    assert export(session, 'repair', 'schedule.csv').status_code == 409


def test_fresh_result_exports_and_is_never_called_optimal(session):
    """Replaces UITests.test_fresh_flow_shows_three_views_and_exports (server part; the group/teacher/room
    views and layouts: frontend/tests/e2e/s1-browser.mjs) and test_flow15_export_and_recheck
    (canonical round trip also in test_api.test_s1_sample_settings_solve_result_csv)."""
    sample(session, 'demo')
    settings(session, lambda b: b['fresh'].update(limit=5))
    run(session)
    v = view(session)
    assert v['state'] == 'FEASIBLE_LOCAL' and v['proof']['optimality'] == 'not_applicable'
    assert set(v['quality']) >= {'late', 'gaps', 'preference'}
    problem = load_text({k: v.decode('utf-8') for k, v in files_of(DATA_DIR / 'demo').items()})
    canonical = import_csv(export(session, 'fresh', 'schedule.csv').text)
    assert validate_schedule(problem, canonical) == [] and len(canonical) == len(v['schedule']['records'])
    for name in ('schedule_safe.csv', 'report.txt'):
        assert export(session, 'fresh', name).status_code == 200
    assert export(session, 'fresh', 'changes.csv').status_code in (404, 409)  # no change list for a fresh run


def test_repair_demo_is_optimal_and_minimal(session):
    """Replaces UITests.test_repair_demo_is_optimal_and_minimal and test_flow14 change list/compare data."""
    sample(session, 'repair_demo')
    run(session, 'repair')
    v = view(session, 'repair')
    assert v['state'] == 'FEASIBLE_OPTIMAL' and v['proof']['optimality'] == 'proven_exact'
    assert records(v) == {'A': ('T2', 3, 'R'), 'B': ('T2', 2, 'R')}
    assert (v['changes']['counts']['moved'], v['changes']['counts']['cost']) == (1, 2)
    assert len(v['changes']['rows']) == 2 and v['schedule']['previous_records'] is not None
    assert export(session, 'repair', 'changes.csv').status_code == 200


def test_non_integer_costs_never_claim_least_disruption(session):
    """Replaces UITests.test_non_integer_costs_never_claim_least_disruption."""
    sample(session, 'repair_demo')
    settings(session, lambda b: b['repair']['costs'].update(room=0.5))
    run(session, 'repair')
    v = view(session, 'repair')
    assert v['state'] == 'FEASIBLE_INCUMBENT' and v['proof']['optimality'] == 'unconfirmed'
    assert v['proof']['search_complete'] is True and v['proof']['timed_out'] is False  # not a deadline


def test_repair_without_baseline_needs_an_explicit_choice(session):
    """Replaces NavigationFlowTests.test_repair_screen_while_fresh_needs_explicit_start."""
    sample(session, 'demo')
    set_mode(session, 'repair')
    ws = session.workspace
    assert ws['baseline']['status'] == 'none' and ws['status'] == 'BASELINE'
    assert refused(session, 'repair')[0]


def test_adopt_result_is_an_explicit_copy(session):
    """Replaces NavigationFlowTests.test_adjust_this_schedule_is_an_explicit_copy."""
    sample(session, 'demo')
    run(session)
    generation = session.workspace['data']['generation']
    fresh = records(view(session))
    session.mutate('POST', '/api/workspace/results/fresh/adopt-baseline')
    ws = session.workspace
    assert ws['mode'] == 'repair' and ws['baseline']['source'] == 'fresh_result'
    assert ws['data']['generation'] == generation  # same dataset
    base = session.client.get('/api/workspace/baseline', headers=session.headers).json()
    assert base['count'] == len(fresh) and ws['fingerprints']['repair'] is not None
    run(session, 'repair')
    repaired = view(session, 'repair')
    assert repaired['changes']['counts']['moved'] == 0 and records(repaired) == fresh


def test_repair_weights_apply_to_the_repair_run(client):
    """Replaces NavigationFlowTests.test_repair_weights_are_reachable_without_setup."""
    s = Session(client)
    sample(s, 'repair_demo')
    settings(s, lambda b: b['weights'].update(student_gaps=2.0))
    run(s, 'repair')
    entry = client.app.state.runtime.store.find(s.token).results['repair']
    assert entry.problem.weights['student_gaps'] == 2.0


# ------------------------------------------------------------------ incidents and repair
def test_availability_change_then_repair(session):
    """Replaces test_flow11_teacher_availability_change_then_repair."""
    sample(session, 'repair_demo')
    edit(session, {'op': 'availability_set', 'teacher_id': 'TA', 'day': 'T2', 'period': 3, 'available': False})
    run(session, 'repair')
    v = view(session, 'repair')
    if v['schedule']:
        assert ('T2', 3) not in {(d, p) for sid, (d, p, _) in records(v).items() if sid == 'A'}


def test_lock_and_unlock_round_trip(session):
    """Replaces test_flow12_lock_and_unlock and UITests.test_unlock_and_relock_round_trip."""
    sample(session, 'repair_demo')
    edit(session, {'op': 'unlock', 'session_ids': ['B']})
    assert session.workspace['edits']['locks'] == []
    edit(session, {'op': 'lock', 'session_id': 'B'})
    assert [lock['session_id'] for lock in session.workspace['edits']['locks']] == ['B']
    edit(session, {'op': 'lock', 'session_id': 'A'})
    assert {lock['session_id'] for lock in session.workspace['edits']['locks']} == {'A', 'B'}


def test_room_outage_then_repair(session):
    """Replaces test_flow13_room_outage_then_repair."""
    sample(session, 'repair_demo')
    edit(session, {'op': 'outage_add', 'room_id': 'R', 'day': 'T2', 'periods': [3]})
    assert {'room_id': 'R', 'day': 'T2', 'period': 3, 'source': 'user'} in session.workspace['edits']['outages']
    run(session, 'repair')
    v = view(session, 'repair')
    if v['schedule']:
        assert ('T2', 3, 'R') not in records(v).values()


def test_incident_then_repair_then_repeat_repair(session):
    """Replaces UITests.test_incident_then_repair_then_repeat_repair."""
    sample(session, 'demo')
    settings(session, lambda b: b['fresh'].update(limit=5))
    run(session)
    fresh = records(view(session))
    day, period, room = fresh['S04']
    edit(session, {'op': 'outage_add', 'room_id': room, 'day': day, 'periods': [period]})
    v = view(session)
    assert v['state'] == 'STALE' and 'outages' in v['stale_parts'] and v['schedule'] is None
    assert export(session, 'fresh', 'schedule_safe.csv').status_code == 409
    set_mode(session, 'repair')
    assert view(session, 'repair')['state'] == 'NOT_RUN'
    baseline(session, 'fresh_result')
    assert session.workspace['baseline']['stale'] is True  # the fresh schedule predates the outage
    settings(session, lambda b: b['repair'].update(limit=1))
    run(session, 'repair')
    v = view(session, 'repair')
    assert v['state'] in ('FEASIBLE_OPTIMAL', 'FEASIBLE_INCUMBENT') and records(v)['S04'] != fresh['S04']
    assert v['changes']['counts']['moved'] >= 1
    for name in ('schedule_safe.csv', 'schedule.csv', 'changes.csv', 'report.txt'):
        assert export(session, 'repair', name).status_code == 200
    repaired = records(v)
    baseline(session, 'repair_result')  # repeat repair: the repaired schedule becomes the new baseline
    assert 'previous' in view(session, 'repair')['stale_parts']
    run(session, 'repair')
    again = view(session, 'repair')
    assert again['changes']['counts']['moved'] == 0 and records(again) == repaired


def test_fresh_lock_requires_a_current_fresh_schedule(session):
    """Replaces UITests.test_fresh_lock_requires_current_fresh_schedule."""
    sample(session, 'demo')
    settings(session, lambda b: b['fresh'].update(limit=5))
    run(session)
    edits = session.workspace['edits']
    assert edits['lock_origin'] == 'fresh' and edits['lock_candidates'] and edits['lock_stale'] is False
    edit(session, {'op': 'size_set', 'session_id': 'S01', 'size': 1})
    edits = session.workspace['edits']
    assert edits['lock_stale'] is True and edits['lock_candidates'] == []


def test_lock_unsat_verified_suggestion_and_explicit_apply(session):
    """Replaces UITests.test_lock_unsat_verified_suggestion_and_explicit_apply."""
    sample(session, 'repair_demo')
    edit(session, {'op': 'lock', 'session_id': 'A'})
    assert run(session, 'repair')['solver_status'] == 'UNSAT'
    v = view(session, 'repair')
    assert v['state'] == 'UNSAT' and v['suggestions']['status'] == 'not_requested'  # nothing tried unasked
    fingerprint = session.workspace['fingerprints']['repair']
    job = session.submit({'kind': 'suggest', 'mode': 'repair', 'expected_fingerprint': fingerprint,
                          'result_id': v['result_id'],
                          'suggest': {'allowed': ['unlock'], 'max_trials': 20, 'time_limit': 10}}, 'lock-suggest')
    assert session.wait(job['id'])['state'] == 'succeeded'
    items = view(session, 'repair')['suggestions']['items']
    assert {i['diff']['unlock'][0]: i['status'] for i in items} == {'A': 'FEASIBLE', 'B': 'UNSAT'}
    assert {lock['session_id'] for lock in session.workspace['edits']['locks']} == {'A', 'B'}  # not auto-applied
    chosen = next(i for i in items if i['diff']['unlock'] == ['A'])
    path = f'/api/workspace/results/repair/suggestions/{chosen["proposal_id"]}/apply'
    session.mutate('POST', path, json={'confirm': False, 'result_id': v['result_id']}, expect=422)
    session.mutate('POST', path, json={'confirm': True, 'result_id': v['result_id']})
    assert [lock['session_id'] for lock in session.workspace['edits']['locks']] == ['B']
    assert 'locks' in view(session, 'repair')['stale_parts']
    assert run(session, 'repair')['solver_status'] == 'FEASIBLE'


def test_suggestion_impact_follows_numeric_proof_policy(session):
    """Replaces UITests.test_suggestion_impact_uses_numeric_proof_policy."""
    sample(session, 'repair_demo')
    settings(session, lambda b: b['repair']['costs'].update(room=0.5))
    edit(session, {'op': 'lock', 'session_id': 'A'})
    run(session, 'repair')
    v = view(session, 'repair')
    job = session.submit({'kind': 'suggest', 'mode': 'repair', 'expected_fingerprint':
                          session.workspace['fingerprints']['repair'], 'result_id': v['result_id'],
                          'suggest': {'allowed': ['unlock'], 'max_trials': 20, 'time_limit': 10}}, 'frac-suggest')
    session.wait(job['id'])
    feasible = [i for i in view(session, 'repair')['suggestions']['items'] if i['status'] == 'FEASIBLE']
    assert feasible and all(i['impact'] and not i['impact']['optimal'] for i in feasible)


def _locked_a_payload(costs, time_limit=.25, max_trials=1):
    base = load_directory(REPAIR_DEMO)
    previous = import_csv((REPAIR_DEMO / 'previous.csv').read_text(encoding='utf-8'))
    edits = empty_edits(base)
    edits['locks']['A'] = previous['A']
    return {'problem': build_problem(base, edits), 'previous': previous, 'costs': costs, 'allowed': ['unlock'],
            'max_trials': max_trials, 'time_limit': time_limit}


def test_suggestion_impact_uses_one_budget_and_no_extra_repair():
    """Replaces UITests.test_suggestion_impact_uses_one_budget_and_no_extra_repair (job runner, in process)."""
    from timetable_ai.diagnostics import suggest_adjustments
    from timetable_ai.repair import repair_schedule

    from backend.app.jobs.worker import run_suggest
    payload = _locked_a_payload({'day': 3.0, 'period': 7.0, 'room': 1.0})
    with patch('timetable_ai.diagnostics.suggest_adjustments', wraps=suggest_adjustments) as suggestions, \
         patch('timetable_ai.diagnostics.repair_schedule', wraps=repair_schedule) as budgeted, \
         patch('timetable_ai.repair.repair_schedule', side_effect=AssertionError('extra repair')) as extra:
        proposals = run_suggest(payload)['proposals']
    suggestions.assert_called_once()
    assert suggestions.call_args.args[2:] == (1, .25)
    assert suggestions.call_args.kwargs['previous'] == payload['previous']
    assert suggestions.call_args.kwargs['costs'] == {'day': 3.0, 'period': 7.0, 'room': 1.0}
    budgeted.assert_called_once()
    assert budgeted.call_args.kwargs['time_limit'] <= .25
    extra.assert_not_called()
    assert len(proposals) == 1 and proposals[0]['impact'] == {'changed': 1, 'cost': 7.0, 'optimal': True}


def test_fractional_candidate_never_claims_optimal_impact():
    """Replaces test_website_security.test_candidate_numeric_gate_and_all_emitted_protos (gate part)."""
    from timetable_ai.diagnostics import suggest_adjustments

    from backend.app.jobs.worker import run_suggest

    def fractional(*args, **kwargs):
        proposals = suggest_adjustments(*args, **kwargs)
        for p in proposals:
            p['problem'] = replace(p['problem'], weights={**p['problem'].weights, 'late_periods': .5})
        return proposals
    with patch('timetable_ai.diagnostics.suggest_adjustments', side_effect=fractional):
        proposals = run_suggest(_locked_a_payload({'day': 3.0, 'period': 2.0, 'room': 1.0}, 5, 20))['proposals']
    impacts = [p['impact'] for p in proposals if p['impact']]
    assert impacts and all(not i['optimal'] for i in impacts)


# ------------------------------------------------------------------ baselines
def test_uploaded_data_and_uploaded_previous_schedule(session):
    """Replaces UITests.test_uploaded_data_and_uploaded_previous_schedule."""
    upload(session, files_of(REPAIR_DEMO, ('sessions.csv', 'rooms.csv', 'availability.csv',
                                           'room_unavailability.csv', 'config.json')))
    set_mode(session, 'repair')
    assert session.workspace['baseline']['dataset_available'] is False  # no previous.csv uploaded
    baseline(session, 'dataset', expect=422)

    def put_previous(content):
        session.mutate('POST', '/api/workspace/baseline/upload',
                       files={'file': ('old.csv', io.BytesIO(content), 'text/csv')})
    put_previous(b'session_id,day\nA,T2\n')
    assert session.workspace['baseline']['status'] == 'rejected'
    put_previous((REPAIR_DEMO / 'previous.csv').read_bytes())
    assert session.workspace['baseline']['source'] == 'upload'
    run(session, 'repair')
    v = view(session, 'repair')
    assert v['proof']['optimality'] == 'proven_exact' and v['changes']['counts']['moved'] == 1


def test_rejected_previous_replacement_never_reuses_old_baseline(session):
    """Replaces UITests.test_invalid_previous_replacement_never_reuses_old_baseline and
    test_website_security.test_rejected_previous_replacement_blocks_old_baseline."""
    sample(session, 'repair_demo')
    assert session.workspace['baseline']['status'] == 'selected'
    for bad in (b'session_id,day\nA,T2\n', b'\xff'):
        session.mutate('POST', '/api/workspace/baseline/upload',
                       files={'file': ('previous.csv', io.BytesIO(bad), 'text/csv')})
        assert session.workspace['baseline']['status'] == 'rejected'
        assert refused(session, 'repair')[0]  # no silent repair of the earlier baseline
        session.refresh()
        assert session.workspace['baseline']['status'] == 'rejected'
        baseline(session, 'dataset')  # explicit reselection works
        assert session.workspace['baseline']['status'] == 'selected'
    assert run(session, 'repair')['state'] == 'succeeded'


# ------------------------------------------------------------------ failures and exposure
def _settled_job(client, s, kind):
    job_id = run(s, kind)['id']
    return client.app.state.runtime.store.find(s.token).jobs[job_id]


def test_unexpected_solver_failure_is_controlled_and_keeps_other_mode(client):
    """Replaces UITests.test_unexpected_solver_failure_is_controlled_and_keeps_other_mode."""
    s = Session(client)
    sample(s, 'repair_demo')
    set_mode(s, 'fresh')
    run(s)
    fresh_id = view(s)['result_id']
    set_mode(s, 'repair')
    job = _settled_job(client, s, 'repair')
    job.state, job.error = 'failed', {'code': 'crash'}
    runs.publish(client.app.state.runtime.store, job, None)  # what the monitor publishes for a crashed child
    v = view(s, 'repair')
    assert v['state'] == 'SYSTEM_ERROR' and v['reference'].startswith('E-') and v['schedule'] is None
    assert s.refresh()['results']['repair']['state'] == 'SYSTEM_ERROR'
    assert {lock['session_id'] for lock in s.workspace['edits']['locks']} == {'B'}  # inputs kept
    assert view(s)['result_id'] == fresh_id  # the other task's result is untouched


def test_invalid_solver_output_is_never_shown_as_a_timetable(client):
    """Replaces UITests.test_invalid_solver_output_is_never_shown_as_a_timetable."""
    s = Session(client)
    sample(s, 'repair_demo')
    set_mode(s, 'fresh')
    job = _settled_job(client, s, 'solve')
    bogus = {'status': 'FEASIBLE', 'assignment': {'A': ('T2', 1, 'R'), 'B': ('T2', 1, 'R')}, 'score': None,
             'elapsed': 0.0}
    runs.publish(client.app.state.runtime.store, job, bogus)
    v = view(s)
    assert v['state'] == 'INVALID_RESULT' and v['schedule'] is None and v['quality'] is None
    assert export(s, 'fresh', 'schedule.csv').status_code == 409


def test_responses_emit_no_internals(client):
    """Replaces ExposureTests (fresh result, repair UNSAT/suggestions/feasible, input errors) and
    test_website_security.test_candidate_numeric_gate_and_all_emitted_protos (emitted text part)."""
    texts = []
    s = Session(client)
    sample(s, 'demo')
    run(s)
    texts += [s.client.get('/api/workspace', headers=s.headers).text, s.client.get(
        '/api/workspace/results/fresh', headers=s.headers).text]
    texts.append(export(s, 'fresh', 'report.txt').text)
    r = Session(client)
    sample(r, 'repair_demo')
    texts.append(r.client.get('/api/workspace/baseline', headers=r.headers).text)
    edit(r, {'op': 'lock', 'session_id': 'A'})
    run(r, 'repair')
    v = view(r, 'repair')
    job = r.submit({'kind': 'suggest', 'mode': 'repair', 'expected_fingerprint': r.workspace['fingerprints']['repair'],
                    'result_id': v['result_id'], 'suggest': {'allowed': ['unlock', 'open_room'], 'max_trials': 20,
                                                             'time_limit': 10}}, 'expose-suggest')
    r.wait(job['id'])
    diag = r.submit({'kind': 'diagnose', 'mode': 'repair', 'expected_fingerprint': r.workspace['fingerprints']['repair'],
                     'target': 'result', 'result_id': v['result_id']}, 'expose-diagnose')
    r.wait(diag['id'])
    texts.append(r.client.get('/api/workspace/results/repair', headers=r.headers).text)
    texts.append(r.client.post('/api/workspace/results/repair/explain', headers=r.headers,
                               json={'session_id': 'A', 'day': 'T2', 'start_period': 3, 'room_id': 'R'}).text)
    edit(r, {'op': 'unlock', 'session_ids': ['A']})
    run(r, 'repair')
    texts.append(r.client.get('/api/workspace/results/repair', headers=r.headers).text)
    u = Session(client)
    bad = files_of(REPAIR_DEMO, ('sessions.csv', 'rooms.csv', 'availability.csv'))
    bad['config.json'] = b'{"days": "CANARY C:\\\\secret", "periods_per_day": 3}'
    texts.append(upload(u, bad).text)
    assert_clean(texts)


def test_user_values_are_returned_as_plain_data(session):
    """Replaces ExposureTests.test_markdown_user_values_are_escaped: the API returns user IDs verbatim as
    JSON data and the React app renders them as text nodes (never Markdown/HTML)."""
    evil = '[x](http://canary.invalid)'
    files = {name: (REPAIR_DEMO / name).read_text(encoding='utf-8')
             for name in ('sessions.csv', 'rooms.csv', 'availability.csv', 'config.json', 'previous.csv',
                          'room_unavailability.csv')}
    files = {name: text.replace('\nA,', f'\n{evil},') if name in ('sessions.csv', 'previous.csv') else text
             for name, text in files.items()}
    upload(session, {k: v.encode('utf-8') for k, v in files.items()})
    assert evil in session.workspace['data']['dims']['session_ids']
    frontend = APP_DIR / 'frontend' / 'src'
    sources = '\n'.join(p.read_text(encoding='utf-8') for p in frontend.rglob('*.tsx'))
    assert 'dangerouslySetInnerHTML' not in sources and 'innerHTML' not in sources


def test_unexpected_request_failure_and_debug_environment_leak_nothing(client, caplog):
    """Replaces test_website_security.test_debug_environment_error_log_and_protos and the solver-failure
    part of ExposureTests.test_input_errors_and_unexpected_failures_emit_no_raw_text."""
    s = Session(client)
    secret = f'SYNTHETIC_SECRET_C2 C:\\private\\key {APP_DIR}'
    env = {'DEBUG': '1', 'TIMETABLE_DEBUG': '1'}
    with patch.dict(os.environ, env), caplog.at_level(logging.INFO), \
         patch('backend.app.services.views.workspace_view', side_effect=RuntimeError(secret)):
        from fastapi.testclient import TestClient
        response = TestClient(client.app, raise_server_exceptions=False).get('/api/workspace', headers=s.headers)
    assert response.status_code == 500 and response.json()['error']['code'] == 'system_error'
    assert response.json()['error']['reference'].startswith('E-')
    logged = caplog.text
    assert_clean([response.text])
    assert 'SYNTHETIC_SECRET' not in logged and 'C:\\private' not in logged and 'type=RuntimeError' in logged
