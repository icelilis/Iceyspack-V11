from __future__ import annotations

import unicodedata
from typing import Any

from app.core.territory_matcher import MatchResult, match_location
from app.data.loaders import default_fee_pct, fallback_price, load_cod_cities, load_tariffs, load_tenant
from app.settings import get_settings

SETTINGS = get_settings()


def _safe_int(value: Any, default: int | None = None) -> int | None:
    try:
        return int(float(value))
    except Exception:
        return default


def _normalize_text(value: str | None) -> str:
    text = (value or '').strip().upper()
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    return text


def _find_tariff(city: str, zone_from: str, zone_to: str) -> int | None:
    city = _normalize_text(city or SETTINGS.default_city)
    zone_from = _normalize_text(zone_from)
    zone_to = _normalize_text(zone_to)
    reverse: int | None = None
    for row in load_tariffs():
        z1 = _normalize_text(row.get('zona_origen'))
        z2 = _normalize_text(row.get('zona_destino'))
        row_city = _normalize_text(str(row.get('ciudad') or city))
        if row_city != city:
            continue
        if z1 == zone_from and z2 == zone_to:
            return _safe_int(row.get('precio_RD$') or row.get('precio') or row.get('tarifa'), None)
        if z1 == zone_to and z2 == zone_from:
            reverse = _safe_int(row.get('precio_RD$') or row.get('precio') or row.get('tarifa'), None)
    return reverse


def _is_true(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {'1', 'true', 'si', 'sí', 'yes'}


def cod_allowed_for_city(city: str) -> bool:
    city = _normalize_text(city or SETTINGS.default_city)
    rows = load_cod_cities()
    if not rows:
        return True
    known_city = False
    for row in rows:
        row_city = _normalize_text(row.get('ciudad'))
        if row_city != city:
            continue
        known_city = True
        raw = row.get('cod_habilitado')
        if raw in (None, ''):
            return True
        return _is_true(raw, default=True)
    return False if known_city is False else True


def _tenant_pricing(tenant_id: str | None) -> tuple[str, int | None, float]:
    tenant = load_tenant(tenant_id)
    if not tenant:
        return 'ZONE', None, default_fee_pct()
    pricing_mode = str(tenant.get('pricing_mode') or 'ZONE').strip().upper()
    fixed = _safe_int(tenant.get('tarifa_fija'), None)
    try:
        fee_pct = float(tenant.get('fee_plataforma_pct') or default_fee_pct())
    except Exception:
        fee_pct = default_fee_pct()
    return pricing_mode, fixed, fee_pct


def quote_from_matches(pick: MatchResult, drop: MatchResult, cod_total: float = 0, tenant_id: str | None = None) -> dict[str, Any]:
    if not pick.ok or not drop.ok:
        return {'ok': False, 'message': 'No pude resolver origen y destino.'}

    pricing_mode, tenant_fixed_price, fee_pct = _tenant_pricing(tenant_id)
    if pricing_mode == 'FIXED' and tenant_fixed_price:
        price = tenant_fixed_price
    else:
        price = _find_tariff(pick.city, pick.zone, drop.zone)
        if price is None:
            price = fallback_price()

    route_type = 'OWN_NETWORK'
    cod_allowed = cod_allowed_for_city(drop.city)
    if cod_total and not cod_allowed:
        route_type = 'ALLY_NETWORK'

    payout = int(round(price * (1.0 - max(0.0, min(90.0, fee_pct)) / 100.0)))
    return {
        'ok': True,
        'price': price,
        'pickup_zone': pick.zone,
        'dropoff_zone': drop.zone,
        'pickup_code': pick.code,
        'dropoff_code': drop.code,
        'route_type': route_type,
        'cod_allowed': cod_allowed,
        'fee_platform_pct': fee_pct,
        'payout_courier': payout,
        'message': f'Envío estimado RD$ {price} desde {pick.official_name or pick.zone} hacia {drop.official_name or drop.zone}.',
    }


def quote_from_texts(pickup_text: str, dropoff_text: str, city: str | None = None, cod_total: float = 0, tenant_id: str | None = None) -> dict[str, Any]:
    pick = match_location(pickup_text, city=city)
    drop = match_location(dropoff_text, city=city)
    quote = quote_from_matches(pick, drop, cod_total=cod_total, tenant_id=tenant_id)
    quote['pickup_match'] = pick
    quote['dropoff_match'] = drop
    return quote
