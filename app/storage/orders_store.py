from __future__ import annotations
from typing import Any

from app.settings import get_settings
from app.storage.repository import read_json, write_json
from app.utils.time import utc_now_iso
from app.services.operations_sync import trigger_operations_autosync

SETTINGS = get_settings()
ORDERS_PATH = SETTINGS.orders_dir / "orders.json"


def list_orders() -> list[dict[str, Any]]:
    return read_json(ORDERS_PATH, default=[]) or []


def save_order(order: dict[str, Any]) -> dict[str, Any]:
    orders = list_orders()
    existing_idx = next((i for i, row in enumerate(orders) if row.get("order_id") == order.get("order_id")), None)
    order["updated_at"] = utc_now_iso()
    if "created_at" not in order:
        order["created_at"] = order["updated_at"]
    if existing_idx is None:
        orders.append(order)
    else:
        orders[existing_idx] = order
    write_json(ORDERS_PATH, orders)
    trigger_operations_autosync('save_order')
    return order


def get_order(order_id: str) -> dict[str, Any] | None:
    for row in list_orders():
        if row.get("order_id") == order_id:
            return row
    return None


def update_order(order_id: str, **changes: Any) -> dict[str, Any] | None:
    order = get_order(order_id)
    if not order:
        return None
    order.update(changes)
    return save_order(order)
