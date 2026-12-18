"""End-to-end API: dataset admission, optional constraints, solver jobs in child
processes, paginated schedules, exports, infeasibility reporting and cancellation."""
import csv
import io
import time

from timetable_ai.core import Slot, load_text, validate_schedule
from timetable_ai.lns import Constraints, violations

from conftest import TERMINAL, run, sample, upload_csv, wait
from support import csv_files


def schedules(client, job_id, limit=20):
    page = client.get(f'/api/jobs/{job_id}/schedules', params={'offset': 0, 'limit': limit})
    assert page.status_code == 200, page.text
    return page.json()


def assignment_of(item):
    return {r['session_code']: Slot(r['day'], r['start_period'], r['room']) for r in item['records']}


def test_health_and_samples(client):
    assert client.get('/api/health').json()['solver'] == 'lns'
    names = [s['name'] for s in client.get('/api/samples').json()['samples']]
    assert 'comp01' in names and 'comp18_tight_r4' in names


CSV_SAMPLES = {'tkb20262_k71'}


def test_every_sample_is_a_paper_instance_and_loads(client):
    for item in client.get('/api/samples').json()['samples']:
        if item['name'] in CSV_SAMPLES:
            continue
        data = sample(client, item['name'])
        assert data['kind'] == 'sample' and data['formulation'] == 'ud2', item


def test_converted_tkb_sample_loads_with_original_codes_and_names(client):
    data = sample(client, 'tkb20262_k71')
    assert data['kind'] == 'sample' and data['formulation'] != 'ud2'
    assert data['summary']['sessions'] == 179
    assert data['dims']['periods_per_day'] == 12 and len(data['dims']['days']) == 6
    names = {c['id']: c.get('course_name') for c in data['dims']['courses']}
    assert names['JP1120'] == 'Tiếng Nhật 2' and all(names.values())
    table = client.get(f"/api/datasets/{data['id']}/tables/sessions", params={'q': '176606'}).json()
    assert table['total'] >= 1 and any('Tiếng Nhật 2' in row for row in table['rows'])


def test_sample_dataset_view(client):
    data = upload_csv(client)
    assert data['summary']['sessions'] == 20
    assert data['dims']['days'] and data['dims']['periods_per_day'] == 6
    table = client.get(f"/api/datasets/{data['id']}/tables/sessions", params={'q': 'GV01'}).json()
    assert table['total'] >= 1 and all('GV01' in ' '.join(map(str, row)) for row in table['rows'])
    assert client.get(f"/api/datasets/{data['id']}/tables/unknown").status_code == 404
    assert client.get('/api/datasets/nope').status_code == 404


def test_job_returns_many_valid_schedules_under_user_constraints(client):
    data = upload_csv(client)
    cons = {'max_days': 4, 'max_periods_per_day': 6, 'blocked_halves': [[data['dims']['days'][0], 'afternoon']],
            'w_days': 2, 'w_room_changes': 1}
    job = run(client, data['id'], cons, pool_size=6, time_limit=4)
    assert job['state'] == 'succeeded', job
    assert job['result']['status'] == 'FEASIBLE' and job['result']['count'] >= 2
    page = schedules(client, job['id'])
    problem = load_text(csv_files())
    constraints = Constraints.from_dict(cons, problem)
    seen = set()
    for item in page['schedules']:
        assignment = assignment_of(item)
        assert validate_schedule(problem, assignment) == []
        assert violations(problem, constraints, assignment) == []
        assert item['stats']['school_days_max'] <= 4
        seen.add(tuple(sorted(assignment.items())))
    assert len(seen) == len(page['schedules'])
    costs = [item['cost'] for item in page['schedules']]
    assert costs == sorted(costs)


def test_pagination(client):
    data = upload_csv(client)
    job = run(client, data['id'], {'w_days': 1}, pool_size=5)
    first = client.get(f"/api/jobs/{job['id']}/schedules", params={'offset': 0, 'limit': 2}).json()
    second = client.get(f"/api/jobs/{job['id']}/schedules", params={'offset': 2, 'limit': 2}).json()
    assert first['total'] == job['result']['count']
    assert [s['rank'] for s in first['schedules']] == [1, 2]
    assert [s['rank'] for s in second['schedules']] == list(range(3, 3 + len(second['schedules'])))


