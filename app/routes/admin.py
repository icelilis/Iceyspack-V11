from __future__ import annotations

import hmac

from fastapi import APIRouter, Header, HTTPException, Query

from app.models import (
    CargoMovementCreate,
    CargoOrderCreate,
    CourierCommandRequest,
    HubPackageMoveRequest,
    StorageInventoryUpsertRequest,
    StorageMovementRequest,
    TransportQuoteCreate,
    UpdateOrderStatusRequest,
)
from app.core.courier_commands import handle_courier_command
from app.core.status_catalog import public_status_label, public_status_short, status_progress
from app.core.status_machine import can_transition
from app.data.loaders import reset_caches
from app.services.dispatch_service import dispatch_order
from app.services.invoice_service import ensure_order_invoice, get_invoice, get_invoice_by_order, list_invoices
from app.services.reports_service import build_daily_summary
from app.services.reputation_service import get_customer_profile, get_driver_profile, list_customer_profiles, list_driver_profiles
from app.services.storage_billing_service import list_storage_billing, rebuild_storage_billing
from app.services.transport_service import build_transport_quote, build_transport_quote_from_request, default_cargo_movement_row, transport_catalog
from app.services.warehouse_service import compute_capacity_rows, lookup_qr_or_code
from app.services.operations_sync import resolve_operations_sheet_id, resolve_operations_workbook_path, sync_operations_google_sheet, sync_operations_workbook
from app.settings import get_settings
from app.storage.events_store import append_event
from app.storage.hub_ops_store import append_hub_movement, get_package_hub, save_package_hub
from app.storage.orders_store import get_order, list_orders, save_order
from app.storage.storage_ops_store import append_storage_movement, list_storage_inventory, list_storage_movements, upsert_storage_inventory
from app.storage.transport_ops_store import append_cargo_movement, get_cargo_order, get_cargo_quote, list_cargo_movements, list_cargo_orders, list_cargo_quotes, list_transport_requests, save_cargo_order, save_cargo_quote
from app.utils.ids import new_movement_id
from app.utils.time import utc_now_iso
from app.utils.runtime_logging import ADMIN_AUDIT_PATH, log_admin_audit, read_jsonl

router = APIRouter(prefix='/api/admin', tags=['admin'])
SETTINGS = get_settings()


def _require_admin(x_admin_token: str | None) -> None:
    provided = (x_admin_token or '').strip()
    expected = (SETTINGS.admin_token or '').strip()
    if not provided or not expected or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail='Unauthorized')


def _audit(action: str, payload: dict | None = None) -> None:
    log_admin_audit(action, payload or {})


