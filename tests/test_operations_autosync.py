from __future__ import annotations

from pathlib import Path
from shutil import copyfile

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from app.services import operations_sync
from app.storage.repository import ensure_runtime_dirs


def _reset_runtime():
    base = Path(__file__).resolve().parent.parent / 'runtime'
    for rel in ['orders/orders.json', 'events/events.jsonl', 'leads/leads.jsonl', 'logs/chat_log.jsonl', 'logs/outbound_messages.jsonl']:
        path = base / rel
        if path.exists():
            path.unlink()
    sessions = base / 'sessions'
    if sessions.exists():
        for item in sessions.glob('*.json'):
            item.unlink()


def test_create_order_autosync_updates_operations_workbook(tmp_path, monkeypatch):
    ensure_runtime_dirs()
    _reset_runtime()
    template = Path(__file__).resolve().parent.parent / 'workbooks' / 'IceysPack_Operaciones_Santiago_PRO.xlsx'
    target = tmp_path / 'ops_live.xlsx'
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

    wb = load_workbook(target, read_only=True)
    ws = wb['ORDENES']
    values = list(ws.iter_rows(min_row=2, values_only=True))
    order_ids = [row[0] for row in values if row and row[0]] + [row[24] for row in values if row and len(row) > 24 and row[24]]
    assert order['order_id'] in order_ids

    tracking = wb['TRACKING_PUBLIC']
    tracking_ids = [row[1] for row in tracking.iter_rows(min_row=2, values_only=True) if row and row[1]]
    assert order['order_id'] in tracking_ids


def test_message_flow_autosync_updates_chat_log(tmp_path, monkeypatch):
    ensure_runtime_dirs()
    _reset_runtime()
    template = Path(__file__).resolve().parent.parent / 'workbooks' / 'IceysPack_Operaciones_Santiago_PRO.xlsx'
    target = tmp_path / 'ops_chat.xlsx'
    copyfile(template, target)
    monkeypatch.setattr(operations_sync, 'resolve_operations_workbook_path', lambda: target)

    client = TestClient(app)
    response = client.post('/api/messages/inbound', json={'from_number': '18095550123', 'body': 'hola', 'metadata': {'channel': 'TEST'}})
    assert response.status_code == 200

    wb = load_workbook(target, read_only=True)
    ws = wb['CHAT_LOG']
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert any((row[1] == '18095550123' and row[2] == 'user' and row[3] == 'hola') for row in rows if row)
