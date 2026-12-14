import sys
import time
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import load_settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402

TERMINAL = ('succeeded', 'failed', 'cancelled')


class Session:
    """Small helper around one workspace: token header, revision tracking."""

    def __init__(self, client):
        self.client = client
        response = client.post('/api/workspaces')
        assert response.status_code == 201
        body = response.json()
        self.token = body['workspace_token']
        self.workspace = body['workspace']

    @property
    def headers(self):
        return {'X-Workspace-Token': self.token}

    def match(self):
        return {**self.headers, 'If-Match': f'"{self.workspace["revision"]}"'}

    def mutate(self, method, path, expect=200, **kw):
        response = self.client.request(method, path, headers=self.match(), **kw)
        assert response.status_code == expect, response.text
        if expect == 200 and 'revision' in response.json():
            self.workspace = response.json()
        return response

    def refresh(self):
        self.workspace = self.client.get('/api/workspace', headers=self.headers).json()
        return self.workspace

    def submit(self, body, key='k1', expect=202):
        response = self.client.post('/api/workspace/jobs', json=body,
                                    headers={**self.match(), 'Idempotency-Key': key})
        assert response.status_code == expect, response.text
        return response.json()

    def wait(self, job_id, timeout=90):
        end = time.time() + timeout
        while time.time() < end:
            job = self.client.get(f'/api/jobs/{job_id}', headers=self.headers).json()
            if job['state'] in TERMINAL:
                self.refresh()
                return job
            time.sleep(0.1)
        raise AssertionError('job did not finish')


@pytest.fixture(scope='module')
def client():
    app = create_app(load_settings(), allowed_hosts=('testserver',), dist_dir=None)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def session(client):
    return Session(client)
