from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.media_intake_service import can_route_message, normalize_inbound_body
from app.settings import get_settings
from app.utils.runtime_logging import ADMIN_AUDIT_PATH

SETTINGS = get_settings()


def test_audio_inbound_uses_transcription() -> None:
    body, meta = normalize_inbound_body('', {'type': 'audio', 'transcript': 'Necesito un envío desde Villa Olga a Pekín'})
    assert body == 'Necesito un envío desde Villa Olga a Pekín'
    assert meta['body_source'] == 'transcript'
    assert can_route_message(meta['message_type'], meta['body_source'], body) is True


def test_image_without_text_requires_followup() -> None:
    body, meta = normalize_inbound_body('', {'type': 'image'})
    assert 'Recibí tu imagen' in body
    assert meta['body_source'] == 'placeholder'
    assert can_route_message(meta['message_type'], meta['body_source'], body) is False


def test_admin_mutation_creates_audit_log() -> None:
    if ADMIN_AUDIT_PATH.exists():
        ADMIN_AUDIT_PATH.unlink()

    client = TestClient(app)
    headers = {'x-admin-token': SETTINGS.admin_token}
    resp = client.post('/api/admin/reload-data', headers=headers)
    assert resp.status_code == 200

    audit = client.get('/api/admin/audit-log?limit=5', headers=headers)
    assert audit.status_code == 200
    rows = audit.json()
    assert rows
    assert rows[-1]['action'] == 'reload_data'
