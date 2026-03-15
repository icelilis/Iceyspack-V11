from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_release_audit_and_manifest_endpoints() -> None:
    client = TestClient(app)
    manifest = client.get('/api/public/release/manifest')
    assert manifest.status_code == 200
    manifest_payload = manifest.json()
    assert manifest_payload['ok'] is True
    assert manifest_payload['summary']['total_routes'] >= 1
    assert any(route['path'] == '/api/public/release/audit' for route in manifest_payload['routes'])

    audit = client.get('/api/public/release/audit')
    assert audit.status_code == 200
    audit_payload = audit.json()
    assert audit_payload['ok'] is True
    assert audit_payload['version_closure']['state'] in {'operational_ready', 'operational_minimum', 'not_ready'}
    assert 'release_diff' in audit_payload
    assert audit_payload['summary']['total_routes'] >= 1


def test_release_diff_endpoint_exposes_summary() -> None:
    client = TestClient(app)
    diff = client.get('/api/public/release/diff')
    assert diff.status_code == 200
    payload = diff.json()
    assert 'summary' in payload
