import sys
import time
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2]
for path in (APP_DIR, APP_DIR / 'tests'):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import load_settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402

TERMINAL = ('succeeded', 'failed', 'cancelled')


@pytest.fixture(scope='module')
def client():
    with TestClient(create_app(load_settings(), dist_dir=None), base_url='http://127.0.0.1') as c:
        yield c


def wait(client, job_id, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        job = client.get(f'/api/jobs/{job_id}').json()
        if job['state'] in TERMINAL:
            return job
        time.sleep(0.2)
    raise AssertionError('job did not finish')


def upload_csv(client, **kw):
    """Upload the in-memory CSV dataset of tests/support.py (no data files are kept on disk)."""
    from support import csv_files
    files = [('files', (name, text.encode('utf-8'))) for name, text in csv_files(**kw).items()]
    response = client.post('/api/datasets', files=files)
    assert response.status_code == 201, response.text
    return response.json()


def sample(client, name='comp01'):
    response = client.post('/api/datasets/sample', json={'name': name})
    assert response.status_code == 201, response.text
    return response.json()


def run(client, dataset_id, constraints=None, **options):
    body = {'constraints': constraints or {}, 'options': {'time_limit': 3, **options}}
    response = client.post(f'/api/datasets/{dataset_id}/jobs', json=body)
    assert response.status_code == 202, response.text
    return wait(client, response.json()['id'])
