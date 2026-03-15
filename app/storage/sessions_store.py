from __future__ import annotations
import re
from pathlib import Path
from typing import Any

from app.settings import get_settings
from app.storage.repository import read_json, write_json
from app.services.operations_sync import trigger_operations_autosync
from app.utils.time import utc_now_iso

SETTINGS = get_settings()


def _session_path(phone: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_+.-]", "_", phone)
    return SETTINGS.sessions_dir / f"{safe}.json"


def load_session(phone: str) -> dict[str, Any]:
    return read_json(_session_path(phone), default={}) or {}


def save_session(phone: str, session: dict[str, Any]) -> None:
    session['updated_at'] = utc_now_iso()
    write_json(_session_path(phone), session)
    trigger_operations_autosync('save_session')


def clear_session(phone: str) -> None:
    path = _session_path(phone)
    if path.exists():
        path.unlink()
        trigger_operations_autosync('clear_session')
