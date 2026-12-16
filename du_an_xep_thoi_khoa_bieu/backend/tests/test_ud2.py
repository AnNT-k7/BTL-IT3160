"""CB-CTT web upload -> spawned solve -> verified result and export."""
import copy


TEXT = b'''Name: web-ud2
Courses: 2
Rooms: 2
Days: 2
Periods_per_day: 2
Curricula: 2
Min_Max_Daily_Lectures: 2 5
UnavailabilityConstraints: 1
RoomConstraints: 0
COURSES:
A T 1 1 20 0
B T 1 1 5 0
ROOMS:
R1 10 0
R2 30 0
CURRICULA:
C1 2 A B
C2 1 A
UNAVAILABILITY_CONSTRAINTS:
B 1 1
ROOM_CONSTRAINTS:
END.
'''


def upload(session, content=TEXT):
    return session.mutate('POST', '/api/workspace/data/files',
                          files=[('files', ('comp-mini.ectt', content, 'application/octet-stream'))])


def test_ud2_upload_and_course_table(session):
    body = upload(session).json()
    assert body['data']['status'] == 'READY'
    assert body['data']['formulation'] == 'ud2'
    assert body['data']['required'] == ['instance.ectt']
    assert body['mode'] == 'fresh'
    table = session.client.get('/api/workspace/data/tables/availability', headers=session.headers)
    assert table.status_code == 200
    assert table.json()['columns'] == ['course_id', 'day', 'period', 'available']
    assert table.json()['rows'] == [['B', 'D1', 2, False]]
    assert session.workspace['data']['summary']['groups'] == 2


def test_ud2_fresh_job_quality_is_correct_and_exportable(session):
    upload(session)
    job = session.submit({'kind': 'solve', 'expected_fingerprint': session.workspace['fingerprints']['fresh']})
    done = session.wait(job['id'])
    assert done['state'] == 'succeeded', done
    response = session.client.get('/api/workspace/results/fresh', headers=session.headers)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['quality']['formulation'] == 'ud2'
    q = result['quality']
    assert q['total'] == q['room_capacity'] + q['room_stability'] + 5 * q['min_working_days'] + 2 * q['isolated_lectures']
    exported = session.client.get('/api/workspace/results/fresh/export/report.txt', headers=session.headers)
    assert exported.status_code == 200
    assert 'UD2:' in exported.text


def test_ud2_keeps_fixed_model_and_rejects_repair(session):
    upload(session)
    session.mutate('PUT', '/api/workspace/mode', json={'mode': 'repair'}, expect=409)
    settings = copy.deepcopy(session.workspace['settings'])
    settings['weights']['late_periods'] = 99
    session.mutate('PUT', '/api/workspace/settings', json=settings, expect=422)


def test_ud2_input_caps_and_mixed_upload(session):
    body = upload(session, TEXT.replace(b'A T 1', b'A T 999999999')).json()
    assert body['data']['status'] == 'INPUT_INVALID'
    mixed = session.mutate('POST', '/api/workspace/data/files', files=[
        ('files', ('a.ectt', TEXT, 'application/octet-stream')),
        ('files', ('rooms.csv', b'room_id,capacity,room_type\nR,10,normal\n', 'text/csv'))]).json()
    assert mixed['data']['status'] == 'INPUT_INVALID'
