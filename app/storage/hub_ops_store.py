from __future__ import annotations

from typing import Any

from app.settings import get_settings
from app.storage.repository import append_jsonl, read_json, write_json
from app.services.operations_sync import trigger_operations_autosync
from app.utils.time import utc_now_iso

SETTINGS = get_settings()


def list_packages_hub() -> list[dict[str, Any]]:
    return read_json(SETTINGS.packages_hub_path, default=[]) or []


def save_package_hub(row: dict[str, Any]) -> dict[str, Any]:
    rows = list_packages_hub()
    key = str(row.get('package_id') or '').strip()
    if not key:
        raise ValueError('package_id is required')
    row['fecha_ultimo_movimiento'] = row.get('fecha_ultimo_movimiento') or utc_now_iso()
    existing_idx = next((i for i, item in enumerate(rows) if str(item.get('package_id') or '').strip() == key), None)
    if existing_idx is None:
        rows.append(row)
    else:
        rows[existing_idx] = {**rows[existing_idx], **row}
    write_json(SETTINGS.packages_hub_path, rows)
    trigger_operations_autosync('save_package_hub')
    return row


def get_package_hub(package_id: str) -> dict[str, Any] | None:
    wanted = str(package_id or '').strip()
    for row in list_packages_hub():
        if str(row.get('package_id') or '').strip() == wanted:
            return row
    return None


def append_hub_movement(row: dict[str, Any]) -> dict[str, Any]:
    row = {
        'timestamp': utc_now_iso(),
        **row,
    }
    append_jsonl(SETTINGS.hub_movements_path, row)
    trigger_operations_autosync('append_hub_movement')
    return row


def list_hub_movements() -> list[dict[str, Any]]:
    if not SETTINGS.hub_movements_path.exists():
        return []
    import json
    out = []
    with SETTINGS.hub_movements_path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            out.append(json.loads(line))
    return out
