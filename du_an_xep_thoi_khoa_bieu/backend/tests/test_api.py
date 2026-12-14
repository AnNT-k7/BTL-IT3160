"""API flow, contract and safety tests against the real app and real spawn jobs."""
import io
import time

from timetable_ai.core import import_csv, load_text, validate_schedule

from backend.app.services.dataset import read_sample

from .conftest import Session


def ready_demo(session, name='demo'):
    session.mutate('POST', '/api/workspace/data/sample', json={'name': name})
    assert session.workspace['data']['status'] == 'READY'
    return session.workspace


def solve(session, key='solve-1'):
    job = session.submit({'kind': 'solve', 'expected_fingerprint': session.workspace['fingerprints']['fresh']}, key)
    return session.wait(job['id'])


# ------------------------------------------------------------------ S1 vertical slice
def test_s1_sample_settings_solve_result_csv(session):
    ready_demo(session)
    settings = session.workspace['settings']
    settings['fresh']['limit'] = 20
    settings['fresh']['optimize'] = False
    session.mutate('PUT', '/api/workspace/settings', json=settings)
    assert session.workspace['settings']['fresh']['limit'] == 20
    job = solve(session)
    assert job['state'] == 'succeeded' and job['published'] is True and job['solver_status'] == 'FEASIBLE'
    view = session.client.get('/api/workspace/results/fresh', headers=session.headers).json()
    assert view['state'] in ('FEASIBLE_LOCAL', 'FEASIBLE_OPTIMAL')
    assert len(view['schedule']['records']) == 24 and view['proof']['feasibility'] == 'validated'
    response = session.client.get('/api/workspace/results/fresh/export/schedule.csv', headers=session.headers)
    assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
    problem = load_text(read_sample('demo'))
    assignment = import_csv(response.text, 'schedule.csv')
    assert len(assignment) == 24 and validate_schedule(problem, assignment) == []
    safe = session.client.get('/api/workspace/results/fresh/export/schedule_safe.csv', headers=session.headers)
    assert safe.status_code == 200 and safe.content.startswith('﻿'.encode())
    report = session.client.get('/api/workspace/results/fresh/export/report.txt', headers=session.headers)
    assert report.status_code == 200 and 'Users' not in report.text


def test_settings_change_makes_result_stale_without_new_job(session):
    ready_demo(session)
    solve(session)
    settings = session.workspace['settings']
    settings['weights']['late_periods'] = settings['weights']['late_periods'] + 1
    session.mutate('PUT', '/api/workspace/settings', json=settings)
    view = session.client.get('/api/workspace/results/fresh', headers=session.headers).json()
    assert view['state'] == 'STALE' and view['schedule'] is None and 'weights' in view['stale_parts']
    export = session.client.get('/api/workspace/results/fresh/export/schedule.csv', headers=session.headers)
    assert export.status_code == 409


def test_repair_demo_flow_has_changes(session):
    ready_demo(session, 'repair_demo')
    assert session.workspace['mode'] == 'repair' and session.workspace['baseline']['status'] == 'selected'
    job = session.submit({'kind': 'repair', 'expected_fingerprint': session.workspace['fingerprints']['repair']}, 'r1')
    job = session.wait(job['id'])
    assert job['state'] == 'succeeded'
    view = session.client.get('/api/workspace/results/repair', headers=session.headers).json()
    assert view['changes'] is not None and view['schedule']['previous_records'] is not None
    changes = session.client.get('/api/workspace/results/repair/export/changes.csv', headers=session.headers)
    assert changes.status_code == 200


def test_edit_ops_bump_revision_and_fingerprint(session):
    ready_demo(session)
    before = session.workspace['fingerprints']['fresh']
    teacher = session.workspace['data']['dims']['teacher_ids'][0]
    day = session.workspace['data']['dims']['days'][0]
    revision = session.workspace['revision']
    session.mutate('PATCH', '/api/workspace/edits',
                   json={'ops': [{'op': 'availability_set', 'teacher_id': teacher, 'day': day, 'period': 1,
                                  'available': False}]})
    assert session.workspace['revision'] == revision + 1
    assert session.workspace['fingerprints']['fresh'] != before
    bad = session.client.patch('/api/workspace/edits', headers=session.match(),
                               json={'ops': [{'op': 'size_set', 'session_id': 'NOPE', 'size': 3}]})
    assert bad.status_code == 422 and session.refresh()['revision'] == revision + 1


