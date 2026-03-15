from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.settings import get_settings
from app.utils.time import utc_now_iso

SETTINGS = get_settings()
SYSTEM_LOG_PATH = SETTINGS.logs_dir / 'system_events.jsonl'
ERROR_LOG_PATH = SETTINGS.logs_dir / 'errors.jsonl'
ADMIN_AUDIT_PATH = SETTINGS.logs_dir / 'admin_audit.jsonl'


def _append(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')


def log_runtime_event(event: str, payload: dict[str, Any] | None = None, channel: str = 'system') -> None:
    _append(
        SYSTEM_LOG_PATH,
        {
            'timestamp': utc_now_iso(),
            'channel': channel,
            'event': event,
            'payload': payload or {},
        },
    )


def log_runtime_error(event: str, error: Exception | str, payload: dict[str, Any] | None = None, channel: str = 'system') -> None:
    _append(
        ERROR_LOG_PATH,
        {
            'timestamp': utc_now_iso(),
            'channel': channel,
            'event': event,
            'error': str(error),
            'payload': payload or {},
        },
    )


def log_admin_audit(action: str, payload: dict[str, Any] | None = None) -> None:
    _append(
        ADMIN_AUDIT_PATH,
        {
            'timestamp': utc_now_iso(),
            'action': action,
            'payload': payload or {},
        },
    )


def read_jsonl(path: Path, limit: int | None = None) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    if limit and limit > 0:
        return rows[-limit:]
    return rows
