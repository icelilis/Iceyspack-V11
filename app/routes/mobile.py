from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.addressing import address_catalog
from app.core.courier_commands import _normalize_phone
from app.core.status_catalog import public_status_label, public_status_short, status_progress
from app.core.platform_bootstrap import bootstrap_payload, system_map_payload
from app.data.loaders import load_config, load_couriers
from app.routes.auth import require_session
from app.services.invoice_service import ensure_order_invoice, get_invoice_by_order
from app.storage.events_store import append_event, list_events
from app.storage.mobile_store import (
    append_delivery_evidence,
    append_driver_incident,
    append_driver_location,
    delete_customer_address,
    last_location_for_order,
    list_driver_locations,
    list_customer_addresses,
    list_delivery_evidence,
    list_driver_incidents,
    list_push_devices,
    save_customer_address,
    save_push_device,
    set_driver_availability,
    remove_push_device,
)
from app.storage.orders_store import get_order, list_orders, save_order
from app.utils.runtime_logging import log_runtime_event
from app.utils.time import utc_now_iso

router = APIRouter(tags=['mobile'])


class AddressUpsertRequest(BaseModel):
    address_id: str | None = None
    label: str = Field(..., min_length=1)
    address: str = Field(..., min_length=3)
    city: str | None = None
    reference: str | None = None


class ProfilePatchRequest(BaseModel):
    display_name: str | None = None
    phone: str | None = None
    email: str | None = None


class DriverAvailabilityRequest(BaseModel):
    available: bool = True


class DriverStatusRequest(BaseModel):
    status: str = Field(..., min_length=2)
    note: str = ''


class DriverLocationRequest(BaseModel):
    latitude: float
    longitude: float
    heading: float | None = None
    accuracy: float | None = None


class DriverIncidentRequest(BaseModel):
    note: str = Field(..., min_length=2)
    kind: str = 'general'


class DeliveryEvidenceRequest(BaseModel):
    note: str = ''
    image_url: str = ''
    signature_name: str = ''


class PushTokenRequest(BaseModel):
    token: str = Field(..., min_length=8)
    platform: str = 'unknown'


STATUS_MAP = {
    'accepted': 'ASSIGNED',
    'aceptado': 'ASSIGNED',
    'assigned': 'ASSIGNED',
    'picked_up': 'PICKED_UP',
    'pickup': 'PICKED_UP',
    'en_recogida': 'PICKED_UP',
    'in_transit': 'IN_TRANSIT',
    'in_route': 'IN_TRANSIT',
    'en_ruta': 'IN_TRANSIT',
    'delivered': 'DELIVERED',
    'entregado': 'DELIVERED',
    'cancelled': 'CANCELLED',
    'incidencia': 'CANCELLED',
    'incident': 'CANCELLED',
}


