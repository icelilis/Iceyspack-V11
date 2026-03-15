from __future__ import annotations

from typing import Any
from uuid import uuid4

from app.settings import get_settings
from app.storage.repository import append_jsonl
from app.utils.time import utc_now_iso
from app.services.operations_sync import trigger_operations_autosync

SETTINGS = get_settings()
LEADS_PATH = SETTINGS.leads_dir / 'leads.jsonl'


def save_lead(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    payload = dict(payload or {})
    payload.setdefault('lead_id', f"LEAD-{uuid4().hex[:12].upper()}")
    row = {
        'timestamp': utc_now_iso(),
        'kind': kind,
        'payload': payload,
    }
    append_jsonl(LEADS_PATH, row)
    trigger_operations_autosync('save_lead')
    return row
