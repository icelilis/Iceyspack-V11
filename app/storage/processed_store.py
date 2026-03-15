from __future__ import annotations

from pathlib import Path

from app.settings import get_settings
from app.storage.repository import read_json, write_json
from app.utils.time import utc_now_iso

SETTINGS = get_settings()
MESSAGES_PATH = SETTINGS.processed_dir / 'messages.json'
STATUSES_PATH = SETTINGS.processed_dir / 'statuses.json'


def _load(path: Path) -> dict[str, str]:
    return read_json(path, default={}) or {}


def _save(path: Path, data: dict[str, str]) -> None:
    write_json(path, data)


def has_message(message_id: str) -> bool:
    if not message_id:
        return False
    return message_id in _load(MESSAGES_PATH)


def mark_message(message_id: str) -> None:
    if not message_id:
        return
    data = _load(MESSAGES_PATH)
    data[message_id] = utc_now_iso()
    _save(MESSAGES_PATH, data)


def has_status(status_id: str) -> bool:
    if not status_id:
        return False
    return status_id in _load(STATUSES_PATH)


def mark_status(status_id: str) -> None:
    if not status_id:
        return
    data = _load(STATUSES_PATH)
    data[status_id] = utc_now_iso()
    _save(STATUSES_PATH, data)
