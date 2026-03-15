from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from app.core.status_catalog import DELIVERED_LIKE, normalize_status
from app.data.loaders import load_config, load_couriers
from app.storage.repository import read_json
from app.settings import get_settings

SETTINGS = get_settings()

DEFAULT_DRIVER_LEVELS = [
    {'level': 'ELITE', 'fee_pct': 15.0, 'min_score': 92.0, 'min_completed': 80, 'max_cancel_rate': 0.04},
    {'level': 'GOLD', 'fee_pct': 17.0, 'min_score': 85.0, 'min_completed': 30, 'max_cancel_rate': 0.08},
    {'level': 'SILVER', 'fee_pct': 18.0, 'min_score': 75.0, 'min_completed': 10, 'max_cancel_rate': 0.12},
    {'level': 'BRONZE', 'fee_pct': 20.0, 'min_score': 0.0, 'min_completed': 0, 'max_cancel_rate': 1.0},
]
LEVEL_ORDER = {'BRONZE': 1, 'SILVER': 2, 'GOLD': 3, 'ELITE': 4}
CUSTOMER_TIER_ORDER = {'RESTRINGIDO': 1, 'OBSERVACION': 2, 'ACTIVO': 3, 'CONFIABLE': 4, 'VIP': 5}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except Exception:
        return default


def _normalize_phone(phone: str) -> str:
    return str(phone or '').replace('whatsapp:', '').replace(' ', '').strip()


def _parse_iso(value: str | None) -> datetime | None:
    text = str(value or '').strip()
    if not text:
        return None
    try:
        if text.endswith('Z'):
            text = text[:-1] + '+00:00'
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _minutes_between(start: str | None, end: str | None) -> float | None:
    a = _parse_iso(start)
    b = _parse_iso(end)
    if not a or not b:
        return None
    return max(0.0, (b - a).total_seconds() / 60.0)


def _driver_levels() -> list[dict[str, Any]]:
    config = load_config() or {}
    raw = config.get('reputation', {}).get('driver_levels') or config.get('drivers', {}).get('levels')
    if isinstance(raw, list) and raw:
        parsed: list[dict[str, Any]] = []
        for row in raw:
            if not isinstance(row, dict):
                continue
            parsed.append(
                {
                    'level': str(row.get('level') or '').strip().upper() or 'BRONZE',
                    'fee_pct': _safe_float(row.get('fee_pct') or row.get('fee') or 20, 20.0),
                    'min_score': _safe_float(row.get('min_score') or 0, 0.0),
                    'min_completed': _safe_int(row.get('min_completed') or 0, 0),
                    'max_cancel_rate': _safe_float(row.get('max_cancel_rate') or 1, 1.0),
                }
            )
        if parsed:
            return sorted(parsed, key=lambda item: (-item['min_score'], -item['min_completed']))
    return DEFAULT_DRIVER_LEVELS


def fee_pct_for_level(level: str | None) -> float:
    wanted = str(level or '').strip().upper()
    for row in _driver_levels():
        if row['level'] == wanted:
            return _safe_float(row['fee_pct'], 20.0)
    return _safe_float((_driver_levels()[-1] if _driver_levels() else {'fee_pct': 20}).get('fee_pct'), 20.0)


def payout_for_price(price: Any, fee_pct: Any) -> int:
    gross = _safe_float(price)
    fee = _clamp(_safe_float(fee_pct, 20.0), 0.0, 90.0)
    return int(round(gross * (1.0 - fee / 100.0)))