@router.get('/orders')
def admin_list_orders(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_orders()


@router.post('/dispatch/{order_id}')
def admin_dispatch_order(order_id: str, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    try:
        result = dispatch_order(order_id)
        _audit('dispatch_order', {'order_id': order_id})
        return result
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post('/courier-command')
def admin_courier_command(payload: CourierCommandRequest, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    handled, reply = handle_courier_command(payload.from_number, payload.body)
    return {'handled': handled, 'reply': reply}


@router.post('/orders/{order_id}/status')
def admin_update_status(order_id: str, payload: UpdateOrderStatusRequest, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    order = get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail='Order not found')
    current = str(order.get('status') or 'CREATED').upper()
    if not can_transition(current, payload.status):
        raise HTTPException(status_code=400, detail=f'Invalid transition from {current} to {payload.status}')
    order['status'] = payload.status
    order['public_status'] = public_status_label(payload.status)
    order['public_status_code'] = public_status_short(payload.status)
    order['progress_pct'] = status_progress(payload.status)
    order['updated_at'] = utc_now_iso()
    save_order(order)
    append_event(order_id, payload.status, actor_role='ADMIN', actor_phone=payload.actor_phone or '', metadata=payload.metadata)
    _audit('order_status_update', {'order_id': order_id, 'status': payload.status})
    return order




@router.get('/reputation/couriers')
def admin_reputation_couriers(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_driver_profiles()


@router.get('/reputation/couriers/{courier_id}')
def admin_reputation_courier(courier_id: str, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    row = get_driver_profile(courier_id=courier_id)
    if not row:
        raise HTTPException(status_code=404, detail='Courier not found')
    return row


@router.get('/reputation/customers')
def admin_reputation_customers(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_customer_profiles()


@router.get('/reputation/customers/{phone}')
def admin_reputation_customer(phone: str, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    row = get_customer_profile(phone)
    if not row:
        raise HTTPException(status_code=404, detail='Customer not found')
    return row


@router.get('/invoices')
def admin_list_invoices(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_invoices()


@router.get('/audit-log')
def admin_audit_log(limit: int = Query(default=100, ge=1, le=500), x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return read_jsonl(ADMIN_AUDIT_PATH, limit=limit)


@router.get('/orders/{order_id}/proforma')
def admin_order_proforma(order_id: str, regenerate: bool = Query(default=False), x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    order = get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail='Order not found')
    invoice = ensure_order_invoice(order, regenerate=regenerate) if regenerate or not get_invoice_by_order(order_id) else get_invoice_by_order(order_id)
    return {'ok': True, 'proforma': invoice}


@router.get('/invoices/{invoice_id}')
def admin_get_invoice(invoice_id: str, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    row = get_invoice(invoice_id)
    if not row:
        raise HTTPException(status_code=404, detail='Invoice not found')
    return row


@router.get('/reports/daily')
def admin_report_daily(x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    return build_daily_summary()


@router.post('/sync-operations')
def admin_sync_operations(x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    path = sync_operations_workbook(reason='admin_manual_sync')
    _audit('sync_operations_workbook', {'path': str(path) if path else None})
    return {'ok': path is not None, 'path': str(path) if path else None}


@router.get('/operations-workbook')
def admin_operations_workbook(x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    path = resolve_operations_workbook_path()
    sheet_id = resolve_operations_sheet_id()
    return {'ok': (path is not None and path.exists()) or bool(sheet_id), 'path': str(path) if path else None, 'google_sheets_id': sheet_id}


@router.post('/sync-operations-google')
def admin_sync_operations_google(x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    sheet_id = sync_operations_google_sheet(reason='admin_manual_sync_google')
    _audit('sync_operations_google', {'google_sheets_id': sheet_id})
    return {'ok': bool(sheet_id), 'google_sheets_id': sheet_id}


@router.post('/reload-data')
def admin_reload_data(x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    reset_caches()
    _audit('reload_data')
    return {'ok': True}


@router.get('/storage/inventory')
def admin_storage_inventory(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_storage_inventory()


@router.post('/storage/inventory/upsert')
def admin_storage_inventory_upsert(payload: StorageInventoryUpsertRequest, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    row = upsert_storage_inventory(payload.model_dump())
    _audit('storage_inventory_upsert', {'cliente_id': payload.cliente_id, 'sku': payload.sku, 'hub_id': payload.hub_id})
    return {'ok': True, 'row': row}


@router.get('/storage/movements')
def admin_storage_movements(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_storage_movements()


@router.post('/storage/movements')
def admin_storage_movement_create(payload: StorageMovementRequest, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    row = append_storage_movement({'mov_id': new_movement_id(), **payload.model_dump()})
    _audit('storage_movement_create', {'cliente_id': payload.cliente_id, 'sku': payload.sku, 'cantidad': payload.cantidad})
    return {'ok': True, 'row': row}




@router.get('/storage/billing')
def admin_storage_billing(period: str | None = Query(default=None), x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    rows = list_storage_billing()
    if period:
        return [row for row in rows if str(row.get('periodo') or '').strip() == period]
    return rows


@router.post('/storage/billing/rebuild')
def admin_storage_billing_rebuild(period: str | None = Query(default=None), x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    rows = rebuild_storage_billing(period=period, persist=True)
    _audit('storage_billing_rebuild', {'period': period, 'count': len(rows)})
    return {'ok': True, 'rows': rows, 'count': len(rows)}


@router.get('/hubs/capacity')
def admin_hub_capacity(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return compute_capacity_rows()


@router.get('/qr/lookup')
def admin_qr_lookup(value: str = Query(..., min_length=1), x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    return lookup_qr_or_code(value)

@router.post('/packages/move')
def admin_package_move(payload: HubPackageMoveRequest, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    package = get_package_hub(payload.package_id)
    if not package:
        raise HTTPException(status_code=404, detail='Package not found')
    package['hub_id'] = payload.hub_destino or package.get('hub_id')
    package['location_id'] = payload.location_destino or package.get('location_id')
    package['estado'] = payload.accion
    package['usuario_ultimo_movimiento'] = payload.usuario
    package['fecha_ultimo_movimiento'] = utc_now_iso()
    save_package_hub(package)
    movement = append_hub_movement({'mov_id': new_movement_id(), **payload.model_dump()})
    _audit('package_move', {'package_id': payload.package_id, 'accion': payload.accion, 'hub_destino': payload.hub_destino})
    return {'ok': True, 'package': package, 'movement': movement}


@router.get('/transport/catalog')
def admin_transport_catalog(x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    return transport_catalog()


@router.get('/transport/requests')
def admin_transport_requests(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_transport_requests()


@router.get('/transport/quotes')
def admin_transport_quotes(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_cargo_quotes()


@router.post('/transport/quotes')
def admin_transport_quote_create(payload: TransportQuoteCreate, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    if payload.solicitud_id:
        quote = build_transport_quote_from_request(payload.solicitud_id, payload.model_dump(exclude_unset=True))
        quote_row = {
            'cotizacion_id': new_movement_id('COT'),
            'fecha': utc_now_iso(),
            'solicitud_id': payload.solicitud_id,
            **{k: v for k, v in quote.items() if k != 'tariff_row' and k != 'solicitud'},
            'observacion': payload.observacion,
        }
        save_cargo_quote(quote_row)
        _audit('transport_quote_create', {'solicitud_id': payload.solicitud_id, 'cotizacion_id': quote_row['cotizacion_id']})
        return {'ok': True, 'quote': quote_row}
    quote = build_transport_quote(payload.model_dump(exclude_unset=True))
    _audit('transport_quote_preview', {'tarifa_id': payload.tarifa_id, 'tipo_servicio': payload.tipo_servicio})
    return {'ok': bool(quote.get('ok')), 'quote': quote}


@router.get('/transport/orders')
def admin_transport_orders(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_cargo_orders()


@router.post('/transport/orders')
def admin_transport_order_create(payload: CargoOrderCreate, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    quote = get_cargo_quote(payload.cotizacion_id)
    if not quote:
        raise HTTPException(status_code=404, detail='Cotización de carga no encontrada')
    row = {
        'orden_carga_id': new_movement_id('OCG'),
        'fecha': utc_now_iso(),
        'cotizacion_id': payload.cotizacion_id,
        'solicitud_id': quote.get('solicitud_id'),
        'cliente_nombre': payload.cliente_nombre or quote.get('cliente_nombre') or '',
        'telefono': payload.telefono or quote.get('telefono') or '',
        'tipo_servicio': quote.get('tipo_servicio'),
        'tipo_camion': quote.get('tipo_camion'),
        'transportista_carga_id': payload.transportista_carga_id,
        'camion_id': payload.camion_id,
        'origen_ciudad': quote.get('origen_ciudad'),
        'destino_ciudad': quote.get('destino_ciudad'),
        'direccion_origen': payload.direccion_origen,
        'direccion_destino': payload.direccion_destino,
        'ayudantes': quote.get('ayudantes') or 0,
        'total_pactado_RD$': quote.get('total_estimado_RD$') or 0,
        'estado_orden_carga': 'PENDIENTE_COORDINACION',
        'fecha_programada': payload.fecha_programada,
        'observacion': payload.observacion,
    }
    save_cargo_order(row)
    append_cargo_movement(default_cargo_movement_row(row['orden_carga_id'], '', row['estado_orden_carga'], payload.transportista_carga_id, payload.camion_id, 'admin', 'Orden de carga creada'))
    _audit('transport_order_create', {'orden_carga_id': row['orden_carga_id'], 'cotizacion_id': payload.cotizacion_id})
    return {'ok': True, 'orden_carga': row}


@router.get('/transport/movements')
def admin_transport_movements(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    _require_admin(x_admin_token)
    return list_cargo_movements()


@router.post('/transport/movements')
def admin_transport_movement_create(payload: CargoMovementCreate, x_admin_token: str | None = Header(default=None)) -> dict:
    _require_admin(x_admin_token)
    order = get_cargo_order(payload.orden_carga_id)
    if not order:
        raise HTTPException(status_code=404, detail='Orden de carga no encontrada')
    prev = payload.estado_anterior or str(order.get('estado_orden_carga') or '').strip()
    order['estado_orden_carga'] = payload.estado_nuevo
    if payload.transportista_carga_id:
        order['transportista_carga_id'] = payload.transportista_carga_id
    if payload.camion_id:
        order['camion_id'] = payload.camion_id
    save_cargo_order(order)
    movement = append_cargo_movement({
        'mov_carga_id': new_movement_id('MCG'),
        'fecha_hora': utc_now_iso(),
        'orden_carga_id': payload.orden_carga_id,
        'estado_anterior': prev,
        'estado_nuevo': payload.estado_nuevo,
        'transportista_carga_id': payload.transportista_carga_id or order.get('transportista_carga_id'),
        'camion_id': payload.camion_id or order.get('camion_id'),
        'usuario': payload.usuario,
        'evidencia_url': payload.evidencia_url,
        'observacion': payload.observacion,
    })
    _audit('transport_movement_create', {'orden_carga_id': payload.orden_carga_id, 'estado_nuevo': payload.estado_nuevo})
    return {'ok': True, 'orden_carga': order, 'movement': movement}
