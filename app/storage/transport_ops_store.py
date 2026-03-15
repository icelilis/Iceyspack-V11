from __future__ import annotations

from typing import Any

from app.settings import get_settings
from app.storage.repository import append_jsonl, read_json, write_json
from app.services.operations_sync import trigger_operations_autosync
from app.utils.time import utc_now_iso

SETTINGS = get_settings()


def _upsert_json(path, key_field: str, row: dict[str, Any]) -> dict[str, Any]:
    rows = read_json(path, default=[]) or []
    key = str(row.get(key_field) or '').strip()
    if not key:
        raise ValueError(f'{key_field} is required')
    existing_idx = next((i for i, item in enumerate(rows) if str(item.get(key_field) or '').strip() == key), None)
    if existing_idx is None:
        rows.append(row)
    else:
        rows[existing_idx] = {**rows[existing_idx], **row}
    write_json(path, rows)
    return row


def list_transport_requests() -> list[dict[str, Any]]:
    return read_json(SETTINGS.transport_requests_path, default=[]) or []


def save_transport_request(row: dict[str, Any]) -> dict[str, Any]:
    row = {'fecha': row.get('fecha') or utc_now_iso(), **row}
    out = _upsert_json(SETTINGS.transport_requests_path, 'solicitud_id', row)
    trigger_operations_autosync('save_transport_request')
    return out


def get_transport_request(solicitud_id: str) -> dict[str, Any] | None:
    wanted = str(solicitud_id or '').strip()
    for row in list_transport_requests():
        if str(row.get('solicitud_id') or '').strip() == wanted:
            return row
    return None


def list_cargo_quotes() -> list[dict[str, Any]]:
    return read_json(SETTINGS.cargo_quotes_path, default=[]) or []


def save_cargo_quote(row: dict[str, Any]) -> dict[str, Any]:
    row = {'fecha': row.get('fecha') or utc_now_iso(), **row}
    out = _upsert_json(SETTINGS.cargo_quotes_path, 'cotizacion_id', row)
    trigger_operations_autosync('save_cargo_quote')
    return out


def get_cargo_quote(cotizacion_id: str) -> dict[str, Any] | None:
    wanted = str(cotizacion_id or '').strip()
    for row in list_cargo_quotes():
        if str(row.get('cotizacion_id') or '').strip() == wanted:
            return row
    return None


def list_cargo_orders() -> list[dict[str, Any]]:
    return read_json(SETTINGS.cargo_orders_path, default=[]) or []


def save_cargo_order(row: dict[str, Any]) -> dict[str, Any]:
    row = {'fecha': row.get('fecha') or utc_now_iso(), **row}
    out = _upsert_json(SETTINGS.cargo_orders_path, 'orden_carga_id', row)
    trigger_operations_autosync('save_cargo_order')
    return out


def get_cargo_order(orden_carga_id: str) -> dict[str, Any] | None:
    wanted = str(orden_carga_id or '').strip()
    for row in list_cargo_orders():
        if str(row.get('orden_carga_id') or '').strip() == wanted:
            return row
    return None


def append_cargo_movement(row: dict[str, Any]) -> dict[str, Any]:
    row = {'fecha_hora': row.get('fecha_hora') or utc_now_iso(), **row}
    append_jsonl(SETTINGS.cargo_movements_path, row)
    trigger_operations_autosync('append_cargo_movement')
    return row


def list_cargo_movements() -> list[dict[str, Any]]:
    if not SETTINGS.cargo_movements_path.exists():
        return []
    import json
    out = []
    with SETTINGS.cargo_movements_path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            out.append(json.loads(line))
    return out
