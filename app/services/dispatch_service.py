from __future__ import annotations

import re
from typing import Any

from app.core.routing_engine import choose_route
from app.data.loaders import load_couriers, load_transportistas
from app.services.reputation_service import get_driver_profile, payout_for_price
from app.services.message_gateway import send_message
from app.storage.events_store import append_event
from app.storage.orders_store import get_order, save_order
from app.utils.time import utc_now_iso


def _is_true(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {'1', 'true', 'si', 'sí', 'yes'}


def _normalize_zone(value: str) -> str:
    text = str(value or '').strip().upper()
    for candidate in ['CENTRO', 'NORTE', 'SUR', 'ESTE', 'OESTE', 'PERIFERIA']:
        if candidate in text:
            return candidate
    return text


def _split_zones(raw: str) -> set[str]:
    if not raw:
        return set()
    return {_normalize_zone(part) for part in re.split(r'[,|;/]+', str(raw)) if str(part).strip()}


def _active_couriers_for_city(city: str, zone: str = '') -> list[dict[str, Any]]:
    city = (city or '').strip().upper()
    zone = _normalize_zone(zone)
    rows: list[dict[str, Any]] = []
    for row in load_couriers():
        if not _is_true(row.get('activo') or row.get('activo (SI/NO)'), default=False):
            continue
        row_city = str(row.get('ciudad') or row.get('ciudad_base') or city).strip().upper()
        if row_city and city and row_city != city:
            continue
        zones = set()
        main_zone = _normalize_zone(str(row.get('zona_principal') or ''))
        if main_zone:
            zones.add(main_zone)
        zones.update(_split_zones(str(row.get('zonas_secundarias') or '')))
        if zone and zones and zone not in zones:
            continue
        rows.append(row)
    rows.sort(key=lambda row: (-(get_driver_profile(courier_id=str(row.get('mensajero_id') or '').strip()) or {}).get('priority_rank', 1), -(get_driver_profile(courier_id=str(row.get('mensajero_id') or '').strip()) or {}).get('trust_score', 0), str(row.get('nombre') or '')))
    return rows


def _transportista_row(transportista_id: str) -> dict[str, Any] | None:
    for row in load_transportistas():
        if str(row.get('transportista_id') or '').strip() == transportista_id:
            return row
    return None


def _transportista_name(transportista_id: str) -> str:
    row = _transportista_row(transportista_id)
    return str((row or {}).get('nombre') or transportista_id).strip()


def _transportista_phone(transportista_id: str) -> str:
    row = _transportista_row(transportista_id) or {}
    return str(row.get('whatsapp_operativo') or row.get('whatsapp') or '').strip()


def build_offer_message(order: dict[str, Any], courier_profile: dict[str, Any] | None = None) -> str:
    cod_total = float(order.get('cod_total') or 0)
    cod_line = f"\n💵 Pago contra entrega: RD$ {int(cod_total)}" if cod_total > 0 else ''
    payout_line = ''
    if courier_profile:
        payout = payout_for_price(order.get('price'), courier_profile.get('fee_pct'))
        payout_line = f"\n⭐ Nivel: {courier_profile.get('level')} | Fee: {courier_profile.get('fee_pct')}% | Pago estimado: RD$ {int(payout)}"
    return (
        '📦 Nuevo pedido disponible\n'
        f"ID: {order['order_id']}\n"
        f"Recogida: {order['pickup_text']}\n"
        f"Entrega: {order['dropoff_text']}\n"
        f"Precio envío: RD$ {order['price']}{cod_line}{payout_line}\n"
        f"Responde: ACEPTO {order['order_id']}"
    )


def _dispatch_to_transportista(order: dict[str, Any], transportista_id: str) -> int:
    phone = _transportista_phone(transportista_id)
    if not phone:
        return 0
    send_message(phone, build_offer_message(order), metadata={'kind': 'dispatch_offer', 'order_id': order['order_id'], 'transportista_id': transportista_id})
    return 1


def dispatch_order(order_id: str) -> dict[str, Any]:
    order = get_order(order_id)
    if not order:
        raise ValueError('Order not found')

    if str(order.get('status') or '').upper() in {'ASSIGNED', 'PICKED_UP', 'IN_TRANSIT', 'DELIVERED'}:
        return {
            'order_id': order_id,
            'dispatched_count': 0,
            'route_type': str(order.get('route_type') or 'OWN_NETWORK'),
            'transportista': order.get('transportista_name'),
            'reason': 'already_in_progress',
        }

    routing = choose_route(order)
    order['route_type'] = routing['route_type']
    order['transportista_id'] = routing['transportista_id']
    order['transportista_name'] = _transportista_name(routing['transportista_id'])
    order['status'] = 'DISPATCHED'
    order['public_status'] = 'Buscando repartidor'
    order['public_status_code'] = 'BUSCANDO_REPARTIDOR'
    order['progress_pct'] = 25
    order['updated_at'] = utc_now_iso()

    dispatched_count = 0
    used_transportista_id = routing['transportista_id']
    if routing['route_type'] == 'OWN_NETWORK':
        couriers = _active_couriers_for_city(str(order.get('city') or ''), str(order.get('pickup_zone') or ''))
        for courier in couriers:
            phone = str(courier.get('whatsapp') or '').replace(' ', '').strip()
            if not phone:
                continue
            profile = get_driver_profile(courier_id=str(courier.get('mensajero_id') or '').strip())
            send_message(phone, build_offer_message(order, courier_profile=profile), metadata={'kind': 'dispatch_offer', 'order_id': order_id, 'courier_id': courier.get('mensajero_id'), 'offer_fee_pct': (profile or {}).get('fee_pct'), 'offer_level': (profile or {}).get('level')})
            dispatched_count += 1

        if dispatched_count == 0:
            for fallback in [routing.get('fallback_1'), routing.get('fallback_2')]:
                if fallback:
                    sent = _dispatch_to_transportista(order, fallback)
                    if sent:
                        dispatched_count = sent
                        used_transportista_id = fallback
                        order['route_type'] = 'ALLY_NETWORK'
                        order['transportista_id'] = fallback
                        order['transportista_name'] = _transportista_name(fallback)
                        break
    else:
        dispatched_count = _dispatch_to_transportista(order, routing['transportista_id'])

    save_order(order)
    append_event(order_id, 'DISPATCHED', actor_role='SYSTEM', actor_phone='', metadata={**routing, 'transportista_id_used': used_transportista_id, 'dispatched_count': dispatched_count})
    return {
        'order_id': order_id,
        'dispatched_count': dispatched_count,
        'route_type': order['route_type'],
        'transportista': order.get('transportista_name'),
    }
