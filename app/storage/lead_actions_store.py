from __future__ import annotations

from typing import Any

from app.settings import get_settings
from app.storage.repository import append_jsonl
from app.utils.time import utc_now_iso

SETTINGS = get_settings()
LEAD_ACTIONS_PATH = SETTINGS.leads_dir / 'lead_actions.jsonl'


def save_lead_action(lead_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    row = {
        'timestamp': utc_now_iso(),
        'lead_id': lead_id,
        **payload,
    }
    append_jsonl(LEAD_ACTIONS_PATH, row)
    return row


def list_lead_actions() -> list[dict[str, Any]]:
    if not LEAD_ACTIONS_PATH.exists():
        return []
    rows: list[dict[str, Any]] = []
    with LEAD_ACTIONS_PATH.open('r', encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                import json
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows
