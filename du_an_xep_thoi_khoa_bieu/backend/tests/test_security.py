"""Transport guards kept from the previous app: host/origin checks, size cap, headers,
and no raw exception text in responses."""
from fastapi.testclient import TestClient

from backend.app.config import load_settings
from backend.app.main import create_app


def test_foreign_host_and_origin_are_rejected(client):
    with TestClient(create_app(load_settings(), dist_dir=None), base_url='http://evil.example') as other:
        assert other.get('/api/health').status_code == 400
    response = client.post('/api/datasets/sample', json={'name': 'comp01'}, headers={'Origin': 'http://evil.example'})
    assert response.status_code == 403


def test_request_size_cap(client):
    response = client.post('/api/datasets', content=b'x' * (10 * 1024 * 1024),
                           headers={'Content-Type': 'application/octet-stream'})
    assert response.status_code == 413


def test_security_headers_and_no_store(client):
    response = client.get('/api/health')
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert response.headers['cache-control'] == 'no-store'


def test_unknown_api_route_and_bad_json(client):
    assert client.get('/api/nope').status_code == 404
    response = client.post('/api/datasets/sample', content=b'{bad', headers={'Content-Type': 'application/json'})
    assert response.status_code == 422 and 'bad' not in response.text
