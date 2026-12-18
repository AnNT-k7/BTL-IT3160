"""Dataset upload: CSV set, Excel workbook (with row-numbered errors), CB-CTT, limits."""

from backend.app.domain.xlsx import files_to_workbook, read_workbook, workbook_to_files
from support import PAPER, csv_files

PAPER_ECTT = PAPER / 'comp' / 'comp01.ectt'


def post(client, files):
    return client.post('/api/datasets', files=[('files', (name, content)) for name, content in files])


def demo_files():
    return [(name, text.encode('utf-8')) for name, text in csv_files().items()]


def test_csv_set_is_accepted(client):
    response = post(client, demo_files())
    assert response.status_code == 201, response.text
    assert response.json()['kind'] == 'csv' and response.json()['summary']['sessions'] == 20


def test_row_errors_are_all_reported_with_file_row_and_column(client):
    files = dict(csv_files())
    lines = files['sessions.csv'].splitlines()
    lines[1] = lines[1].replace(',2,', ',7,', 1)  # duration 7 on row 2
    parts = lines[3].split(',')
    parts[4] = 'abc'                               # size not a number on row 4
    lines[3] = ','.join(parts)
    files['sessions.csv'] = '\n'.join(lines) + '\n'
    files['availability.csv'] = files['availability.csv'].replace('GV01,T2,1,true', 'GV01,CN,1,true', 1)
    response = post(client, [(n, t.encode('utf-8')) for n, t in files.items()])
    assert response.status_code == 422
    issues = response.json()['issues']
    where = {(i.get('file'), i.get('row'), i.get('column')) for i in issues}
    assert ('sessions.csv', 2, 'duration') in where
    assert ('sessions.csv', 4, 'size') in where
    assert ('availability.csv', 2, 'day') in where


def test_missing_and_unknown_files(client):
    response = post(client, [('sessions.csv', b'session_id\n')])
    assert response.status_code == 422
    assert {i['code'] for i in response.json()['issues']} == {'upload.missing'}
    response = post(client, [('evil.exe', b'x')] + demo_files()[:3])
    assert any(i['code'] == 'upload.unsupported' for i in response.json()['issues'])
    assert 'evil' not in response.text


def test_workbook_roundtrip_and_upload(client):
    workbook = files_to_workbook(csv_files())
    sheets = read_workbook(workbook)
    assert {'sessions', 'rooms', 'availability', 'config'} <= set(sheets)
    files = workbook_to_files(workbook)
    assert files['sessions.csv'].splitlines()[0].startswith('session_id,course_id')
    response = post(client, [('du_lieu.xlsx', workbook)])
    assert response.status_code == 201, response.text
    assert response.json()['kind'] == 'xlsx' and response.json()['summary']['sessions'] == 20


def test_workbook_errors_use_sheet_rows(client):
    files = dict(csv_files())
    files['rooms.csv'] = files['rooms.csv'].replace(',60,', ',-5,', 1)
    response = post(client, [('x.xlsx', files_to_workbook(files))])
    assert response.status_code == 422
    assert any(i.get('file') == 'rooms.csv' and i.get('row') == 2 and i.get('column') == 'capacity'
               for i in response.json()['issues'])


def test_broken_workbook_and_zip_bomb_guard(client):
    response = post(client, [('x.xlsx', b'not a zip')])
    assert response.status_code == 422 and response.json()['issues'][0]['code'] == 'upload.workbook'
    import io
    import zipfile
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('xl/big.xml', b'0' * (30 * 1024 * 1024))
    response = post(client, [('x.xlsx', out.getvalue())])
    assert response.status_code == 422 and 'lớn' in response.json()['issues'][0]['message_vi']


def test_cbctt_upload_and_solve(client):
    from conftest import run
    response = post(client, [('comp01.ectt', PAPER_ECTT.read_bytes())])
    assert response.status_code == 201, response.text
    data = response.json()
    assert data['formulation'] == 'ud2' and data['kind'] == 'ectt'
    job = run(client, data['id'], time_limit=15)
    assert job['result']['status'] == 'FEASIBLE'


def test_template_zip(client):
    import io
    import zipfile
    response = client.get('/api/samples/templates.zip')
    names = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
    assert 'mau_du_lieu/sessions.csv' in names and 'mau_du_lieu/mau_du_lieu.xlsx' in names
