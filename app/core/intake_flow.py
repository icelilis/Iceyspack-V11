from __future__ import annotations

from typing import Any

from app.core.quote_engine import quote_from_matches, quote_from_texts
from app.core.territory_matcher import try_extract_two_locations
from app.core.status_catalog import public_status_label, public_status_short, status_progress
from app.data.loaders import load_tenant
from app.services.dispatch_service import dispatch_order
from app.services.reputation_service import apply_customer_snapshot
from app.settings import get_settings
from app.storage.events_store import append_event
from app.storage.orders_store import save_order
from app.storage.sessions_store import clear_session, load_session, save_session
from app.utils.ids import new_order_id
from app.utils.time import utc_now_iso

SETTINGS = get_settings()
YES_WORDS = {'si', 'sí', 'yes', 'crear', 'confirmar', 'ok', 'dale', 'listo'}
NO_WORDS = {'no', 'cancelar', 'detener', 'salir'}


def _clean_text(text: str) -> str:
    return (text or '').strip()


def _extract_cod_amount(text: str) -> float | None:
    text = _clean_text(text).lower()
    if not text.startswith('cod '):
        return None
    try:
        return float(text.split()[1])
    except Exception:
        return None


def _tracking_url(order_id: str) -> str:
    if not SETTINGS.public_base_url:
        return f'/estado?id={order_id}'
    return f'{SETTINGS.public_base_url}/estado?id={order_id}'


def _build_order_from_session(phone: str, session: dict[str, Any]) -> dict[str, Any]:
    order_id = new_order_id()
    tracking_url = _tracking_url(order_id)
    tenant = load_tenant(session.get('tenant_id') or 'PARTICULAR') or {}
    fee_pct = session.get('fee_platform_pct')
    try:
        fee_pct = float(fee_pct if fee_pct is not None else tenant.get('fee_plataforma_pct') or 20)
    except Exception:
        fee_pct = 20.0
    payout = int(round(int(session['price']) * (1.0 - max(0.0, min(90.0, fee_pct)) / 100.0)))
    cod_total = float(session.get('cod_total') or 0)
    order = {
        'order_id': order_id,
        'tracking_code': order_id,
        'status': 'CREATED',
        'public_status': public_status_label('CREATED'),
        'public_status_code': public_status_short('CREATED'),
        'progress_pct': status_progress('CREATED'),
        'source': session.get('source', 'chat'),
        'channel': session.get('channel', 'WHATSAPP_META'),
        'customer_name': session.get('customer_name') or session.get('profile_name') or 'Cliente',
        'customer_phone': phone.replace('whatsapp:', '').strip(),
        'pickup_text': session['pickup_text'],
        'dropoff_text': session['dropoff_text'],
        'pickup_code': session['pickup_code'],
        'dropoff_code': session['dropoff_code'],
        'pickup_zone': session['pickup_zone'],
        'dropoff_zone': session['dropoff_zone'],
        'city': session.get('city') or SETTINGS.default_city,
        'tenant_id': session.get('tenant_id') or 'PARTICULAR',
        'cod_total': cod_total,
        'payment_status': 'COD_PENDING' if cod_total > 0 else 'UNPAID',
        'notes': session.get('notes') or '',
        'price': int(session['price']),
        'route_type': session['route_type'],
        'fee_platform_pct': fee_pct,
        'payout_courier': payout,
        'tracking_url': tracking_url,
        'created_at': utc_now_iso(),
        'updated_at': utc_now_iso(),
    }
    apply_customer_snapshot(order)
    return order


def _finalize_order(order: dict[str, Any], actor_phone: str, metadata: dict[str, Any]) -> str:
    save_order(order)
    append_event(order['order_id'], 'CREATED', actor_role='CUSTOMER', actor_phone=actor_phone, metadata=metadata)
    if SETTINGS.auto_dispatch_on_create:
        dispatch_result = dispatch_order(order['order_id'])
        return (
            f"Pedido creado con ID *{order['order_id']}*. Envío RD$ {order['price']}.\n"
            f"Tracking: {order['tracking_url']}\n"
            f"Despachado a {dispatch_result.get('transportista') or dispatch_result.get('route_type')}."
        )
    return f"Pedido creado con ID *{order['order_id']}*. Envío RD$ {order['price']}.\nTracking: {order['tracking_url']}"


