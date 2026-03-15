from __future__ import annotations

from app.data import loaders
from app.services import operations_sync


def test_load_aliases_prefers_google_sheets(monkeypatch):
    monkeypatch.setattr(loaders.SETTINGS, 'google_sheets_enabled', True)
    monkeypatch.setattr(loaders.SETTINGS, 'google_sheets_master_id', 'master123')
    loaders.reset_caches()

    def fake_records(spreadsheet_id: str, worksheet_name: str):
        assert spreadsheet_id == 'master123'
        if worksheet_name == 'ALIASES':
            return [{'alias': 'gurabo', 'codigo': 'STI-GURABO'}]
        return []

    monkeypatch.setattr(loaders, 'worksheet_records', fake_records)
    rows = loaders.load_aliases()
    assert rows and rows[0]['alias'] == 'gurabo'


def test_sync_operations_google_sheet_calls_upserts(monkeypatch):
    monkeypatch.setattr(operations_sync.SETTINGS, 'google_sheets_operations_id', 'ops123')
    monkeypatch.setattr(operations_sync, '_has_runtime_activity', lambda: True)
    monkeypatch.setattr(operations_sync, '_orders_rows', lambda: [{'pedido_id': 'x', 'fecha_hora': '2026-03-07'}])
    monkeypatch.setattr(operations_sync, '_events_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_leads_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_sessions_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_chat_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_tracking_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_packages_hub_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_hub_movements_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_inventory_storage_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_storage_movements_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_billing_storage_rows', lambda: [])
    monkeypatch.setattr(operations_sync, '_capacity_hub_rows', lambda: [])
    calls = []

    def fake_upsert(spreadsheet_id, worksheet_name, rows, key_header, key_field, headers):
        calls.append((spreadsheet_id, worksheet_name, len(rows), len(headers), key_header, key_field))
        return len(rows)

    def fake_append(spreadsheet_id, worksheet_name, rows, signature_headers, headers):
        calls.append((spreadsheet_id, worksheet_name, len(rows), len(headers), tuple(signature_headers), 'append'))
        return len(rows)

    monkeypatch.setattr(operations_sync, 'gs_upsert_rows_by_key', fake_upsert)
    monkeypatch.setattr(operations_sync, 'gs_upsert_rows_by_signature', fake_upsert)
    monkeypatch.setattr(operations_sync, 'gs_append_unique_rows', fake_append)
    out = operations_sync.sync_operations_google_sheet('manual')
    assert out == 'ops123'
    assert any(name == 'ORDENES' for _, name, *_ in calls)
