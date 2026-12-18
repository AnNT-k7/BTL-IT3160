"""Public API/export contracts for decoded identifiers and optional display fields."""
import csv
import io
import json
import unicodedata

import pytest
from pypdf import PdfReader

from backend.app.domain.xlsx import files_to_workbook
from conftest import run
from support import csv_files
from test_encoding import ECTT, named_files


def upload(client, files):
    return client.post('/api/datasets', files=[('files', (n, t.encode('utf-8'))) for n, t in files.items()])


@pytest.mark.parametrize('workbook', [False, True])
def test_display_fields_survive_upload_schedule_and_exports(client, workbook):
    files = named_files()
    response = (client.post('/api/datasets', files=[('files', ('input.xlsx', files_to_workbook(files)))])
                if workbook else upload(client, files))
    assert response.status_code == 201, response.text
    data = response.json()
    assert {c['id']: c['course_name'] for c in data['dims']['courses']} == {'IT1': 'Trí tuệ nhân tạo', 'IT2': 'Toán'}
    info = next(s for s in data['dims']['sessions'] if s['id'] == 'L01-B1')
    assert (info['course_name'], info['class_code'], info['class_type']) == ('Trí tuệ nhân tạo', 'L01', 'LT')
    table = client.get(f"/api/datasets/{data['id']}/tables/sessions", params={'q': 'Trí tuệ'}).json()
    assert table['total'] == 1
    assert {'course_name', 'class_code', 'class_type'} <= set(table['columns'])
    job = run(client, data['id'], pool_size=2)
    assert job['state'] == 'succeeded' and job['result']['status'] == 'FEASIBLE', job
    page = client.get(f"/api/jobs/{job['id']}/schedules").json()
    assert '⟦' not in json.dumps([page, job['result']['findings']], ensure_ascii=False)
    for item in page['schedules']:
        assert {r['session_code'] for r in item['records']} == {'L01-B1', 'L02-B1'}
        for row in item['records']:
            assert row['course_code'] in ('IT1', 'IT2')
            assert row['room'] in ('D3-101', 'D9-201')
            assert row['teacher'] in ('GV1', 'GV2')
            assert row['class_code'] in ('L01', 'L02')
            assert row['course_name'] in ('Trí tuệ nhân tạo', 'Toán')
    for name in ('all.csv', 'sheet-1.csv'):
        response = client.get(f"/api/jobs/{job['id']}/export/{name}")
        assert response.status_code == 200
        text = response.content.decode('utf-8-sig')
        assert '⟦' not in text
        rows = list(csv.DictReader(io.StringIO(text)))
        assert {r['Mã buổi'] for r in rows} == {'L01-B1', 'L02-B1'}
        assert {r['Mã học phần'] for r in rows} == {'IT1', 'IT2'}
        assert {r['Tên học phần'] for r in rows} == {'Trí tuệ nhân tạo', 'Toán'}
        assert {r['Phòng'] for r in rows} <= {'D3-101', 'D9-201'}
    response = client.get(f"/api/jobs/{job['id']}/export/schedule-1.pdf")
    assert response.status_code == 200
    text = '\n'.join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages)
    assert '⟦' not in text and 'IT1' in text and 'D3-101' in text


def test_ectt_schedules_and_sheets_hide_generated_session_ids(client):
    response = upload(client, {'input.ectt': ECTT})
    assert response.status_code == 201, response.text
    job = run(client, response.json()['id'], pool_size=1)
    assert job['result']['status'] == 'FEASIBLE', job
    page = client.get(f"/api/jobs/{job['id']}/schedules").json()
    for row in page['schedules'][0]['records']:
        assert row['session_code'] == '' and row['lecture'].startswith('buổi ')
        assert row['course_code'] in ('IT1', 'IT2') and row['day'] in ('Ngày 1', 'Ngày 2')
    for name in ('all.csv', 'sheet-1.csv'):
        text = client.get(f"/api/jobs/{job['id']}/export/{name}").content.decode('utf-8-sig')
        assert '⟦' not in text and '#1' not in text and 'buổi 1' in text


def test_unsat_findings_have_original_codes(client):
    response = upload(client, csv_files(overload=True))
    assert response.status_code == 201, response.text
    job = run(client, response.json()['id'])
    assert job['result']['status'] == 'UNSAT'
    findings = job['result']['findings']
    assert findings and any('GV01' in f['message'] for f in findings)
    assert '⟦' not in json.dumps(findings, ensure_ascii=False)


@pytest.mark.parametrize('workbook', [False, True])
def test_case_only_codes_are_rejected_on_upload(client, workbook):
    files = named_files()
    files['rooms.csv'] += 'd3-101,35,normal\n'
    response = (client.post('/api/datasets', files=[('files', ('input.xlsx', files_to_workbook(files)))])
                if workbook else upload(client, files))
    assert response.status_code == 422, response.text
    assert 'hoa/thường' in response.text
    assert 'dòng 3 và 4' in response.text


def test_upload_normalizes_unicode_before_reference_checks(client):
    files = {n: t.replace('D3-101', 'Phòng-101') for n, t in named_files().items()}
    files['locked_sessions.csv'] = unicodedata.normalize('NFD', files['locked_sessions.csv'])
    response = upload(client, files)
    assert response.status_code == 201, response.text
