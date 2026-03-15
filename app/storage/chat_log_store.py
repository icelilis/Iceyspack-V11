from __future__ import annotations

from typing import Any

from app.settings import get_settings
from app.storage.repository import append_jsonl
from app.services.operations_sync import trigger_operations_autosync
from app.utils.time import utc_now_iso

SETTINGS = get_settings()
CHAT_LOG_PATH = SETTINGS.logs_dir / 'chat_log.jsonl'


def append_chat_log(phone: str, role: str, message: str, channel: str = '', order_id: str = '', attachment_url: str = '', metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    row = {
        'timestamp': utc_now_iso(),
        'phone': (phone or '').replace('whatsapp:', '').strip(),
        'role': role,
        'message': message,
        'channel': channel,
        'order_id': order_id,
        'attachment_url': attachment_url,
        'metadata': metadata or {},
    }
    append_jsonl(CHAT_LOG_PATH, row)
    trigger_operations_autosync('append_chat_log')
    return row