# ------------------------------------------------------------------ revisions and idempotency
def test_if_match_required_and_conflict(session):
    response = session.client.put('/api/workspace/mode', json={'mode': 'repair'}, headers=session.headers)
    assert response.status_code == 428
    response = session.client.put('/api/workspace/mode', json={'mode': 'repair'},
                                  headers={**session.headers, 'If-Match': '"999"'})
    assert response.status_code == 409 and response.json()['error']['code'] == 'revision_conflict'


def test_idempotent_replay_and_mismatch(session):
    ready_demo(session)
    body = {'kind': 'solve', 'expected_fingerprint': session.workspace['fingerprints']['fresh']}
    first = session.submit(body, 'same-key')
    session.wait(first['id'])
    # replay is resolved before revision/fingerprint/capacity checks
    replay = session.client.post('/api/workspace/jobs', json=body,
                                 headers={**session.headers, 'If-Match': '"1"', 'Idempotency-Key': 'same-key'})
    assert replay.status_code == 200 and replay.json()['id'] == first['id']
    other = dict(body, expected_fingerprint='0' * 64)
    mismatch = session.client.post('/api/workspace/jobs', json=other,
                                   headers={**session.match(), 'Idempotency-Key': 'same-key'})
    assert mismatch.status_code == 409 and mismatch.json()['error']['code'] == 'idempotency_mismatch'


def test_stale_fingerprint_rejected(session):
    ready_demo(session)
    response = session.client.post('/api/workspace/jobs', json={'kind': 'solve', 'expected_fingerprint': 'a' * 64},
                                   headers={**session.match(), 'Idempotency-Key': 'x1'})
    assert response.status_code == 409 and response.json()['error']['code'] == 'stale_input'


def test_job_is_workspace_scoped(client):
    owner, other = Session(client), Session(client)
    ready_demo(owner)
    job = solve(owner, 'scoped')
    assert client.get(f'/api/jobs/{job["id"]}', headers=other.headers).status_code == 404
    assert client.get('/api/workspace', headers={'X-Workspace-Token': 'x' * 43}).status_code == 404


# ------------------------------------------------------------------ input caps
def _upload(session, files):
    payload = [('files', (name, io.BytesIO(text.encode('utf-8')), 'text/csv')) for name, text in files.items()]
    return session.mutate('POST', '/api/workspace/data/files', files=payload)


def test_upload_ready_and_numeric_cap(session):
    files = read_sample('demo')
    _upload(session, files)
    assert session.workspace['data']['status'] == 'READY'
    rooms = files['rooms.csv'].splitlines()
    rooms[1] = ','.join([rooms[1].split(',')[0], str(2 ** 31), rooms[1].split(',')[2]])
    _upload(session, {'rooms.csv': '\n'.join(rooms) + '\n'})
    data = session.workspace['data']
    assert data['status'] == 'INPUT_INVALID' and data['issues'][0]['code'] == 'cap.cell'
    assert data['issues'][0]['row'] == 2


def test_baseline_upload_long_id_rejected(session):
    ready_demo(session, 'repair_demo')
    text = 'session_id,day,start_period,room_id\n' + 'S' * 129 + ',T2,1,P01\n'
    session.mutate('POST', '/api/workspace/baseline/upload',
                   files={'file': ('previous.csv', io.BytesIO(text.encode()), 'text/csv')})
    assert session.workspace['baseline']['status'] == 'rejected'
    assert session.workspace['fingerprints']['repair'] is None or session.workspace['baseline']['count'] == 0


def test_closed_dto_and_strict_types(session):
    ready_demo(session)
    settings = session.workspace['settings']
    settings['extra'] = 1
    assert session.client.put('/api/workspace/settings', json=settings, headers=session.match()).status_code == 422
    del settings['extra']
    settings['fresh']['optimize'] = 1
    assert session.client.put('/api/workspace/settings', json=settings, headers=session.match()).status_code == 422
    settings['fresh']['optimize'] = True
    settings['fresh']['limit'] = 61
    response = session.client.put('/api/workspace/settings', json=settings, headers=session.match())
    assert response.status_code == 422 and 'input' not in response.text


