from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import re
from app.data.loaders import load_config, load_couriers
from app.settings import get_settings
from app.storage.repository import append_jsonl, read_json, read_json as _read_json, write_json
from app.utils.runtime_logging import log_runtime_event
from app.utils.time import utc_now_iso

SETTINGS = get_settings()
MOBILE_DIR = SETTINGS.mobile_dir
USERS_PATH = MOBILE_DIR / 'users_app.json'
AUTH_CHALLENGES_PATH = MOBILE_DIR / 'auth_challenges.json'
AUTH_TOKENS_PATH = MOBILE_DIR / 'auth_tokens.json'
ADDRESSES_PATH = MOBILE_DIR / 'customer_addresses.json'
DRIVER_STATE_PATH = MOBILE_DIR / 'driver_state.json'
PUSH_DEVICES_PATH = MOBILE_DIR / 'push_devices.json'
DRIVER_LOCATIONS_PATH = MOBILE_DIR / 'driver_locations.jsonl'
DRIVER_INCIDENTS_PATH = MOBILE_DIR / 'driver_incidents.jsonl'
DELIVERY_EVIDENCE_PATH = MOBILE_DIR / 'delivery_evidence.jsonl'


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_text(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _normalize_phone(phone: str) -> str:
    cleaned = (phone or '').replace('whatsapp:', '').strip()
    cleaned = re.sub(r'\s+', '', cleaned)
    return cleaned


def _is_email(identifier: str) -> bool:
    return '@' in (identifier or '')


def _contact_key(identifier: str) -> str:
    raw = _safe_text(identifier)
    if not raw:
        return ''
    return raw.lower() if _is_email(raw) else _normalize_phone(raw)


def _title_case_name(value: str) -> str:
    raw = _safe_text(value)
    return ' '.join(part.capitalize() for part in raw.split()) if raw else ''


def _customer_display_name(identifier: str) -> str:
    key = _contact_key(identifier)
    orders = _read_json(SETTINGS.orders_dir / 'orders.json', []) or []
    for row in reversed(orders):
        phone = _contact_key(str(row.get('customer_phone') or ''))
        if phone and phone == key:
            name = _safe_text(row.get('customer_name'))
            if name:
                return name
    return 'Cliente Iceys'


def _driver_defaults(identifier: str) -> dict[str, Any]:
    key = _contact_key(identifier)
    for row in load_couriers():
        courier_id = _safe_text(row.get('mensajero_id')).upper()
        courier_phone = _contact_key(str(row.get('whatsapp') or ''))
        if key and key in {courier_id.lower(), courier_phone.lower() if courier_phone else ''}:
            return {
                'display_name': _safe_text(row.get('nombre')) or 'Repartidor Iceys',
                'phone': _safe_text(row.get('whatsapp')),
                'courier_id': courier_id,
                'vehicle': _safe_text(row.get('vehiculo')),
                'level': _safe_text(row.get('nivel_operativo')),
                'availability': _safe_text(row.get('estado_operativo')).upper() in {'DISPONIBLE', 'ACTIVO', 'ONLINE'},
            }
    return {
        'display_name': 'Repartidor Iceys',
        'phone': identifier if not _is_email(identifier) else '',
        'courier_id': _normalize_phone(identifier) if not _is_email(identifier) else _safe_text(identifier).lower(),
        'vehicle': '',
        'level': '',
        'availability': True,
    }


def list_users() -> list[dict[str, Any]]:
    return read_json(USERS_PATH, default=[]) or []


def save_user(user: dict[str, Any]) -> dict[str, Any]:
    rows = list_users()
    user_id = _safe_text(user.get('user_id'))
    existing_idx = next((i for i, row in enumerate(rows) if _safe_text(row.get('user_id')) == user_id), None)
    user['updated_at'] = utc_now_iso()
    if not user.get('created_at'):
        user['created_at'] = user['updated_at']
    if existing_idx is None:
        rows.append(user)
    else:
        rows[existing_idx] = user
    write_json(USERS_PATH, rows)
    return user


def get_user(user_id: str) -> dict[str, Any] | None:
    wanted = _safe_text(user_id)
    if not wanted:
        return None
    for row in list_users():
        if _safe_text(row.get('user_id')) == wanted:
            return row
    return None


def find_user_by_identifier(identifier: str, role: str) -> dict[str, Any] | None:
    wanted = _contact_key(identifier)
    wanted_role = _safe_text(role).lower()
    for row in list_users():
        if _safe_text(row.get('role')).lower() != wanted_role:
            continue
        if _contact_key(str(row.get('identifier') or '')) == wanted:
            return row
    return None


def ensure_user(identifier: str, role: str) -> dict[str, Any]:
    existing = find_user_by_identifier(identifier, role)
    if existing:
        return existing
    role = _safe_text(role).lower() or 'customer'
    base = {
        'user_id': f'{role}:{_contact_key(identifier) or secrets.token_hex(4)}',
        'role': role,
        'identifier': _safe_text(identifier),
        'phone': '' if _is_email(identifier) else _safe_text(identifier),
        'email': _safe_text(identifier).lower() if _is_email(identifier) else '',
        'display_name': 'Iceys',
    }
    if role == 'driver':
        defaults = _driver_defaults(identifier)
        base.update(defaults)
    else:
        base.update({'display_name': _customer_display_name(identifier), 'availability': False})
    return save_user(base)


def create_auth_challenge(identifier: str, role: str) -> dict[str, Any]:
    rows = read_json(AUTH_CHALLENGES_PATH, default=[]) or []
    challenge = {
        'challenge_id': secrets.token_urlsafe(12),
        'identifier': _safe_text(identifier),
        'identifier_key': _contact_key(identifier),
        'role': _safe_text(role).lower() or 'customer',
        'code': f'{secrets.randbelow(900000) + 100000:06d}',
        'created_at': utc_now_iso(),
        'expires_at': (_now() + timedelta(minutes=15)).isoformat(),
        'used': False,
    }
    rows.append(challenge)
    write_json(AUTH_CHALLENGES_PATH, rows)
    return challenge


def verify_auth_challenge(identifier: str, role: str, code: str, challenge_id: str | None = None) -> dict[str, Any] | None:
    rows = read_json(AUTH_CHALLENGES_PATH, default=[]) or []
    wanted_key = _contact_key(identifier)
    wanted_role = _safe_text(role).lower() or 'customer'
    wanted_code = _safe_text(code)
    now = _now()
    winner: dict[str, Any] | None = None
    for row in reversed(rows):
        if row.get('used'):
            continue
        if challenge_id and _safe_text(row.get('challenge_id')) != _safe_text(challenge_id):
            continue
        if _safe_text(row.get('role')).lower() != wanted_role:
            continue
        if _safe_text(row.get('identifier_key')) != wanted_key:
            continue
        if _safe_text(row.get('code')) != wanted_code:
            continue
        try:
            expires_at = datetime.fromisoformat(str(row.get('expires_at')))
        except Exception:
            continue
        if expires_at < now:
            continue
        row['used'] = True
        winner = row
        break
    write_json(AUTH_CHALLENGES_PATH, rows)
    return winner


def list_tokens() -> list[dict[str, Any]]:
    return read_json(AUTH_TOKENS_PATH, default=[]) or []


def issue_session(user: dict[str, Any]) -> dict[str, Any]:
    rows = list_tokens()
    token = secrets.token_urlsafe(32)
    session = {
        'token': token,
        'user_id': user.get('user_id'),
        'identifier': user.get('identifier'),
        'role': user.get('role'),
        'display_name': user.get('display_name') or 'Iceys',
        'phone': user.get('phone') or '',
        'created_at': utc_now_iso(),
        'expires_at': (_now() + timedelta(days=14)).isoformat(),
        'active': True,
    }
    rows.append(session)
    write_json(AUTH_TOKENS_PATH, rows)
    log_runtime_event('mobile_session_issued', {'user_id': user.get('user_id'), 'role': user.get('role')}, channel='mobile_auth')
    return session


def get_session_by_token(token: str) -> dict[str, Any] | None:
    wanted = _safe_text(token)
    if not wanted:
        return None
    for row in reversed(list_tokens()):
        if _safe_text(row.get('token')) != wanted:
            continue
        if not row.get('active', True):
            return None
        try:
            expires_at = datetime.fromisoformat(str(row.get('expires_at')))
            if expires_at < _now():
                return None
        except Exception:
            return None
        return row
    return None


def revoke_session(token: str) -> bool:
    rows = list_tokens()
    wanted = _safe_text(token)
    changed = False
    for row in rows:
        if _safe_text(row.get('token')) == wanted and row.get('active', True):
            row['active'] = False
            row['revoked_at'] = utc_now_iso()
            changed = True
    if changed:
        write_json(AUTH_TOKENS_PATH, rows)
    return changed


def list_customer_addresses(user_id: str) -> list[dict[str, Any]]:
    rows = read_json(ADDRESSES_PATH, default=[]) or []
    return [row for row in rows if _safe_text(row.get('user_id')) == _safe_text(user_id)]


def save_customer_address(user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    rows = read_json(ADDRESSES_PATH, default=[]) or []
    row = {
        'address_id': _safe_text(payload.get('address_id')) or secrets.token_hex(8),
        'user_id': _safe_text(user_id),
        'label': _safe_text(payload.get('label')) or 'Dirección',
        'address': _safe_text(payload.get('address')),
        'city': _safe_text(payload.get('city')) or (load_config().get('defaults', {}).get('city') or ''),
        'reference': _safe_text(payload.get('reference')),
        'updated_at': utc_now_iso(),
        'created_at': utc_now_iso(),
    }
    existing_idx = next((i for i, item in enumerate(rows) if _safe_text(item.get('address_id')) == row['address_id'] and _safe_text(item.get('user_id')) == row['user_id']), None)
    if existing_idx is None:
        rows.append(row)
    else:
        row['created_at'] = rows[existing_idx].get('created_at') or row['created_at']
        rows[existing_idx] = row
    write_json(ADDRESSES_PATH, rows)
    return row


def delete_customer_address(user_id: str, address_id: str) -> bool:
    rows = read_json(ADDRESSES_PATH, default=[]) or []
    kept = [row for row in rows if not (_safe_text(row.get('user_id')) == _safe_text(user_id) and _safe_text(row.get('address_id')) == _safe_text(address_id))]
    changed = len(kept) != len(rows)
    if changed:
        write_json(ADDRESSES_PATH, kept)
    return changed


def read_driver_states() -> list[dict[str, Any]]:
    return read_json(DRIVER_STATE_PATH, default=[]) or []


def get_driver_state(user_id: str) -> dict[str, Any] | None:
    wanted = _safe_text(user_id)
    for row in read_driver_states():
        if _safe_text(row.get('user_id')) == wanted:
            return row
    return None


def set_driver_availability(user_id: str, available: bool) -> dict[str, Any]:
    rows = read_driver_states()
    row = get_driver_state(user_id) or {'user_id': _safe_text(user_id), 'available': False, 'updated_at': utc_now_iso()}
    row['available'] = bool(available)
    row['updated_at'] = utc_now_iso()
    existing_idx = next((i for i, item in enumerate(rows) if _safe_text(item.get('user_id')) == _safe_text(user_id)), None)
    if existing_idx is None:
        rows.append(row)
    else:
        rows[existing_idx] = row
    write_json(DRIVER_STATE_PATH, rows)
    return row


def save_push_device(user_id: str, role: str, platform: str, token: str) -> dict[str, Any]:
    rows = read_json(PUSH_DEVICES_PATH, default=[]) or []
    row = {
        'device_id': secrets.token_hex(8),
        'user_id': _safe_text(user_id),
        'role': _safe_text(role).lower(),
        'platform': _safe_text(platform).lower() or 'unknown',
        'push_token': _safe_text(token),
        'updated_at': utc_now_iso(),
        'created_at': utc_now_iso(),
    }
    existing_idx = next((i for i, item in enumerate(rows) if _safe_text(item.get('push_token')) == row['push_token']), None)
    if existing_idx is None:
        rows.append(row)
    else:
        row['device_id'] = rows[existing_idx].get('device_id') or row['device_id']
        row['created_at'] = rows[existing_idx].get('created_at') or row['created_at']
        rows[existing_idx] = row
    write_json(PUSH_DEVICES_PATH, rows)
    return row


def remove_push_device(token: str) -> bool:
    rows = read_json(PUSH_DEVICES_PATH, default=[]) or []
    kept = [row for row in rows if _safe_text(row.get('push_token')) != _safe_text(token)]
    changed = len(kept) != len(rows)
    if changed:
        write_json(PUSH_DEVICES_PATH, kept)
    return changed


def append_driver_location(row: dict[str, Any]) -> dict[str, Any]:
    payload = {
        'timestamp': utc_now_iso(),
        **row,
    }
    append_jsonl(DRIVER_LOCATIONS_PATH, payload)
    return payload


def append_driver_incident(row: dict[str, Any]) -> dict[str, Any]:
    payload = {
        'incident_id': secrets.token_hex(8),
        'timestamp': utc_now_iso(),
        **row,
    }
    append_jsonl(DRIVER_INCIDENTS_PATH, payload)
    return payload


def append_delivery_evidence(row: dict[str, Any]) -> dict[str, Any]:
    payload = {
        'evidence_id': secrets.token_hex(8),
        'timestamp': utc_now_iso(),
        **row,
    }
    append_jsonl(DELIVERY_EVIDENCE_PATH, payload)
    return payload


def read_jsonl(path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open('r', encoding='utf-8') as f:
        import json
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def last_location_for_order(order_id: str) -> dict[str, Any] | None:
    wanted = _safe_text(order_id)
    for row in reversed(read_jsonl(DRIVER_LOCATIONS_PATH)):
        if _safe_text(row.get('order_id')) == wanted:
            return row
    return None


def list_driver_locations(order_id: str | None = None, limit: int = 25) -> list[dict[str, Any]]:
    rows = read_jsonl(DRIVER_LOCATIONS_PATH)
    if order_id:
        rows = [row for row in rows if _safe_text(row.get('order_id')) == _safe_text(order_id)]
    rows = sorted(rows, key=lambda row: str(row.get('timestamp') or ''))
    if limit > 0:
        rows = rows[-limit:]
    return rows


def list_driver_incidents(order_id: str | None = None) -> list[dict[str, Any]]:
    rows = read_jsonl(DRIVER_INCIDENTS_PATH)
    if order_id:
        return [row for row in rows if _safe_text(row.get('order_id')) == _safe_text(order_id)]
    return rows


def list_delivery_evidence(order_id: str | None = None) -> list[dict[str, Any]]:
    rows = read_jsonl(DELIVERY_EVIDENCE_PATH)
    if order_id:
        return [row for row in rows if _safe_text(row.get('order_id')) == _safe_text(order_id)]
    return rows


def list_push_devices() -> list[dict[str, Any]]:
    return read_json(PUSH_DEVICES_PATH, default=[]) or []
