from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from app.settings import get_settings
from app.services.media_intake_service import normalize_media_message
from app.storage.processed_store import has_message, has_status, mark_message, mark_status
from app.storage.repository import append_jsonl
from app.utils.time import utc_now_iso

SETTINGS = get_settings()
RAW_LOG_PATH = SETTINGS.inbound_dir / 'meta_webhooks.jsonl'


def verify_meta_webhook(mode: str | None, token: str | None, challenge: str | None) -> tuple[bool, str]:
    if mode == 'subscribe' and token and token == SETTINGS.meta_verify_token:
        return True, challenge or ''
    return False, 'Verification failed'


def verify_signature(raw_body: bytes, signature: str | None) -> bool:
    if not SETTINGS.meta_enforce_signature or not SETTINGS.meta_app_secret:
        return True
    if not signature or not signature.startswith('sha256='):
        return False
    expected = hmac.new(SETTINGS.meta_app_secret.encode('utf-8'), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature.split('=', 1)[1], expected)


def log_raw_payload(payload: dict[str, Any]) -> None:
    append_jsonl(RAW_LOG_PATH, {'timestamp': utc_now_iso(), 'payload': payload})


def extract_messages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for entry in payload.get('entry', []):
        for change in entry.get('changes', []):
            value = change.get('value', {})
            contacts = value.get('contacts', [])
            profile_name = ''
            wa_id = ''
            if contacts:
                first_contact = contacts[0] or {}
                profile_name = str(first_contact.get('profile', {}).get('name') or '').strip()
                wa_id = str(first_contact.get('wa_id') or '').strip()
            for message in value.get('messages', []) or []:
                msg_type = str(message.get('type') or 'text').strip()
                body = ''
                extra: dict[str, Any] = {}
                if msg_type == 'text':
                    body = str(message.get('text', {}).get('body') or '')
                elif msg_type == 'location':
                    loc = message.get('location', {}) or {}
                    body = str(loc.get('address') or loc.get('name') or loc.get('city') or '').strip() or '[location]'
                    extra = {'lat': loc.get('latitude'), 'lng': loc.get('longitude'), 'address': loc.get('address')}
                elif msg_type == 'button':
                    body = str(message.get('button', {}).get('text') or '').strip() or '[button]'
                elif msg_type == 'interactive':
                    interactive = message.get('interactive', {}) or {}
                    button_reply = interactive.get('button_reply', {}) or {}
                    list_reply = interactive.get('list_reply', {}) or {}
                    body = str(button_reply.get('title') or list_reply.get('title') or '[interactive]').strip()
                elif msg_type in {'image', 'audio', 'document', 'video'}:
                    media = message.get(msg_type, {}) or {}
                    body, media_extra = normalize_media_message(msg_type, media, caption=str(media.get('caption') or '').strip())
                    extra = {**extra, **media_extra}
                out.append(
                    {
                        'message_id': str(message.get('id') or '').strip(),
                        'from_number': str(message.get('from') or wa_id or '').strip(),
                        'profile_name': profile_name,
                        'timestamp': str(message.get('timestamp') or '').strip(),
                        'type': msg_type,
                        'body': body,
                        'raw': message,
                        'extra': extra,
                    }
                )
    return out


def extract_statuses(payload: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for entry in payload.get('entry', []):
        for change in entry.get('changes', []):
            value = change.get('value', {})
            for status in value.get('statuses', []) or []:
                out.append(
                    {
                        'message_id': str(status.get('id') or '').strip(),
                        'status': str(status.get('status') or '').strip().upper(),
                        'recipient_id': str(status.get('recipient_id') or '').strip(),
                        'timestamp': str(status.get('timestamp') or '').strip(),
                        'raw': status,
                    }
                )
    return out


def is_duplicate_message(message_id: str) -> bool:
    return has_message(message_id)


def mark_processed_message(message_id: str) -> None:
    mark_message(message_id)


def process_statuses(payload: dict[str, Any]) -> int:
    count = 0
    for status in extract_statuses(payload):
        status_key = f"{status['message_id']}::{status['status']}"
        if has_status(status_key):
            continue
        append_jsonl(SETTINGS.logs_dir / 'meta_statuses.jsonl', {'timestamp': utc_now_iso(), **status})
        mark_status(status_key)
        count += 1
    return count