def test_unsat_diagnose_suggest_apply(session):
    from backend.app.config import DATA_DIR
    folder = DATA_DIR / 'unsat'
    _upload(session, {p.name: p.read_text(encoding='utf-8-sig') for p in folder.iterdir() if p.is_file()})
    assert session.workspace['data']['status'] == 'READY'
    job = solve(session, 'unsat-solve')
    assert job['state'] == 'succeeded' and job['solver_status'] == 'UNSAT'
    view = session.client.get('/api/workspace/results/fresh', headers=session.headers).json()
    assert view['state'] == 'UNSAT' and view['schedule'] is None and view['diagnosis']['status'] == 'not_requested'
    assert session.client.get('/api/workspace/results/fresh/export/schedule.csv',
                              headers=session.headers).status_code == 409
    fingerprint = session.workspace['fingerprints']['fresh']
    diagnose = session.submit({'kind': 'diagnose', 'mode': 'fresh', 'expected_fingerprint': fingerprint,
                               'target': 'result', 'result_id': view['result_id']}, 'unsat-diagnose')
    assert session.wait(diagnose['id'])['state'] == 'succeeded'
    view = session.client.get('/api/workspace/results/fresh', headers=session.headers).json()
    assert view['diagnosis']['status'] == 'done'
    assert view['diagnosis']['proofs'] or view['diagnosis']['evidence']
    suggest = session.submit({'kind': 'suggest', 'mode': 'fresh', 'expected_fingerprint': fingerprint,
                              'result_id': view['result_id'],
                              'suggest': {'allowed': ['unlock', 'open_room', 'open_availability'], 'max_trials': 20,
                                          'time_limit': 10}}, 'unsat-suggest')
    assert session.wait(suggest['id'])['state'] == 'succeeded'
    view = session.client.get('/api/workspace/results/fresh', headers=session.headers).json()
    assert view['suggestions']['status'] == 'done'
    feasible = [item for item in view['suggestions']['items'] if item['status'] == 'FEASIBLE']
    if feasible:  # applying a verified proposal is one revisioned input change; the old result goes stale
        revision = session.workspace['revision']
        session.mutate('POST', f'/api/workspace/results/fresh/suggestions/{feasible[0]["proposal_id"]}/apply',
                       json={'confirm': True, 'result_id': view['result_id']})
        assert session.workspace['revision'] == revision + 1
        assert session.workspace['results']['fresh']['state'] == 'STALE'


# ------------------------------------------------------------------ expiry
def test_results_expire_with_terminal_ttl(client):
    session = Session(client)
    ready_demo(session)
    solve(session, 'expire')
    runtime = client.app.state.runtime
    runtime.reap_once(now=time.time() + runtime.settings.limits.terminal_ttl + 5)
    view = client.get('/api/workspace/results/fresh', headers=session.headers).json()
    assert view['state'] == 'NOT_RUN' and view['schedule'] is None
    workspace = runtime.store.find(session.token)
    assert not workspace.results and not workspace.jobs


# ------------------------------------------------------------------ HTTP safety
def test_http_safety(client):
    assert client.get('/api/nope').status_code == 404
    assert client.get('/api/nope').json()['error']['code'] == 'not_found'
    assert client.get('/api/docs').status_code == 404
    assert client.get('/api/health', headers={'Host': 'evil.example'}).status_code == 400
    blocked = client.post('/api/workspaces', headers={'Origin': 'http://evil.example'})
    assert blocked.status_code == 403
    health = client.get('/api/health')
    assert health.headers['x-content-type-options'] == 'nosniff' and health.headers['cache-control'] == 'no-store'
    big = client.post('/api/workspaces', content=b'x' * (9 * 1024 * 1024 + 1))
    assert big.status_code == 413


# ------------------------------------------------------------------ streamed request cap (R09)
def _small_cap_client():
    from fastapi.testclient import TestClient

    from backend.app.config import Limits, Settings
    from backend.app.main import create_app
    app = create_app(Settings(limits=Limits(max_request_bytes=64), serve_dist=False),
                     allowed_hosts=('testserver',), dist_dir=None)
    return TestClient(app)


def _chunks(*parts):
    def gen():
        yield from parts
    return gen()


def test_streamed_json_over_cap_is_413_without_mutation():
    with _small_cap_client() as client:
        session = Session(client)
        revision = session.workspace['revision']
        response = client.put('/api/workspace/mode', content=_chunks(b'x' * 40, b'y' * 40),
                              headers={**session.match(), 'Content-Type': 'application/json'})
        assert 'content-length' not in {k.lower() for k in response.request.headers}
        assert response.status_code == 413 and response.json()['error']['code'] == 'too_large'
        assert session.refresh()['revision'] == revision and session.workspace['mode'] == 'fresh'