def _safe_text(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _is_customer_match(order: dict[str, Any], user: dict[str, Any]) -> bool:
    phone = _normalize_phone(str(user.get('phone') or user.get('identifier') or ''))
    order_phone = _normalize_phone(str(order.get('customer_phone') or ''))
    email = _safe_text(user.get('email')).lower()
    return (phone and phone == order_phone) or (email and email == _safe_text(order.get('customer_email')).lower())


def _driver_matches_order(order: dict[str, Any], user: dict[str, Any]) -> bool:
    uid = _safe_text(user.get('user_id')).lower()
    courier_id = _safe_text(user.get('courier_id')).lower()
    phone = _normalize_phone(str(user.get('phone') or user.get('identifier') or ''))
    order_courier_id = _safe_text(order.get('courier_id')).lower()
    order_courier_phone = _normalize_phone(str(order.get('courier_phone') or ''))
    return any(
        x and y and x == y
        for x, y in [
            (courier_id, order_courier_id),
            (phone, order_courier_phone),
            (uid, order_courier_id),
        ]
    )


def _tracking_event_rows(order_id: str) -> list[dict[str, Any]]:
    rows = []
    for event in list_events(order_id):
        rows.append(
            {
                'status': event.get('event'),
                'at': event.get('timestamp'),
                'note': ((event.get('metadata') or {}).get('note') or (event.get('metadata') or {}).get('reference') or ''),
            }
        )
    return rows


def _order_summary(order: dict[str, Any]) -> dict[str, Any]:
    return {
        'order_id': order.get('order_id'),
        'status': order.get('status'),
        'amount': order.get('price') or 0,
        'pickup': order.get('pickup_text'),
        'dropoff': order.get('dropoff_text'),
        'created_at': order.get('created_at'),
        'cod_allowed': float(order.get('cod_total') or 0) >= 0,
    }


def _driver_assignment(order: dict[str, Any]) -> dict[str, Any]:
    return {
        'id': order.get('order_id'),
        'order_id': order.get('order_id'),
        'status': order.get('status'),
        'pickup': order.get('pickup_text'),
        'dropoff': order.get('dropoff_text'),
        'customer_name': order.get('customer_name'),
        'customer_phone': order.get('customer_phone'),
        'amount': order.get('price') or 0,
        'tracking_code': order.get('tracking_code') or order.get('order_id'),
    }


@router.get('/api/public/config')
def public_config() -> dict:
    bootstrap = bootstrap_payload()
    return {
        'ok': True,
        'company_name': bootstrap.get('company_name') or 'IceysPack',
        'legal_company_name': bootstrap.get('legal_company_name') or 'IBL EIRL',
        'support_phone': bootstrap.get('support_phone') or '',
        'support_email': bootstrap.get('support_email') or '',
        'contact_address': bootstrap.get('contact_address') or '',
        'commercial_model': bootstrap.get('commercial_model') or 'platform_logistics',
        'network_mode': bootstrap.get('network_mode') or 'private',
        'primary_corridor': bootstrap.get('primary_corridor') or 'Santiago ↔ Santo Domingo',
        'active_hubs': bootstrap.get('active_hubs') or ['Santiago', 'Santo Domingo'],
        'service_lines': bootstrap.get('service_lines') or [],
        'service_catalog': bootstrap.get('service_catalog') or [],
        'launch_stage': bootstrap.get('launch_stage') or 'FASE_1',
        'launch_phases': bootstrap.get('launch_phases') or [],
        'available_channels': bootstrap.get('available_channels') or ['website', 'whatsapp', 'app'],
        'role_capabilities': bootstrap.get('role_capabilities') or {},
        'intake': bootstrap.get('intake') or {},
        'intake_status': bootstrap.get('intake_status') or {},
        'public': bootstrap.get('public') or {},
    }


@router.get('/api/public/app-config')
def public_app_config() -> dict:
    bootstrap = bootstrap_payload()
    app_cfg = bootstrap.get('app') or {}
    public = bootstrap.get('public') or {}
    return {
        'ok': True,
        'app_name': app_cfg.get('app_name') or 'Iceys',
        'customer_app_enabled': bool(app_cfg.get('customer_app_enabled', public.get('customer_app_enabled', True))),
        'partner_app_enabled': bool(app_cfg.get('partner_app_enabled', public.get('partner_app_enabled', True))),
        'mobile_tracking_enabled': bool(public.get('mobile_tracking_enabled', True)),
        'push_notifications_enabled': bool(app_cfg.get('push_fcm_enabled', app_cfg.get('push_notifications_enabled', True))),
        'public_tracking_enabled': bool(app_cfg.get('public_tracking_enabled', True)),
        'network_mode': bootstrap.get('network_mode') or 'private',
        'primary_corridor': bootstrap.get('primary_corridor') or 'Santiago ↔ Santo Domingo',
        'dispatch_enabled': any(row.get('key') == 'dispatch' and row.get('enabled') for row in (bootstrap.get('service_catalog') or [])),
        'storage_enabled': any(row.get('key') == 'storage' and row.get('enabled') for row in (bootstrap.get('service_catalog') or [])),
        'hub_network_enabled': True,
        'launch_stage': bootstrap.get('launch_stage') or 'FASE_1',
        'launch_phases': bootstrap.get('launch_phases') or [],
        'service_catalog': bootstrap.get('service_catalog') or [],
        'role_capabilities': bootstrap.get('role_capabilities') or {},
        'intake': bootstrap.get('intake') or {},
        'intake_status': bootstrap.get('intake_status') or {},
    }


@router.get('/api/public/system-map')
def public_system_map() -> dict:
    return system_map_payload()


@router.get('/api/customer/profile')
def customer_profile(session: dict = Depends(require_session('customer'))) -> dict:
    user = session['user']
    return user


@router.patch('/api/customer/profile')
def customer_profile_patch(payload: ProfilePatchRequest, session: dict = Depends(require_session('customer'))) -> dict:
    user = dict(session['user'])
    for key in ['display_name', 'phone', 'email']:
        value = getattr(payload, key)
        if value is not None:
            user[key] = value
    from app.storage.mobile_store import save_user
    return save_user(user)


@router.get('/api/customer/addresses')
def customer_addresses(session: dict = Depends(require_session('customer'))) -> dict:
    return {'items': list_customer_addresses(session['user']['user_id'])}


@router.post('/api/customer/addresses')
def customer_addresses_save(payload: AddressUpsertRequest, session: dict = Depends(require_session('customer'))) -> dict:
    row = save_customer_address(session['user']['user_id'], payload.model_dump())
    return {
        'id': row.get('address_id'),
        'label': row.get('label'),
        'address': row.get('address'),
        'city': row.get('city'),
        'reference': row.get('reference'),
    }


@router.patch('/api/customer/addresses/{address_id}')
def customer_addresses_patch(address_id: str, payload: AddressUpsertRequest, session: dict = Depends(require_session('customer'))) -> dict:
    row = save_customer_address(session['user']['user_id'], {**payload.model_dump(), 'address_id': address_id})
    return {
        'id': row.get('address_id'),
        'label': row.get('label'),
        'address': row.get('address'),
        'city': row.get('city'),
        'reference': row.get('reference'),
    }


@router.delete('/api/customer/addresses/{address_id}')
def customer_addresses_delete(address_id: str, session: dict = Depends(require_session('customer'))) -> dict:
    return {'ok': delete_customer_address(session['user']['user_id'], address_id)}


@router.get('/api/customer/orders')
def customer_orders(limit: int = Query(default=50, ge=1, le=200), session: dict = Depends(require_session('customer'))) -> dict:
    user = session['user']
    rows = [_order_summary(row) for row in list_orders() if _is_customer_match(row, user)]
    rows.sort(key=lambda row: str(row.get('created_at') or ''), reverse=True)
    return {'items': rows[:limit]}


@router.get('/api/customer/orders/{order_id}')
def customer_order_detail(order_id: str, session: dict = Depends(require_session('customer'))) -> dict:
    order = get_order(order_id)
    if not order or not _is_customer_match(order, session['user']):
        raise HTTPException(status_code=404, detail='Order not found')
    return order


@router.get('/api/driver/profile')
def driver_profile(session: dict = Depends(require_session('driver'))) -> dict:
    user = dict(session['user'])
    courier_id = _safe_text(user.get('courier_id')).lower()
    if courier_id:
        for row in load_couriers():
            if _safe_text(row.get('mensajero_id')).lower() == courier_id:
                user['courier_csv'] = row
                break
    return user


@router.patch('/api/driver/profile')
def driver_profile_patch(payload: ProfilePatchRequest, session: dict = Depends(require_session('driver'))) -> dict:
    from app.storage.mobile_store import save_user
    user = dict(session['user'])
    for key in ['display_name', 'phone', 'email']:
        value = getattr(payload, key)
        if value is not None:
            user[key] = value
    return save_user(user)


@router.post('/api/driver/availability')
def driver_availability(payload: DriverAvailabilityRequest, session: dict = Depends(require_session('driver'))) -> dict:
    row = set_driver_availability(session['user']['user_id'], payload.available)
    log_runtime_event('driver_availability_changed', {'user_id': session['user']['user_id'], 'available': payload.available}, channel='mobile_driver')
    return {'ok': True, 'available': row.get('available', False)}


@router.get('/api/driver/assignments')
def driver_assignments(include_open: bool = Query(default=True), session: dict = Depends(require_session('driver'))) -> dict:
    user = session['user']
    items: list[dict[str, Any]] = []
    for order in list_orders():
        assigned = _driver_matches_order(order, user)
        if assigned or (include_open and str(order.get('status') or '').upper() in {'CREATED', 'DISPATCHED', 'ASSIGNED', 'PICKED_UP', 'IN_TRANSIT'} and not order.get('courier_id')):
            items.append(_driver_assignment(order))
    items.sort(key=lambda row: str(row.get('order_id') or ''), reverse=True)
    return {'items': items}


@router.get('/api/driver/assignments/{assignment_id}')
def driver_assignment_detail(assignment_id: str, session: dict = Depends(require_session('driver'))) -> dict:
    order = get_order(assignment_id)
    if not order:
        raise HTTPException(status_code=404, detail='Assignment not found')
    if not _driver_matches_order(order, session['user']) and order.get('courier_id'):
        raise HTTPException(status_code=403, detail='Forbidden')
    return {
        **_driver_assignment(order),
        'events': _tracking_event_rows(assignment_id),
        'last_location': last_location_for_order(assignment_id),
        'recent_locations': list_driver_locations(assignment_id, limit=30),
        'incidents': list_driver_incidents(assignment_id),
        'evidence': list_delivery_evidence(assignment_id),
        'route_summary': {
            'pickup_text': order.get('pickup_text') or '',
            'dropoff_text': order.get('dropoff_text') or '',
            'public_status': order.get('public_status') or '',
            'tracking_code': order.get('tracking_code') or order.get('order_id'),
        },
    }


@router.post('/api/driver/assignments/{assignment_id}/accept')
def driver_assignment_accept(assignment_id: str, session: dict = Depends(require_session('driver'))) -> dict:
    order = get_order(assignment_id)
    if not order:
        raise HTTPException(status_code=404, detail='Assignment not found')
    current_courier = _safe_text(order.get('courier_id')).lower()
    my_courier = _safe_text(session['user'].get('courier_id') or session['user'].get('user_id')).lower()
    if current_courier and current_courier != my_courier:
        raise HTTPException(status_code=409, detail='Assignment already taken')
    order['courier_id'] = session['user'].get('courier_id') or session['user'].get('user_id')
    order['courier_phone'] = session['user'].get('phone') or session['user'].get('identifier')
    order['courier_name'] = session['user'].get('display_name') or 'Repartidor Iceys'
    order['status'] = 'ASSIGNED'
    order['public_status'] = public_status_label('ASSIGNED')
    order['public_status_code'] = public_status_short('ASSIGNED')
    order['progress_pct'] = status_progress('ASSIGNED')
    save_order(order)
    append_event(order['order_id'], 'ASSIGNED', actor_role='DRIVER', actor_phone=order['courier_phone'], metadata={'accepted_via': 'app'})
    return {'ok': True, 'assignment': _driver_assignment(order)}


@router.post('/api/driver/assignments/{assignment_id}/status')
def driver_assignment_status(assignment_id: str, payload: DriverStatusRequest, session: dict = Depends(require_session('driver'))) -> dict:
    order = get_order(assignment_id)
    if not order:
        raise HTTPException(status_code=404, detail='Assignment not found')
    if not _driver_matches_order(order, session['user']) and order.get('courier_id'):
        raise HTTPException(status_code=403, detail='Forbidden')
    next_status = STATUS_MAP.get(_safe_text(payload.status).lower(), _safe_text(payload.status).upper())
    order['courier_id'] = order.get('courier_id') or session['user'].get('courier_id') or session['user'].get('user_id')
    order['courier_phone'] = order.get('courier_phone') or session['user'].get('phone') or session['user'].get('identifier')
    order['courier_name'] = order.get('courier_name') or session['user'].get('display_name') or 'Repartidor Iceys'
    order['status'] = next_status
    order['public_status'] = public_status_label(next_status)
    order['public_status_code'] = public_status_short(next_status)
    order['progress_pct'] = status_progress(next_status)
    order['updated_at'] = utc_now_iso()
    if next_status == 'DELIVERED':
        order['delivered_at'] = utc_now_iso()
    save_order(order)
    append_event(order['order_id'], next_status, actor_role='DRIVER', actor_phone=order['courier_phone'], metadata={'note': payload.note})
    return {'ok': True, 'assignment': _driver_assignment(order)}


@router.post('/api/driver/assignments/{assignment_id}/location')
def driver_assignment_location(assignment_id: str, payload: DriverLocationRequest, session: dict = Depends(require_session('driver'))) -> dict:
    order = get_order(assignment_id)
    if not order:
        raise HTTPException(status_code=404, detail='Assignment not found')
    if not _driver_matches_order(order, session['user']) and order.get('courier_id'):
        raise HTTPException(status_code=403, detail='Forbidden')
    row = append_driver_location(
        {
            'order_id': assignment_id,
            'driver_user_id': session['user']['user_id'],
            'courier_id': session['user'].get('courier_id') or '',
            'latitude': payload.latitude,
            'longitude': payload.longitude,
            'heading': payload.heading,
            'accuracy': payload.accuracy,
        }
    )
    order['last_location'] = {'latitude': payload.latitude, 'longitude': payload.longitude, 'captured_at': row['timestamp']}
    save_order(order)
    return {'ok': True, 'last_location': order['last_location']}


@router.post('/api/driver/assignments/{assignment_id}/incident')
def driver_assignment_incident(assignment_id: str, payload: DriverIncidentRequest, session: dict = Depends(require_session('driver'))) -> dict:
    order = get_order(assignment_id)
    if not order:
        raise HTTPException(status_code=404, detail='Assignment not found')
    row = append_driver_incident(
        {
            'order_id': assignment_id,
            'driver_user_id': session['user']['user_id'],
            'kind': payload.kind,
            'note': payload.note,
        }
    )
    append_event(assignment_id, 'INCIDENT_REPORTED', actor_role='DRIVER', actor_phone=session['user'].get('phone') or '', metadata={'note': payload.note, 'kind': payload.kind})
    return {'ok': True, 'incident': row}


@router.post('/api/driver/assignments/{assignment_id}/evidence')
def driver_assignment_evidence(assignment_id: str, payload: DeliveryEvidenceRequest, session: dict = Depends(require_session('driver'))) -> dict:
    order = get_order(assignment_id)
    if not order:
        raise HTTPException(status_code=404, detail='Assignment not found')
    row = append_delivery_evidence(
        {
            'order_id': assignment_id,
            'driver_user_id': session['user']['user_id'],
            'note': payload.note,
            'image_url': payload.image_url,
            'signature_name': payload.signature_name,
        }
    )
    if payload.image_url:
        order['proof_url'] = payload.image_url
        save_order(order)
    append_event(assignment_id, 'DELIVERY_EVIDENCE', actor_role='DRIVER', actor_phone=session['user'].get('phone') or '', metadata={'note': payload.note, 'image_url': payload.image_url})
    return {'ok': True, 'evidence': row}


@router.post('/api/mobile/push-token')
def mobile_push_token(payload: PushTokenRequest, session: dict = Depends(require_session())) -> dict:
    row = save_push_device(session['user']['user_id'], session['role'], payload.platform, payload.token)
    return {'ok': True, 'device': row}


@router.delete('/api/mobile/push-token')
def mobile_push_token_delete(token: str = Query(..., min_length=8), session: dict = Depends(require_session())) -> dict:
    return {'ok': remove_push_device(token)}