def _save_quote_to_session(session: dict[str, Any], quote: dict[str, Any], pickup_text: str, dropoff_text: str) -> dict[str, Any]:
    session.update(
        {
            'pickup_text': pickup_text,
            'dropoff_text': dropoff_text,
            'price': quote['price'],
            'pickup_zone': quote['pickup_zone'],
            'dropoff_zone': quote['dropoff_zone'],
            'pickup_code': quote['pickup_code'],
            'dropoff_code': quote['dropoff_code'],
            'route_type': quote['route_type'],
            'fee_platform_pct': quote.get('fee_platform_pct'),
            'cod_total': 0,
            'stage': 'awaiting_confirmation',
        }
    )
    return session


def _try_one_shot_quote(phone: str, text: str, session: dict[str, Any]) -> str | None:
    matches = try_extract_two_locations(text, city=session.get('city'))
    if len(matches) < 2:
        return None
    quote = quote_from_matches(matches[0], matches[1], tenant_id=session.get('tenant_id'))
    if not quote.get('ok'):
        return None
    session = _save_quote_to_session(session, quote, matches[0].official_name, matches[1].official_name)
    save_session(phone, session)
    cod_text = 'Si lleva cobro contra entrega responde *COD 1250*.' if quote.get('cod_allowed', True) else 'Esta ruta no admite COD; si quieres crear el pedido responde *CREAR*.'
    return f"{quote['message']}\n\nSi deseas crear el pedido responde *CREAR*.\n{cod_text}\nSi quieres cancelar responde *NO*."


def handle_customer_message(from_number: str, body: str, metadata: dict[str, Any] | None = None) -> str:
    phone = from_number.replace('whatsapp:', '').strip()
    text = _clean_text(body)
    metadata = metadata or {}
    session = load_session(phone)
    if metadata.get('profile_name') and not session.get('profile_name'):
        session['profile_name'] = metadata.get('profile_name')
    if metadata.get('channel') and not session.get('channel'):
        session['channel'] = metadata['channel']

    if not text or text.lower() in {'hola', 'buenas', 'hello', 'inicio', 'start', 'menu', 'menú'}:
        save_session(phone, {**session, 'stage': 'awaiting_pickup', 'source': 'chat', 'channel': session.get('channel') or 'WHATSAPP_META'})
        return 'Hola, soy IceysPack. Envíame el *sector de recogida* para cotizar tu envío.'

    if session.get('stage') in {None, '', 'awaiting_pickup'}:
        one_shot = _try_one_shot_quote(phone, text, {**session, 'stage': 'awaiting_pickup'})
        if one_shot:
            return one_shot
        session['pickup_text'] = text
        session['stage'] = 'awaiting_dropoff'
        save_session(phone, session)
        return 'Perfecto. Ahora envíame el *sector de entrega*.'

    if session.get('stage') == 'awaiting_dropoff':
        session['dropoff_text'] = text
        quote = quote_from_texts(session['pickup_text'], session['dropoff_text'], city=session.get('city'), tenant_id=session.get('tenant_id'))
        if not quote.get('ok'):
            return 'No pude ubicar una de las zonas. Intenta con otro nombre de sector o barrio.'
        session = _save_quote_to_session(session, quote, session['pickup_text'], session['dropoff_text'])
        save_session(phone, session)
        cod_text = 'Si lleva cobro contra entrega responde *COD 1250*.' if quote.get('cod_allowed', True) else 'Esta ruta no admite COD; si quieres crear el pedido responde *CREAR*.'
        return f"{quote['message']}\n\nSi deseas crear el pedido responde *CREAR*.\n{cod_text}\nSi quieres cancelar responde *NO*."

    if session.get('stage') == 'awaiting_confirmation':
        lower = text.lower()
        cod_amount = _extract_cod_amount(text)
        if cod_amount is not None:
            session['cod_total'] = cod_amount
            order = _build_order_from_session(phone, session)
            clear_session(phone)
            return _finalize_order(order, phone, {'cod_total': cod_amount})
        if lower in YES_WORDS:
            order = _build_order_from_session(phone, session)
            clear_session(phone)
            return _finalize_order(order, phone, {})
        if lower in NO_WORDS:
            clear_session(phone)
            return 'Entendido. Cancelé la cotización actual.'
        return 'Responde *CREAR*, *COD 1250* o *NO*.'

    save_session(phone, {**session, 'stage': 'awaiting_pickup', 'source': 'chat', 'channel': session.get('channel') or 'WHATSAPP_META'})
    return 'Vamos a iniciar de nuevo. Envíame el *sector de recogida*.'
