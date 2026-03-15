from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.settings import get_settings
from app.storage.repository import ensure_runtime_dirs

SETTINGS = get_settings()


def _cleanup_warehouse() -> None:
    for path in [
        SETTINGS.storage_inventory_path,
        SETTINGS.storage_movements_path,
        SETTINGS.storage_billing_path,
        SETTINGS.packages_hub_path,
        SETTINGS.hub_movements_path,
    ]:
        if path.exists():
            path.unlink()


def test_public_address_catalog_exposes_structured_options():
    client = TestClient(app)
    r = client.get('/api/public/address/catalog', params={'city': 'Santiago'})
    assert r.status_code == 200
    data = r.json()
    assert 'SANTIAGO' in data['cities']
    assert isinstance(data['sectors'], list)
    assert any(item for item in data['sectors'])


def test_storage_movement_updates_inventory_and_billing():
    ensure_runtime_dirs()
    _cleanup_warehouse()
    client = TestClient(app)
    headers = {'x-admin-token': SETTINGS.admin_token}

    move_resp = client.post(
        '/api/admin/storage/movements',
        headers=headers,
        json={
            'tipo_movimiento': 'RECEPCION',
            'cliente_id': 'CLIENTE-DEMO',
            'sku': 'SKU-DEMO-001',
            'hub_id': 'HUB-SCL-01',
            'location_id_destino': 'HUB-SCL-01-ALM-A-01-01',
            'cantidad': 2,
            'usuario': 'tester',
            'observacion': 'ingreso prueba',
        },
    )
    assert move_resp.status_code == 200

    inv_resp = client.get('/api/admin/storage/inventory', headers=headers)
    assert inv_resp.status_code == 200
    inventory = inv_resp.json()
    assert any(row['cliente_id'] == 'CLIENTE-DEMO' and row['sku'] == 'SKU-DEMO-001' and float(row['cantidad_en_stock']) == 2.0 for row in inventory)

    billing_resp = client.post('/api/admin/storage/billing/rebuild', headers=headers)
    assert billing_resp.status_code == 200
    billing_rows = billing_resp.json()['rows']
    demo_row = next(row for row in billing_rows if row['cliente_id'] == 'CLIENTE-DEMO')
    assert demo_row['modelo_cobro'] == 'unidad'
    assert float(demo_row['monto_storage_base_RD$']) == 349.99
    assert float(demo_row['monto_servicios_RD$']) == 20.0
    assert float(demo_row['total_factura_RD$']) == 369.99

    capacity_resp = client.get('/api/admin/hubs/capacity', headers=headers)
    assert capacity_resp.status_code == 200
    capacity_rows = capacity_resp.json()
    assert any(row['hub_id'] == 'HUB-SCL-01' and row['zona'] == 'ALM' for row in capacity_rows)