def test_streamed_multipart_over_cap_is_413():
    with _small_cap_client() as client:
        session = Session(client)
        boundary = 'b0undary'
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="rooms.csv"\r\n'
                f'Content-Type: text/csv\r\n\r\n').encode() + b'r' * 60 + f'\r\n--{boundary}--\r\n'.encode()
        response = client.post('/api/workspace/data/files', content=_chunks(body[:50], body[50:]),
                               headers={**session.match(), 'Content-Type': f'multipart/form-data; boundary={boundary}'})
        assert response.status_code == 413 and response.json()['error']['code'] == 'too_large'
        assert session.refresh()['data']['status'] != 'READY'


def test_streamed_json_under_cap_still_parses():
    with _small_cap_client() as client:
        session = Session(client)
        response = client.put('/api/workspace/mode', content=_chunks(b'{"mode":', b'"repair"}'),
                              headers={**session.match(), 'Content-Type': 'application/json'})
        assert response.status_code == 200 and response.json()['mode'] == 'repair'


def test_data_generation_tracks_committed_dataset(session):
    files = read_sample('demo')
    _upload(session, files)
    first = session.workspace['data']['generation']
    _upload(session, {'rooms.csv': files['rooms.csv']})  # identical bytes, same source
    assert session.workspace['data']['generation'] == first
    rooms = files['rooms.csv'].splitlines()
    cells = rooms[1].split(',')
    cells[1] = str(int(cells[1]) + 1)
    rooms[1] = ','.join(cells)
    _upload(session, {'rooms.csv': '\n'.join(rooms) + '\n'})  # changed bytes, still source=upload
    assert session.workspace['source'] == 'upload' and session.workspace['data']['generation'] == first + 1


# ------------------------------------------------------------------ global retained bytes (race)
def _cap_client(cap):
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from backend.app.config import load_settings
    from backend.app.main import create_app
    app = create_app(load_settings(), allowed_hosts=('testserver',), dist_dir=None)
    client = TestClient(app)
    client.__enter__()
    store = app.state.runtime.store
    store.limits = replace(store.limits, max_global_bytes=cap)
    return client, store


def _raw_upload(client, session, payload):
    return client.post('/api/workspace/data/files', headers=session.match(),
                       files=[('files', ('rooms.csv', io.BytesIO(payload), 'text/csv'))])


def test_concurrent_uploads_never_exceed_global_cap():
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from unittest.mock import patch
    client, store = _cap_client(3)
    try:
        a, b = Session(client), Session(client)
        original = store.global_bytes
        barrier = threading.Barrier(2)

        def widened():  # both requests pass the fast pre-check before either commits
            value = original()
            try:
                barrier.wait(0.5)
            except threading.BrokenBarrierError:
                pass
            return value

        with patch.object(store, 'global_bytes', side_effect=widened):
            with ThreadPoolExecutor(2) as pool:
                replies = list(pool.map(lambda s: _raw_upload(client, s, b'xx'), [a, b]))
        assert sorted(r.status_code for r in replies) == [200, 503]
        assert store.global_bytes() == 2 <= 3
        refused = a if replies[0].status_code == 503 else b
        assert refused.refresh()['data']['files'] == []  # nothing committed for the refused upload
    finally:
        client.__exit__(None, None, None)


def test_removal_clear_delete_and_expiry_release_bytes():
    import time as _time
    client, store = _cap_client(10)
    try:
        a = Session(client)
        assert _raw_upload(client, a, b'aaaaaa').status_code == 200
        assert store.global_bytes() == 6
        b = Session(client)
        assert _raw_upload(client, b, b'bbbbbb').status_code == 503  # 12 > 10
        a.refresh()
        a.mutate('DELETE', '/api/workspace/data/files/rooms.csv')
        assert store.global_bytes() == 0
        assert _raw_upload(client, b, b'bbbbbb').status_code == 200
        b.refresh()
        b.mutate('DELETE', '/api/workspace/data/files')
        assert store.global_bytes() == 0
        a.refresh()
        assert _raw_upload(client, a, b'aaaa').status_code == 200 and store.global_bytes() == 4
        a.refresh()
        assert client.delete('/api/workspace', headers=a.match()).status_code == 204
        assert store.global_bytes() == 0
        c = Session(client)
        assert _raw_upload(client, c, b'cccc').status_code == 200 and store.global_bytes() == 4
        runtime = client.app.state.runtime
        runtime.reap_once(now=_time.time() + runtime.settings.limits.workspace_ttl + 5)
        assert store.global_bytes() == 0 and store.held == {}
    finally:
        client.__exit__(None, None, None)
