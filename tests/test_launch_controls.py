from __future__ import annotations

import json
from fastapi.testclient import TestClient

from app.main import app
from app.settings import get_settings
from app.data.loaders import reset_caches

SETTINGS = get_settings()


def _restore_config(raw: str) -> None:
    SETTINGS.config_json.write_text(raw, encoding='utf-8')
    reset_caches()


def test_intake_status_exposes_shift_corridors_and_hubs() -> None:
    client = TestClient(app)
    response = client.get('/api/public/intake/status')
    assert response.status_code == 200
    payload = response.json()
    assert payload['controls']['active_shift'] == 'standard'
    assert payload['controls']['active_shift_label']
    assert any(row['service'] == 'delivery' and row['base_limit'] >= row['limit'] for row in payload['services'])
    assert any(row['code'] == 'PRIMARY' for row in payload['corridors'])
    assert any(row['hub_id'] == 'HUB-STO-01' for row in payload['hubs'])
    assert 'critical_corridors' in payload['summary']
    assert 'critical_hubs' in payload['summary']


def test_campaign_override_and_shift_multiplier_apply_without_code_change() -> None:
    original = SETTINGS.config_json.read_text(encoding='utf-8')
    try:
        cfg = json.loads(original)
        controls = cfg.setdefault('launch', {}).setdefault('intake', {}).setdefault('controls', {})
        controls['active_shift'] = 'conservative'
        controls.setdefault('campaign_overrides', {})['DISPATCH_SCL_STI'] = {
            'active': False,
            'reason': 'Pausa temporal de campaña para pruebas.',
        }
        SETTINGS.config_json.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
        reset_caches()

        client = TestClient(app)
        catalog = client.get('/api/public/intake/catalog')
        assert catalog.status_code == 200
        catalog_payload = catalog.json()
        assert not any(row['code'] == 'DISPATCH_SCL_STI' for row in catalog_payload['campaigns'])
        dispatch_full = next(row for row in catalog_payload['campaigns_all'] if row['code'] == 'DISPATCH_SCL_STI')
        assert dispatch_full['effective_active'] is False
        assert dispatch_full['active_reason']

        status = client.get('/api/public/intake/status')
        assert status.status_code == 200
        status_payload = status.json()
        delivery = next(row for row in status_payload['services'] if row['service'] == 'delivery')
        assert delivery['limit'] < delivery['base_limit']
        assert status_payload['controls']['active_shift'] == 'conservative'
    finally:
        _restore_config(original)
