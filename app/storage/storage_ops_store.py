from __future__ import annotations

from typing import Any

from app.settings import get_settings
from app.storage.repository import append_jsonl, read_json, write_json
from app.services.operations_sync import trigger_operations_autosync
from app.services.storage_billing_service import enrich_inventory_row, rebuild_storage_billing
from app.utils.time import utc_now_iso

SETTINGS = get_settings()


def list_storage_inventory() -> list[dict[str, Any]]:
    return read_json(SETTINGS.storage_inventory_path, default=[]) or []


def _inventory_key(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(row.get('cliente_id') or '').strip(),
        str(row.get('sku') or '').strip(),
        str(row.get('hub_id') or '').strip(),
        str(row.get('location_id') or '').strip(),
    )


def _save_inventory_rows(rows: list[dict[str, Any]]) -> None:
    write_json(SETTINGS.storage_inventory_path, rows)


def upsert_storage_inventory(row: dict[str, Any]) -> dict[str, Any]:
    rows = list_storage_inventory()
    row = enrich_inventory_row({'fecha_snapshot': row.get('fecha_snapshot') or utc_now_iso(), **row})
    key = _inventory_key(row)
    if not all(key):
        raise ValueError('cliente_id, sku, hub_id and location_id are required')
    existing_idx = next((i for i, item in enumerate(rows) if _inventory_key(item) == key), None)
    if existing_idx is None:
        rows.append(row)
    else:
        rows[existing_idx] = {**enrich_inventory_row(rows[existing_idx]), **row}
    _save_inventory_rows(rows)
    rebuild_storage_billing(period=(row.get('fecha_snapshot') or '')[:7] or None, persist=True)
    trigger_operations_autosync('upsert_storage_inventory')
    return row


def _adjust_inventory_quantity(cliente_id: str, sku: str, hub_id: str, location_id: str, delta: float, base_row: dict[str, Any]) -> dict[str, Any] | None:
    if not all([cliente_id, sku, hub_id, location_id]):
        return None
    rows = list_storage_inventory()
    target_key = (cliente_id.strip(), sku.strip(), hub_id.strip(), location_id.strip())
    found_idx = next((i for i, item in enumerate(rows) if _inventory_key(item) == target_key), None)
    if found_idx is None:
        current_qty = 0.0
        current_row = {
            'cliente_id': cliente_id,
            'sku': sku,
            'hub_id': hub_id,
            'location_id': location_id,
            'cantidad_en_stock': 0,
            'estado_stock': 'ACTIVO',
            'observacion': base_row.get('observacion') or '',
        }
        rows.append(current_row)
        found_idx = len(rows) - 1
    else:
        current_row = rows[found_idx]
        try:
            current_qty = float(current_row.get('cantidad_en_stock') or 0)
        except Exception:
            current_qty = 0.0
    new_qty = max(0.0, current_qty + delta)
    current_row = {
        **current_row,
        'fecha_snapshot': base_row.get('fecha') or utc_now_iso(),
        'cliente_id': cliente_id,
        'sku': sku,
        'hub_id': hub_id,
        'location_id': location_id,
        'cantidad_en_stock': new_qty,
        'estado_stock': 'VACIO' if new_qty <= 0 else (base_row.get('estado_stock') or 'ACTIVO'),
        'observacion': base_row.get('observacion') or current_row.get('observacion') or '',
    }
    rows[found_idx] = enrich_inventory_row(current_row)
    _save_inventory_rows(rows)
    return rows[found_idx]


def _apply_storage_movement(row: dict[str, Any]) -> list[dict[str, Any]]:
    tipo = str(row.get('tipo_movimiento') or '').strip().upper()
    cliente_id = str(row.get('cliente_id') or '').strip()
    sku = str(row.get('sku') or '').strip()
    hub_id = str(row.get('hub_id') or '').strip()
    origen = str(row.get('location_id_origen') or '').strip()
    destino = str(row.get('location_id_destino') or '').strip()
    qty = float(row.get('cantidad') or 0)
    if qty < 0:
        qty = abs(qty)
    changed: list[dict[str, Any]] = []
    if tipo in {'TRASLADO', 'TRANSFER', 'MOVE'}:
        if origen:
            item = _adjust_inventory_quantity(cliente_id, sku, hub_id, origen, -qty, row)
            if item:
                changed.append(item)
        if destino:
            item = _adjust_inventory_quantity(cliente_id, sku, hub_id, destino, qty, row)
            if item:
                changed.append(item)
        return changed
    if tipo in {'RECEPCION', 'INGRESO', 'ADD', 'AJUSTE_POSITIVO', 'PUTAWAY'}:
        target = destino or origen
        item = _adjust_inventory_quantity(cliente_id, sku, hub_id, target, qty if qty else 1.0, row)
        if item:
            changed.append(item)
        return changed
    if tipo in {'PICK', 'PICKING', 'SALIDA', 'EGRESO', 'DESPACHO', 'CONSUMO', 'AJUSTE_NEGATIVO'}:
        source = origen or destino
        item = _adjust_inventory_quantity(cliente_id, sku, hub_id, source, -(qty if qty else 1.0), row)
        if item:
            changed.append(item)
        return changed
    return changed


def append_storage_movement(row: dict[str, Any], apply_inventory: bool = True) -> dict[str, Any]:
    fecha = row.get('fecha') or utc_now_iso()
    period = str(row.get('periodo_yyyy_mm') or str(fecha)[:7]).strip()
    row = {'fecha': fecha, 'periodo_yyyy_mm': period, **row}
    append_jsonl(SETTINGS.storage_movements_path, row)
    if apply_inventory:
        _apply_storage_movement(row)
        rebuild_storage_billing(period=period, persist=True)
    trigger_operations_autosync('append_storage_movement')
    return row


def list_storage_movements() -> list[dict[str, Any]]:
    if not SETTINGS.storage_movements_path.exists():
        return []
    import json
    out = []
    with SETTINGS.storage_movements_path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            out.append(json.loads(line))
    return out
