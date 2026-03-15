from __future__ import annotations

from html import escape

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.core.status_catalog import public_status_label, public_status_short, status_progress
from app.storage.events_store import list_events
from app.storage.mobile_store import last_location_for_order, list_driver_locations
from app.storage.orders_store import get_order

router = APIRouter(tags=['tracking'])


def _tracking_payload(order_id: str) -> dict:
    order = get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail='Order not found')
    events = list_events(order_id)
    state = order.get('status')
    last_location = order.get('last_location') or last_location_for_order(order_id)
    normalized_events = [
        {
            'status': row.get('event'),
            'at': row.get('timestamp'),
            'note': ((row.get('metadata') or {}).get('note') or ''),
        }
        for row in events
    ]
    recent_locations = [
        {
            'latitude': row.get('latitude'),
            'longitude': row.get('longitude'),
            'captured_at': row.get('timestamp'),
            'heading': row.get('heading'),
            'accuracy': row.get('accuracy'),
        }
        for row in list_driver_locations(order_id, limit=30)
    ]
    return {
        'order_id': order.get('order_id'),
        'tracking_code': order.get('tracking_code') or order.get('order_id'),
        'tracking_url': order.get('tracking_url') or '',
        'state': state,
        'public_status': order.get('public_status') or public_status_label(state),
        'public_status_code': order.get('public_status_code') or public_status_short(state),
        'progress_pct': order.get('progress_pct') or status_progress(state),
        'channel': order.get('transportista_name') or order.get('route_type') or 'IceysPack',
        'eta': order.get('eta') or '',
        'pickup': order.get('pickup_text') or '',
        'dropoff': order.get('dropoff_text') or '',
        'amount': order.get('price') or 0,
        'cod_allowed': True,
        'last_location': last_location,
        'recent_locations': recent_locations,
        'events': normalized_events,
        'raw_events': events,
        'order': order,
    }


@router.get('/api/tracking/{order_id}')
def api_tracking(order_id: str) -> dict:
    return _tracking_payload(order_id)


@router.get('/api/track/{order_id}')
def api_tracking_legacy(order_id: str) -> dict:
    return _tracking_payload(order_id)


@router.get('/estado', response_class=HTMLResponse)
def tracking_page(id: str = Query(...)) -> str:
    payload = _tracking_payload(id)
    order = payload['order']
    events_for_html = payload.get('raw_events') or []
    items = ''.join(
        f"<li><strong>{escape(str(e.get('event') or e.get('status') or ''))}</strong> — {escape(str(e.get('timestamp') or e.get('at') or ''))}</li>" for e in events_for_html
    ) or '<li>Sin eventos todavía.</li>'
    return f"""
    <html><body style='font-family:Arial,sans-serif;padding:24px;max-width:760px;margin:auto'>
      <h1>Estado del pedido {escape(id)}</h1>
      <p><strong>Estado actual:</strong> {escape(str(order.get('public_status') or public_status_label(order.get('status')) or ''))}</p>
      <p><strong>Código de tracking:</strong> {escape(str(order.get('tracking_code') or order.get('order_id') or ''))}</p>
      <p><strong>Recogida:</strong> {escape(str(order.get('pickup_text') or ''))}</p>
      <p><strong>Entrega:</strong> {escape(str(order.get('dropoff_text') or ''))}</p>
      <p><strong>Precio:</strong> RD$ {escape(str(order.get('price') or ''))}</p>
      <h2>Eventos</h2>
      <ul>{items}</ul>
    </body></html>
    """
