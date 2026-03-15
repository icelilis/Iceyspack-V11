from __future__ import annotations

from pathlib import Path
from shutil import copyfile

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from app.services import operations_sync
from app.storage.events_store import append_event
from app.storage.orders_store import save_order
from app.storage.repository import ensure_runtime_dirs
from app.utils.time import utc_now_iso


ADMIN_HEADERS = {'x-admin-token': 'changeme'}


def _reset_runtime():
    base = Path(__file__).resolve().parent.parent / 'runtime'
    for rel in ['orders/orders.json', 'events/events.jsonl', 'logs/outbound_messages.jsonl']:
        path = base / rel
        if path.exists():
            path.unlink()


def test_tracking_payload_exposes_public_fields(tmp_path, monkeypatch):
    ensure_runtime_dirs()
    _reset_runtime()
    template = Path(__file__).resolve().parent.parent / 'workbooks' / 'IceysPack_Operaciones_Santiago_PRO.xlsx'
    target = tmp_path / 'ops_tracking.xlsx'
    copyfile(template, target)
    monkeypatch.setattr(operations_sync, 'resolve_operations_workbook_path', lambda: target)

    client = TestClient(app)
    response = client.post(
        '/api/public/orders',
        json={
            'customer_name': 'Ana',
            'customer_phone': '18095550000',
            'pickup_text': 'Villa Olga',
            'dropoff_text': 'Pekin',
            'city': 'Santiago',
            'source': 'website',
        },
    )
    assert response.status_code == 200
    order = response.json()

    tracking = client.get(f"/api/tracking/{order['order_id']}")
    assert tracking.status_code == 200
    payload = tracking.json()
    assert payload['tracking_code'] == order['order_id']
    assert payload['public_status'] == 'Pedido creado'
    assert payload['progress_pct'] == 10


def test_courier_accept_applies_reputation_fee_and_admin_lists_profiles(monkeypatch):
    ensure_runtime_dirs()
    _reset_runtime()
    monkeypatch.setattr(operations_sync, 'autosync_enabled', lambda: False)
    now = utc_now_iso()
    # Seed a strong history for courier M-001 so it upgrades level.
    for idx in range(35):
        oid = f'IP-20260101-{1000 + idx}'
        save_order(
            {
                'order_id': oid,
                'tracking_code': oid,
                'status': 'DELIVERED',
                'customer_name': 'Cliente',
                'customer_phone': f'1809555{1000+idx}',
                'pickup_text': 'Villa Olga',
                'dropoff_text': 'Pekin',
                'pickup_zone': 'NORTE',
                'dropoff_zone': 'SUR',
                'city': 'SANTIAGO',
                'price': 250,
                'courier_id': 'M-001',
                'courier_phone': '+18090000000',
                'courier_name': '(Ejemplo) Juan',
                'created_at': now,
                'updated_at': now,
                'delivered_at': now,
            }
        )
        append_event(oid, 'DELIVERED', actor_role='COURIER', actor_phone='+18090000000', metadata={})

    client = TestClient(app)
    create = client.post(
        '/api/public/orders',
        json={
            'customer_name': 'Nuevo',
            'customer_phone': '18095551111',
            'pickup_text': 'Villa Olga',
            'dropoff_text': 'Pekin',
            'city': 'Santiago',
            'source': 'website',
        },
    )
    assert create.status_code == 200
    order = create.json()

    accept = client.post('/api/admin/courier-command', headers=ADMIN_HEADERS, json={'from_number': '+18090000000', 'body': f'ACEPTO {order["order_id"]}'})
    assert accept.status_code == 200
    updated = next(row for row in client.get('/api/admin/orders', headers=ADMIN_HEADERS).json() if row.get('order_id') == order['order_id'])
    assert updated['courier_id'] == 'M-001'
    assert updated['courier_level'] in {'SILVER', 'GOLD', 'ELITE'}
    assert float(updated['fee_platform_pct']) <= 18.0

    rep = client.get('/api/admin/reputation/couriers/M-001', headers=ADMIN_HEADERS)
    assert rep.status_code == 200
    data = rep.json()
    assert data['completed_orders'] >= 35
    assert data['rating'] >= 4.0