def test_exports(client):
    data = upload_csv(client)
    job = run(client, data['id'], pool_size=3)
    every = client.get(f"/api/jobs/{job['id']}/export/all.csv")
    assert every.status_code == 200 and every.headers['content-type'].startswith('text/csv')
    rows = list(csv.DictReader(io.StringIO(every.content.decode('utf-8-sig'))))
    assert {r['Lịch'] for r in rows} == {str(i) for i in range(1, job['result']['count'] + 1)}
    single = client.get(f"/api/jobs/{job['id']}/export/schedule-1.csv")
    assert single.status_code == 200 and single.text.startswith('session_id,day,start_period,room_id')
    assert client.get(f"/api/jobs/{job['id']}/export/sheet-1.csv").status_code == 200
    assert client.get(f"/api/jobs/{job['id']}/export/schedule-99.csv").status_code == 404
    assert client.get(f"/api/jobs/{job['id']}/export/../x").status_code == 404


def test_unsat_dataset_reports_proof(client):
    data = upload_csv(client, overload=True)
    job = run(client, data['id'])
    assert job['result']['status'] == 'UNSAT' and job['result']['count'] == 0
    assert any(f['kind'] == 'proof' and 'GV01' in f['message'] for f in job['result']['findings'])
    assert client.get(f"/api/jobs/{job['id']}/schedules").json()['total'] == 0


def test_conflicting_user_option_is_named(client):
    data = upload_csv(client)
    job = run(client, data['id'], {'max_days': 1})
    assert job['result']['status'] == 'UNSAT'
    assert any(f.get('option') == 'max_days' or 'max_days' in f.get('options', []) for f in job['result']['findings'])


def test_invalid_constraints_and_limits_are_rejected(client):
    data = upload_csv(client)
    url = f"/api/datasets/{data['id']}/jobs"
    for body in ({'constraints': {'max_days': 0}},
                 {'constraints': {'blocked_halves': [['XX', 'morning']]}},
                 {'constraints': {'unknown_option': 1}},
                 {'options': {'time_limit': 10_000}},
                 {'options': {'pool_size': 1000}},
                 {'weights': {'late_periods': -1, 'student_gaps': 1, 'preference_penalty': 1}}):
        response = client.post(url, json=body)
        assert response.status_code == 422, (body, response.text)
        assert response.json()['error']['code'] in ('constraints_invalid', 'invalid_request')


def test_cancel_stops_the_child(client):
    data = upload_csv(client, groups=8, per_group=5)
    response = client.post(f"/api/datasets/{data['id']}/jobs",
                           json={'constraints': {'w_days': 3, 'w_room_changes': 2}, 'options': {'time_limit': 60}})
    job_id = response.json()['id']
    end = time.time() + 30
    while client.get(f'/api/jobs/{job_id}').json()['state'] != 'running' and time.time() < end:
        time.sleep(0.1)
    started = time.time()
    state = client.post(f'/api/jobs/{job_id}/cancel').json()['state']
    assert state == 'cancelled' and time.time() - started < 10
    job = wait(client, job_id)
    assert job['state'] in TERMINAL and job['result'] is None
    assert client.get(f'/api/jobs/{job_id}/schedules').status_code == 409


def test_weights_override(client):
    data = upload_csv(client)
    body = {'options': {'time_limit': 2, 'pool_size': 2},
            'weights': {'late_periods': 0, 'student_gaps': 0, 'preference_penalty': 0}}
    response = client.post(f"/api/datasets/{data['id']}/jobs", json=body)
    job = wait(client, response.json()['id'])
    assert job['result']['schedules'][0]['cost'] == 0


def test_course_selection_schedules_only_chosen_courses(client):
    data = upload_csv(client)
    courses = [c['id'] for c in data['dims']['courses']]
    chosen = courses[:2]
    response = client.post(f"/api/datasets/{data['id']}/jobs",
                           json={'courses': chosen, 'options': {'time_limit': 2, 'pool_size': 3}})
    job = wait(client, response.json()['id'])
    assert job['result']['status'] == 'FEASIBLE' and job['request']['courses'] == sorted(chosen)
    for item in schedules(client, job['id'])['schedules']:
        assert {r['course_code'] for r in item['records']} == set(chosen)
        expected = sum(c['sessions'] for c in data['dims']['courses'] if c['id'] in chosen)
        assert len(item['records']) == expected
    url = f"/api/datasets/{data['id']}/jobs"
    assert client.post(url, json={'courses': ['NOPE']}).status_code == 422
    assert client.post(url, json={'courses': []}).status_code == 422


