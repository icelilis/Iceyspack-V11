from __future__ import annotations

from typing import Any

from app.data.loaders import load_routing_rules, load_transportistas
from app.settings import get_settings

SETTINGS = get_settings()


def _is_true(value: Any, default: bool = False) -> bool:
    if value is None or value == '':
        return default
    return str(value).strip().lower() in {'1', 'true', 'si', 'sí', 'yes', 'y'}


def _safe_priority(value: Any, default: int = 999) -> int:
    try:
        return int(float(value))
    except Exception:
        return default


def _normalize_mode(value: str | None) -> str:
    text = str(value or '').strip().upper()
    if text in {'OWN_NETWORK', 'PROPIO', 'RED_PROPIA', 'LOCAL'}:
        return 'OWN_NETWORK'
    if text in {'ALLY_NETWORK', 'ALIADO', 'EXTERNO', 'SOBRECARGA'}:
        return 'ALLY_NETWORK'
    return 'OWN_NETWORK'


def _find_transportista(transportista_id: str | None) -> dict[str, Any] | None:
    wanted = str(transportista_id or '').strip()
    if not wanted:
        return None
    for row in load_transportistas():
        if str(row.get('transportista_id') or '').strip() == wanted:
            return row
    return None


def _transportista_route_type(transportista_id: str | None, fallback_mode: str = 'OWN_NETWORK') -> str:
    row = _find_transportista(transportista_id)
    if not row:
        return _normalize_mode(fallback_mode)
    return _normalize_mode(row.get('route_type') or row.get('tipo'))


def choose_route(order: dict[str, Any]) -> dict[str, Any]:
    city = str(order.get('city') or SETTINGS.default_city).strip().upper()
    pickup_zone = str(order.get('pickup_zone') or '').strip().upper()
    dropoff_zone = str(order.get('dropoff_zone') or '').strip().upper()

    rules = sorted(load_routing_rules(), key=lambda row: _safe_priority(row.get('prioridad') or row.get('priority')))
    for row in rules:
        if not _is_true(row.get('activo'), default=True):
            continue

        city_origin = str(row.get('ciudad_origen') or row.get('ciudad') or city).strip().upper()
        city_dest = str(row.get('ciudad_destino') or row.get('ciudad') or city).strip().upper()
        if city_origin not in {'*', city}:
            continue
        if city_dest not in {'*', city}:
            continue

        zone_origin = str(row.get('zona_origen') or '*').strip().upper()
        zone_dest = str(row.get('zona_destino') or '*').strip().upper()
        if zone_origin not in {'*', pickup_zone}:
            continue
        if zone_dest not in {'*', dropoff_zone}:
            continue

        transportista_id = str(row.get('transportista_id') or row.get('transportista_preferido') or 'T-OWN-001').strip()
        route_type = _transportista_route_type(transportista_id, row.get('route_type') or row.get('servicio'))
        return {
            'route_type': route_type,
            'transportista_id': transportista_id,
            'fallback_1': str(row.get('fallback_1') or '').strip(),
            'fallback_2': str(row.get('fallback_2') or '').strip(),
            'reason': 'routing_rule',
        }

    transportistas = sorted(load_transportistas(), key=lambda row: _safe_priority(row.get('prioridad'), 999))
    for preferred in transportistas:
        if not _is_true(preferred.get('activo'), default=True):
            continue
        row_city = str(preferred.get('ciudad') or preferred.get('ciudad_base') or city).strip().upper()
        if row_city and city and row_city != city:
            continue
        return {
            'route_type': _normalize_mode(preferred.get('route_type') or preferred.get('tipo')),
            'transportista_id': str(preferred.get('transportista_id') or 'T-OWN-001').strip(),
            'fallback_1': '',
            'fallback_2': '',
            'reason': 'transportista_city_match',
        }

    return {
        'route_type': 'OWN_NETWORK',
        'transportista_id': 'T-OWN-001',
        'fallback_1': '',
        'fallback_2': '',
        'reason': 'default',
    }
