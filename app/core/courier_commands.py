from __future__ import annotations

import re
from typing import Any

from app.core.status_catalog import public_status_label, public_status_short, status_progress
from app.core.status_machine import can_transition
from app.data.loaders import load_couriers
from app.settings import get_settings
from app.services.reputation_service import apply_courier_compensation_snapshot
from app.storage.events_store import append_event
from app.storage.orders_store import get_order, save_order
from app.utils.time import utc_now_iso

SETTINGS = get_settings()
OID_RE = rf"{re.escape(SETTINGS.order_id_prefix)}-\d{{8}}-\d{{4,6}}"
COMMAND_PATTERNS = {
    'ACCEPT': re.compile(rf'^(?:ACEPTO|ACEPTAR|TOMO)\s+({OID_RE})$', re.I),
    'PICKED_UP': re.compile(rf'^RECOGIDO\s+({OID_RE})$', re.I),
    'IN_TRANSIT': re.compile(rf'^(?:EN\s+CAMINO|TRANSITO)\s+({OID_RE})$', re.I),
    'DELIVERED': re.compile(rf'^ENTREGADO\s+({OID_RE})$', re.I),
    'CANCELLED': re.compile(rf'^CANCELADO\s+({OID_RE})$', re.I),
    'COD_COLLECTED': re.compile(rf'^COBRADO\s+({OID_RE})$', re.I),
    'DEPOSIT_REPORTED': re.compile(rf'^DEPOSITO\s+({OID_RE})\s+([0-9]+(?:\.[0-9]{{1,2}})?)\s*(.*)$', re.I),
}


def _is_true(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {'1', 'true', 'si', 'sí', 'yes'}


def _normalize_phone(phone: str) -> str:
    cleaned = (phone or '').replace('whatsapp:', '').strip()
    cleaned = re.sub(r'\s+', '', cleaned)
    return cleaned


def _is_active_courier(phone: str) -> dict[str, Any] | None:
    normalized = _normalize_phone(phone)
    for row in load_couriers():
        if _normalize_phone(str(row.get('whatsapp') or '')) == normalized and _is_true(row.get('activo') or row.get('activo (SI/NO)')):
            return row
    return None


def parse_command(text: str) -> tuple[str | None, dict[str, Any]]:
    text = (text or '').strip()
    for event_name, pattern in COMMAND_PATTERNS.items():
        m = pattern.match(text)
        if not m:
            continue
        if event_name == 'DEPOSIT_REPORTED':
            return event_name, {'order_id': m.group(1).upper(), 'amount': float(m.group(2)), 'reference': (m.group(3) or '').strip()}
        return event_name, {'order_id': m.group(1).upper()}
    return None, {}


def handle_courier_command(from_number: str, body: str) -> tuple[bool, str]:
    courier = _is_active_courier(from_number)
    if not courier:
        return False, ''

    event_name, payload = parse_command(body)
    if not event_name:
        return False, ''

    order = get_order(payload['order_id'])
    if not order:
        return True, 'No encontré ese pedido.'

    current = str(order.get('status') or 'CREATED').upper()
    next_status = 'ASSIGNED' if event_name == 'ACCEPT' else event_name
    courier_phone = _normalize_phone(from_number)
    already_assigned_phone = _normalize_phone(str(order.get('courier_phone') or ''))

    if event_name == 'ACCEPT' and already_assigned_phone and already_assigned_phone != courier_phone:
        return True, f"Ese pedido ya fue tomado por {order.get('courier_name') or 'otro Iceys'}."

    if event_name != 'ACCEPT' and already_assigned_phone and already_assigned_phone != courier_phone:
        return True, 'Ese pedido está asignado a otro Iceys.'

    if not can_transition(current, next_status):
        return True, f'No puedo pasar el pedido de {current} a {next_status}.'

    order['status'] = next_status
    order['public_status'] = public_status_label(next_status)
    order['public_status_code'] = public_status_short(next_status)
    order['progress_pct'] = status_progress(next_status)
    order['courier_phone'] = courier_phone
    order['courier_name'] = str(courier.get('nombre') or 'Iceys').strip()
    order['courier_id'] = str(courier.get('mensajero_id') or '').strip()
    order['last_event_at'] = utc_now_iso()
    if event_name == 'ACCEPT':
        apply_courier_compensation_snapshot(order, courier_id=order.get('courier_id'), courier_phone=courier_phone)
    if event_name == 'DEPOSIT_REPORTED':
        order['deposit_amount'] = payload['amount']
        order['deposit_reference'] = payload['reference']
    if event_name == 'COD_COLLECTED':
        order['payment_status'] = 'COD_COLLECTED'
    if event_name == 'DELIVERED':
        order['delivered_at'] = utc_now_iso()

    save_order(order)
    append_event(order['order_id'], next_status, actor_role='COURIER', actor_phone=courier_phone, metadata=payload)
    return True, f"Pedido {order['order_id']} actualizado a {next_status}."
