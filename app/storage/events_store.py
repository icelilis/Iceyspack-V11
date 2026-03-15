from __future__ import annotations
from typing import Any

from app.settings import get_settings
from app.storage.repository import append_jsonl
from app.utils.time import utc_now_iso
from app.services.operations_sync import trigger_operations_autosync

SETTINGS = get_settings()
EVENTS_PATH = SETTINGS.events_dir / "events.jsonl"


def append_event(order_id: str, event: str, actor_role: str, actor_phone: str = "", metadata: dict[str, Any] | None = None) -> None:
    append_jsonl(
        EVENTS_PATH,
        {
            "timestamp": utc_now_iso(),
            "order_id": order_id,
            "event": event,
            "actor_role": actor_role,
            "actor_phone": actor_phone,
            "metadata": metadata or {},
        },
    )
    trigger_operations_autosync('append_event')


def list_events(order_id: str | None = None) -> list[dict[str, Any]]:
    if not EVENTS_PATH.exists():
        return []
    rows: list[dict[str, Any]] = []
    with EVENTS_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            import json
            row = json.loads(line)
            if order_id and row.get("order_id") != order_id:
                continue
            rows.append(row)
    return rows
