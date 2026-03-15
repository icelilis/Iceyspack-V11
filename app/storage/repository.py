from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.settings import get_settings

SETTINGS = get_settings()


def ensure_runtime_dirs() -> None:
    for path in [
        SETTINGS.runtime_dir,
        SETTINGS.sessions_dir,
        SETTINGS.orders_dir,
        SETTINGS.events_dir,
        SETTINGS.logs_dir,
        SETTINGS.inbound_dir,
        SETTINGS.leads_dir,
        SETTINGS.processed_dir,
        SETTINGS.warehouse_dir,
        SETTINGS.transport_dir,
        SETTINGS.billing_dir,
        SETTINGS.mobile_dir,
    ]:
        path.mkdir(parents=True, exist_ok=True)


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    with path.open('r', encoding='utf-8') as f:
        return json.load(f)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')