def test_group_and_teacher_scope(client):
    data = upload_csv(client)
    group, teacher = data['dims']['groups'][0], data['dims']['teachers'][0]
    url = f"/api/datasets/{data['id']}/jobs"
    job = wait(client, client.post(url, json={'groups': [group], 'options': {'time_limit': 2, 'pool_size': 2}}).json()['id'])
    assert job['result']['status'] == 'FEASIBLE' and job['request']['groups'] == [group]
    for item in schedules(client, job['id'])['schedules']:
        assert item['records'] and all(group in r['groups'] for r in item['records'])
    others = [t for t in data['dims']['teachers'] if t != teacher]       # "loại giảng viên": keep everyone else
    job = wait(client, client.post(url, json={'teachers': others, 'options': {'time_limit': 2, 'pool_size': 2}}).json()['id'])
    assert job['result']['status'] == 'FEASIBLE'
    for item in schedules(client, job['id'])['schedules']:
        assert item['records'] and all(r['teacher'] != teacher for r in item['records'])
    assert client.post(url, json={'teachers': ['NOPE']}).status_code == 422
    assert client.post(url, json={'groups': []}).status_code == 422


def test_pdf_export(client):
    data = upload_csv(client)
    job = run(client, data['id'], pool_size=2)
    response = client.get(f"/api/jobs/{job['id']}/export/schedule-1.pdf",
                          params={'view': 'group', 'key': data['dims']['groups'][0]})
    assert response.status_code == 200 and response.headers['content-type'] == 'application/pdf'
    assert response.content.startswith(b'%PDF') and len(response.content) > 2000
    from pypdf import PdfReader
    text = PdfReader(io.BytesIO(response.content)).pages[0].extract_text()
    assert 'Lịch 1' in text and data['dims']['groups'][0] in text
    assert client.get(f"/api/jobs/{job['id']}/export/schedule-9.pdf").status_code == 404
    assert client.get(f"/api/jobs/{job['id']}/export/schedule-1.pdf", params={'view': 'evil'}).status_code == 422


def test_xlsx_template_endpoint(client):
    response = client.get('/api/samples/template.xlsx')
    assert response.status_code == 200 and response.content[:2] == b'PK'


def test_class_choice_upload(client):
    # two courses of one group, each offered as two alternative classes; C1-L1 has a lab part
    days = ['T2', 'T3']
    files = {'config.json': '{"days": ["T2", "T3"], "periods_per_day": 4}',
             'rooms.csv': 'room_id,capacity,room_type\nP1,40,normal\nP2,40,normal\n',
             'availability.csv': 'teacher_id,day,period,available\n' + ''.join(
                 f'{t},{d},{p},true\n' for t in ('GV01', 'GV02') for d in days for p in range(1, 5)),
             'sessions.csv': 'session_id,course_id,teacher_id,group_id,size,duration,room_type,section\n'
             'A1,C1,GV01,N1,30,2,normal,L1\nA1-TH,C1,GV01,N1,30,1,normal,L1\nA2,C1,GV02,N1,30,2,normal,L2\n'
             'B1,C2,GV02,N1,30,1,normal,L1\nB2,C2,GV01,N1,30,1,normal,L2\n'}
    response = client.post('/api/datasets', files=[('files', (n, t.encode('utf-8'))) for n, t in files.items()])
    assert response.status_code == 201, response.text
    data = response.json()
    assert data['summary']['option_groups'] == 2 and len(data['dims']['option_groups']) == 2
    job = wait(client, client.post(f"/api/datasets/{data['id']}/jobs",
                                   json={'options': {'time_limit': 3, 'pool_size': 5}}).json()['id'])
    assert job['result']['status'] == 'FEASIBLE'
    page = schedules(client, job['id'])
    for item in page['schedules']:
        assert set(item['sections']) == {f"{g['course_id']}/{g['group']}" for g in data['dims']['option_groups']}
        sessions = {r['session_code'] for r in item['records']}
        for key, section in item['sections'].items():
            course = key.split('/')[0]
            assert {r['class_code'] for r in item['records'] if r['course_code'] == course} == {section}
        assert len(sessions) == len(item['records'])
    text = client.get(f"/api/jobs/{job['id']}/export/schedule-1.csv").text
    assert text.count('\n') == len(page['schedules'][0]['records']) + 1
