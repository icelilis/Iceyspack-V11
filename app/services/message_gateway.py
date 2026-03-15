from __future__ import annotations

import json
import re
from typing import Any

import requests

from app.settings import get_settings
from app.utils.time import utc_now_iso
from app.storage.chat_log_store import append_chat_log

SETTINGS = get_settings()
LOG_PATH = SETTINGS.logs_dir / 'outbound_messages.jsonl'


def _normalize_phone(phone: str) -> str:
    phone = (phone or '').replace('whatsapp:', '').strip()
    phone = re.sub(r'[^0-9+]', '', phone)
    if phone.startswith('+'):
        phone = phone[1:]
    return phone


def _log_message(to_number: str, body: str, channel: str, response: Any | None = None, metadata: dict[str, Any] | None = None) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open('a', encoding='utf-8') as f:
        f.write(
            json.dumps(
                {
                    'timestamp': utc_now_iso(),
                    'to': to_number,
                    'channel': channel,
                    'body': body,
                    'response': response,
                    'metadata': metadata or {},
                },
                ensure_ascii=False,
            )
            + '\n'
        )
    meta = metadata or {}
    append_chat_log(
        phone=to_number,
        role='assistant',
        message=body,
        channel=channel,
        order_id=str(meta.get('order_id') or ''),
        attachment_url='',
        metadata={'response': response, **meta},
    )


def _parse_json_or_text(text: str) -> Any:
    try:
        return json.loads(text)
    except Exception:
        return text[:1000]


def _send_via_meta(to_number: str, body: str, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    if not SETTINGS.meta_access_token or not SETTINGS.meta_phone_number_id:
        _log_message(to_number, body, channel='meta_missing_config', metadata=metadata)
        return {'ok': False, 'status_code': 500, 'provider': 'meta', 'error': 'Missing META_ACCESS_TOKEN or META_PHONE_NUMBER_ID'}

    url = f'https://graph.facebook.com/{SETTINGS.meta_api_version}/{SETTINGS.meta_phone_number_id}/messages'
    payload = {
        'messaging_product': 'whatsapp',
        'to': _normalize_phone(to_number),
        'type': 'text',
        'text': {'preview_url': False, 'body': body},
    }
    headers = {
        'Authorization': f'Bearer {SETTINGS.meta_access_token}',
        'Content-Type': 'application/json',
    }
    r = requests.post(url, json=payload, headers=headers, timeout=20)
    parsed = _parse_json_or_text(r.text)
    _log_message(to_number, body, channel='meta', response=parsed, metadata=metadata)
    out = {'ok': r.ok, 'status_code': r.status_code, 'provider': 'meta', 'response': parsed}
    if isinstance(parsed, dict):
        messages = parsed.get('messages') or []
        if messages and isinstance(messages[0], dict):
            out['message_id'] = messages[0].get('id')
    return out


def send_message(to_number: str, body: str, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    provider = SETTINGS.messaging_provider
    if provider == 'meta':
        return _send_via_meta(to_number, body, metadata=metadata)

    _log_message(to_number, body, channel='console', metadata=metadata)
    return {'ok': True, 'status_code': 200, 'provider': 'console'}