def _offers_by_courier() -> dict[str, int]:
    rows = []
    outbound_path = SETTINGS.logs_dir / 'outbound_messages.jsonl'
    if outbound_path.exists():
        with outbound_path.open('r', encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    import json
                    rows.append(json.loads(line))
                except Exception:
                    continue
    offers: dict[str, int] = {}
    for row in rows:
        meta = row.get('metadata') or {}
        courier_id = str(meta.get('courier_id') or '').strip()
        if not courier_id:
            continue
        if str(meta.get('kind') or '').strip() != 'dispatch_offer':
            continue
        offers[courier_id] = offers.get(courier_id, 0) + 1
    return offers


def _driver_profile_from_orders(courier: dict[str, Any], orders: list[dict[str, Any]], offers: dict[str, int]) -> dict[str, Any]:
    courier_id = str(courier.get('mensajero_id') or '').strip()
    phone = _normalize_phone(str(courier.get('whatsapp') or ''))
    assigned_orders = [o for o in orders if str(o.get('courier_id') or '').strip() == courier_id or _normalize_phone(o.get('courier_phone') or '') == phone]
    total_assigned = len(assigned_orders)
    delivered_orders = [o for o in assigned_orders if normalize_status(o.get('status')) in DELIVERED_LIKE]
    delivered_count = len(delivered_orders)
    cancelled_count = sum(1 for o in assigned_orders if normalize_status(o.get('status')) == 'CANCELLED')
    cod_collected_count = sum(1 for o in assigned_orders if str(o.get('payment_status') or '').strip().upper() == 'COD_COLLECTED')
    on_time = 0
    total_latency = 0.0
    latency_count = 0
    for order in delivered_orders:
        minutes = _minutes_between(order.get('created_at'), order.get('delivered_at') or order.get('updated_at'))
        if minutes is None:
            continue
        total_latency += minutes
        latency_count += 1
        if minutes <= 180:
            on_time += 1
    on_time_rate = (on_time / delivered_count) if delivered_count else 1.0
    completion_rate = (delivered_count / total_assigned) if total_assigned else 1.0
    offers_received = offers.get(courier_id, 0)
    acceptance_rate = (total_assigned / offers_received) if offers_received else (1.0 if total_assigned else 0.8)
    cancel_rate = (cancelled_count / total_assigned) if total_assigned else 0.0
    avg_minutes = round(total_latency / latency_count, 1) if latency_count else 0.0

    score = 55.0
    score += on_time_rate * 18.0
    score += completion_rate * 15.0
    score += acceptance_rate * 8.0
    score -= min(18.0, cancel_rate * 30.0)
    score -= min(10.0, cancelled_count * 1.5)
    score = round(_clamp(score, 35.0, 99.0), 1)
    rating = round(_clamp(score / 20.0, 1.0, 5.0), 1)

    level = 'BRONZE'
    fee_pct = fee_pct_for_level(level)
    for row in _driver_levels():
        if score >= row['min_score'] and delivered_count >= row['min_completed'] and cancel_rate <= row['max_cancel_rate']:
            level = row['level']
            fee_pct = _safe_float(row['fee_pct'], 20.0)
            break

    active = str(courier.get('activo (SI/NO)') or courier.get('activo') or '').strip().lower() in {'si', 'sí', '1', 'true', 'yes'}
    return {
        'courier_id': courier_id,
        'name': str(courier.get('nombre') or '').strip(),
        'phone': phone,
        'zone': str(courier.get('zona_principal') or '').strip(),
        'active': active,
        'orders_total': total_assigned,
        'completed_orders': delivered_count,
        'cancelled_orders': cancelled_count,
        'cod_collected_orders': cod_collected_count,
        'offers_received': offers_received,
        'acceptance_rate': round(_clamp(acceptance_rate, 0.0, 1.0), 4),
        'completion_rate': round(_clamp(completion_rate, 0.0, 1.0), 4),
        'cancel_rate': round(_clamp(cancel_rate, 0.0, 1.0), 4),
        'on_time_rate': round(_clamp(on_time_rate, 0.0, 1.0), 4),
        'avg_delivery_minutes': avg_minutes,
        'trust_score': score,
        'rating': rating,
        'level': level,
        'fee_pct': round(fee_pct, 2),
        'priority_rank': LEVEL_ORDER.get(level, 1),
    }


def list_driver_profiles() -> list[dict[str, Any]]:
    orders = read_json(SETTINGS.orders_dir / 'orders.json', default=[]) or []
    offers = _offers_by_courier()
    profiles = [_driver_profile_from_orders(courier, orders, offers) for courier in load_couriers() if str(courier.get('mensajero_id') or '').strip()]
    return sorted(profiles, key=lambda item: (-item['priority_rank'], -item['trust_score'], -item['completed_orders'], item['name']))


def get_driver_profile(courier_id: str | None = None, phone: str | None = None) -> dict[str, Any] | None:
    wanted_id = str(courier_id or '').strip()
    wanted_phone = _normalize_phone(phone or '')
    for row in list_driver_profiles():
        if wanted_id and row['courier_id'] == wanted_id:
            return row
        if wanted_phone and row['phone'] == wanted_phone:
            return row
    return None


def _customer_profile_from_orders(phone: str, orders: list[dict[str, Any]]) -> dict[str, Any]:
    related = [o for o in orders if _normalize_phone(o.get('customer_phone') or '') == phone]
    total = len(related)
    delivered = sum(1 for o in related if normalize_status(o.get('status')) in DELIVERED_LIKE)
    cancelled = sum(1 for o in related if normalize_status(o.get('status')) == 'CANCELLED')
    cod_orders = sum(1 for o in related if _safe_float(o.get('cod_total')) > 0)
    total_spend = round(sum(_safe_float(o.get('price')) for o in related if normalize_status(o.get('status')) in DELIVERED_LIKE), 2)
    repeat_bonus = min(10.0, max(0, total - 1) * 1.5)
    completion_rate = (delivered / total) if total else 1.0
    cancel_rate = (cancelled / total) if total else 0.0
    high_risk_orders = sum(1 for o in related if str(o.get('address_risk_level') or '').strip().upper() == 'ALTO')
    cod_cancelled = sum(1 for o in related if _safe_float(o.get('cod_total')) > 0 and normalize_status(o.get('status')) == 'CANCELLED')

    score = 65.0
    score += completion_rate * 20.0
    score += repeat_bonus
    score -= min(25.0, cancel_rate * 35.0)
    score -= min(10.0, high_risk_orders * 2.0)
    score -= min(10.0, cod_cancelled * 3.0)
    score = round(_clamp(score, 25.0, 99.0), 1)
    rating = round(_clamp(score / 20.0, 1.0, 5.0), 1)

    flags: list[str] = []
    if cancel_rate >= 0.35 and total >= 3:
        flags.append('HIGH_CANCEL_RATE')
    if high_risk_orders > 0:
        flags.append('ADDRESS_REVIEW')
    if cod_cancelled >= 2:
        flags.append('PREPAY_RECOMMENDED')

    if score >= 92 and delivered >= 5:
        tier = 'VIP'
    elif score >= 80:
        tier = 'CONFIABLE'
    elif score >= 65:
        tier = 'ACTIVO'
    elif score >= 45:
        tier = 'OBSERVACION'
    else:
        tier = 'RESTRINGIDO'

    last_order = max(related, key=lambda row: str(row.get('updated_at') or row.get('created_at') or ''), default={})
    return {
        'customer_phone': phone,
        'customer_name': str(last_order.get('customer_name') or 'Cliente').strip(),
        'orders_total': total,
        'completed_orders': delivered,
        'cancelled_orders': cancelled,
        'cod_orders': cod_orders,
        'cod_cancelled_orders': cod_cancelled,
        'completion_rate': round(_clamp(completion_rate, 0.0, 1.0), 4),
        'cancel_rate': round(_clamp(cancel_rate, 0.0, 1.0), 4),
        'trust_score': score,
        'rating': rating,
        'tier': tier,
        'tier_rank': CUSTOMER_TIER_ORDER.get(tier, 0),
        'total_spend': total_spend,
        'flags': flags,
        'last_order_id': str(last_order.get('order_id') or '').strip(),
    }


def list_customer_profiles() -> list[dict[str, Any]]:
    orders = read_json(SETTINGS.orders_dir / 'orders.json', default=[]) or []
    phones = sorted({_normalize_phone(o.get('customer_phone') or '') for o in orders if _normalize_phone(o.get('customer_phone') or '')})
    profiles = [_customer_profile_from_orders(phone, orders) for phone in phones]
    return sorted(profiles, key=lambda item: (-item['tier_rank'], -item['trust_score'], -item['orders_total'], item['customer_name']))


def get_customer_profile(phone: str) -> dict[str, Any] | None:
    wanted = _normalize_phone(phone)
    if not wanted:
        return None
    for row in list_customer_profiles():
        if row['customer_phone'] == wanted:
            return row
    return None


def apply_customer_snapshot(order: dict[str, Any]) -> dict[str, Any]:
    phone = _normalize_phone(order.get('customer_phone') or '')
    profile = get_customer_profile(phone) if phone else None
    if not profile:
        order.setdefault('customer_trust_score', 80.0)
        order.setdefault('customer_rating', 4.0)
        order.setdefault('customer_tier', 'ACTIVO')
        order.setdefault('customer_flags', [])
        return order
    order['customer_trust_score'] = profile['trust_score']
    order['customer_rating'] = profile['rating']
    order['customer_tier'] = profile['tier']
    order['customer_flags'] = list(profile['flags'])
    return order


def apply_courier_compensation_snapshot(order: dict[str, Any], courier_id: str | None = None, courier_phone: str | None = None) -> dict[str, Any]:
    profile = get_driver_profile(courier_id=courier_id, phone=courier_phone)
    if not profile:
        fee_pct = _safe_float(order.get('fee_platform_pct'), 20.0)
        order['courier_level'] = order.get('courier_level') or 'BRONZE'
        order['courier_rating'] = _safe_float(order.get('courier_rating'), 4.0)
        order['courier_trust_score'] = _safe_float(order.get('courier_trust_score'), 80.0)
        order['fee_platform_pct'] = fee_pct
        order['payout_courier'] = payout_for_price(order.get('price'), fee_pct)
        order['platform_amount'] = round(_safe_float(order.get('price')) - _safe_float(order.get('payout_courier')), 2)
        return order

    fee_pct = _safe_float(profile['fee_pct'], _safe_float(order.get('fee_platform_pct'), 20.0))
    payout = payout_for_price(order.get('price'), fee_pct)
    order['courier_level'] = profile['level']
    order['courier_rating'] = profile['rating']
    order['courier_trust_score'] = profile['trust_score']
    order['fee_platform_pct'] = fee_pct
    order['payout_courier'] = payout
    order['platform_amount'] = round(_safe_float(order.get('price')) - payout, 2)
    return order


def order_public_reputation(order: dict[str, Any]) -> dict[str, Any]:
    return {
        'customer_tier': order.get('customer_tier'),
        'customer_rating': order.get('customer_rating'),
        'courier_level': order.get('courier_level'),
        'courier_rating': order.get('courier_rating'),
    }
