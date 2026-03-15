from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request

from app.core.addressing import address_catalog, format_address_text, match_result_from_address, validate_structured_address
from app.core.quote_engine import quote_from_matches, quote_from_texts
from app.core.status_catalog import public_status_label, public_status_short, status_progress
from app.models import CargoOrderCreate, CreateOrderRequest, IntakeRequest, LeadBoardActionRequest, LeadRequest, QuoteRequest, QuoteResponse, TransportQuoteCreate, TransportRequestCreate
from app.services.dispatch_service import dispatch_order
from app.services.reputation_service import apply_customer_snapshot, order_public_reputation
from app.services.invoice_service import ensure_order_invoice, get_invoice, get_invoice_by_order
from app.services.transport_service import build_transport_quote, build_transport_quote_from_request, transport_catalog
from app.settings import get_settings
from app.core.launch_intake import apply_lead_board_action, checklist_payload, evaluate_intake, intake_catalog_payload, intake_status_payload, lead_audit_payload, lead_board_payload, playbooks_payload
from app.core.release_closure import release_audit_payload, release_diff_payload, release_manifest_payload
from app.storage.events_store import append_event, list_events
from app.storage.hub_ops_store import append_hub_movement, save_package_hub
from app.storage.leads_store import save_lead
from app.storage.transport_ops_store import get_transport_request, save_cargo_order, save_cargo_quote, save_transport_request
from app.storage.orders_store import get_order, save_order
from app.utils.ids import new_movement_id, new_order_id, new_package_id
from app.utils.time import utc_now_iso

router = APIRouter(prefix='/api/public', tags=['public'])
legacy_router = APIRouter(prefix='/api', tags=['public-legacy'])
SETTINGS = get_settings()


def _tracking_url(order_id: str) -> str:
    if not SETTINGS.public_base_url:
        return f'/estado?id={order_id}'
    return f'{SETTINGS.public_base_url}/estado?id={order_id}'


def _normalize_tracking_payload(order: dict[str, Any] | None, events: list[dict[str, Any]]) -> dict[str, Any]:
    order = order or {}
    state = order.get('status')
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
        'events': events,
        'reputation': order_public_reputation(order),
        'order': order,
    }





def _runtime_route_manifest(request: Request) -> dict[str, Any]:
    try:
        routes = []
        counts: dict[str, int] = {'total_routes': 0, 'public_routes': 0, 'mobile_routes': 0, 'auth_routes': 0, 'admin_routes': 0}
        for route in request.app.routes:
            path_value = getattr(route, 'path', '') or ''
            methods = sorted(list(getattr(route, 'methods', []) or []))
            if not path_value or path_value.startswith('/openapi') or path_value.startswith('/docs') or path_value.startswith('/redoc'):
                continue
            counts['total_routes'] += 1
            if path_value.startswith('/api/public') or path_value.startswith('/api/tracking'):
                counts['public_routes'] += 1
            if path_value.startswith('/api/auth'):
                counts['auth_routes'] += 1
            if path_value.startswith('/api/mobile') or path_value.startswith('/api/driver') or path_value.startswith('/api/customer'):
                counts['mobile_routes'] += 1
            if path_value.startswith('/api/admin'):
                counts['admin_routes'] += 1
            routes.append({'path': path_value, 'methods': methods, 'name': getattr(route, 'name', '')})
        return {'ok': True, 'summary': counts, 'routes': routes}
    except Exception:
        return release_manifest_payload()

def _build_structured_match(payload: QuoteRequest | CreateOrderRequest, side: str) -> dict[str, Any] | None:
    city = getattr(payload, f'{side}_city', None)
    sector = getattr(payload, f'{side}_sector', None)
    subsector = getattr(payload, f'{side}_subsector', None)
    reference = getattr(payload, f'{side}_reference', None)
    text = getattr(payload, f'{side}_text', None)
    if not any([city, sector, subsector, reference]):
        return None
    result = validate_structured_address(city=city, sector=sector, subsector=subsector, reference=reference, free_text=text)
    result['text'] = text or format_address_text(city, sector, subsector, reference)
    return result


def _quote_from_payload(payload: QuoteRequest | CreateOrderRequest) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None]:
    pickup_structured = _build_structured_match(payload, 'pickup')
    dropoff_structured = _build_structured_match(payload, 'dropoff')

    if pickup_structured and dropoff_structured:
        if not pickup_structured.get('ok'):
            return ({'ok': False, 'message': f"Origen inválido: {pickup_structured.get('message', 'revisar dirección')}"}, pickup_structured, dropoff_structured)
        if not dropoff_structured.get('ok'):
            return ({'ok': False, 'message': f"Destino inválido: {dropoff_structured.get('message', 'revisar dirección')}"}, pickup_structured, dropoff_structured)
        pick = match_result_from_address(pickup_structured)
        drop = match_result_from_address(dropoff_structured)
        quote = quote_from_matches(pick, drop, cod_total=float(getattr(payload, 'cod_total', 0) or 0), tenant_id=getattr(payload, 'tenant_id', None))
        quote.update(
            {
                'pickup_match': pick,
                'dropoff_match': drop,
                'hub_suggested': dropoff_structured.get('hub_sugerido'),
                'structured_ok': True,
                'risk_level': max(pickup_structured.get('risk_level', 'BAJO'), dropoff_structured.get('risk_level', 'BAJO')),
            }
        )
        return quote, pickup_structured, dropoff_structured

    quote = quote_from_texts(
        getattr(payload, 'pickup_text', ''),
        getattr(payload, 'dropoff_text', ''),
        city=getattr(payload, 'city', None),
        cod_total=float(getattr(payload, 'cod_total', 0) or 0),
        tenant_id=getattr(payload, 'tenant_id', None),
    )
    quote['structured_ok'] = False
    return quote, pickup_structured, dropoff_structured


@router.get('/address/catalog')
def public_address_catalog(city: str | None = None, sector: str | None = None) -> dict:
    return address_catalog(city=city, sector=sector)


@router.get('/quote', response_model=QuoteResponse)
def quote_get(
    pickup_text: str = Query('', min_length=0),
    dropoff_text: str = Query('', min_length=0),
    city: str | None = None,
    tenant_id: str | None = None,
    cod_total: float = 0,
    pickup_city: str | None = None,
    pickup_sector: str | None = None,
    pickup_subsector: str | None = None,
    pickup_reference: str | None = None,
    dropoff_city: str | None = None,
    dropoff_sector: str | None = None,
    dropoff_subsector: str | None = None,
    dropoff_reference: str | None = None,
):
    payload = QuoteRequest(
        pickup_text=pickup_text,
        dropoff_text=dropoff_text,
        city=city,
        tenant_id=tenant_id,
        cod_total=cod_total,
        pickup_city=pickup_city,
        pickup_sector=pickup_sector,
        pickup_subsector=pickup_subsector,
        pickup_reference=pickup_reference,
        dropoff_city=dropoff_city,
        dropoff_sector=dropoff_sector,
        dropoff_subsector=dropoff_subsector,
        dropoff_reference=dropoff_reference,
    )
    quote, _, _ = _quote_from_payload(payload)
    return QuoteResponse(**{k: v for k, v in quote.items() if k in QuoteResponse.model_fields})


@router.post('/quote', response_model=QuoteResponse)
def quote_post(payload: QuoteRequest):
    quote, _, _ = _quote_from_payload(payload)
    return QuoteResponse(**{k: v for k, v in quote.items() if k in QuoteResponse.model_fields})


@router.post('/orders')
def create_order(payload: CreateOrderRequest) -> dict:
    quote, pickup_structured, dropoff_structured = _quote_from_payload(payload)
    if not quote.get('ok'):
        raise HTTPException(status_code=400, detail=quote.get('message', 'No pude cotizar esa ruta.'))

    pickup_match = quote['pickup_match']
    dropoff_match = quote['dropoff_match']
    now = utc_now_iso()
    order_id = new_order_id()
    cod_total = float(payload.cod_total or 0)
    package_id = new_package_id(order_id)
    pickup_text = payload.pickup_text or format_address_text(payload.pickup_city, payload.pickup_sector, payload.pickup_subsector, payload.pickup_reference) or pickup_match.official_name
    dropoff_text = payload.dropoff_text or format_address_text(payload.dropoff_city, payload.dropoff_sector, payload.dropoff_subsector, payload.dropoff_reference) or dropoff_match.official_name
    hub_suggested = (dropoff_structured or {}).get('hub_sugerido') or SETTINGS.default_hub_id
    structured_ok = 'OK' if quote.get('structured_ok') else ''
    risk_level = (dropoff_structured or {}).get('risk_level') or (pickup_structured or {}).get('risk_level') or 'BAJO'

    order = {
        'order_id': order_id,
        'tracking_code': order_id,
        'status': 'CREATED',
        'public_status': public_status_label('CREATED'),
        'public_status_code': public_status_short('CREATED'),
        'progress_pct': status_progress('CREATED'),
        'source': payload.source,
        'channel': 'WEBSITE' if payload.source == 'website' else 'API',
        'source_page': payload.source_page,
        'request_type': payload.request_type,
        'customer_name': payload.customer_name,
        'customer_phone': payload.customer_phone,
        'pickup_text': pickup_text,
        'dropoff_text': dropoff_text,
        'pickup_code': pickup_match.code,
        'dropoff_code': dropoff_match.code,
        'pickup_zone': quote['pickup_zone'],
        'dropoff_zone': quote['dropoff_zone'],
        'pickup_city': (pickup_structured or {}).get('city') or payload.pickup_city or payload.city or SETTINGS.default_city,
        'pickup_sector': (pickup_structured or {}).get('sector') or payload.pickup_sector,
        'pickup_subsector': (pickup_structured or {}).get('subsector') or payload.pickup_subsector,
        'pickup_reference': (pickup_structured or {}).get('reference') or payload.pickup_reference,
        'pickup_validation': (pickup_structured or {}).get('validation_status') or '',
        'dropoff_city': (dropoff_structured or {}).get('city') or payload.dropoff_city or payload.city or SETTINGS.default_city,
        'dropoff_sector': (dropoff_structured or {}).get('sector') or payload.dropoff_sector,
        'dropoff_subsector': (dropoff_structured or {}).get('subsector') or payload.dropoff_subsector,
        'dropoff_reference': (dropoff_structured or {}).get('reference') or payload.dropoff_reference,
        'dropoff_validation': (dropoff_structured or {}).get('validation_status') or '',
        'city': ((dropoff_structured or {}).get('city') or payload.city or pickup_match.city or SETTINGS.default_city).upper(),
        'tenant_id': payload.tenant_id or 'PARTICULAR',
        'cod_total': cod_total,
        'payment_status': 'COD_PENDING' if cod_total > 0 else 'UNPAID',
        'notes': payload.notes,
        'price': quote['price'],
        'tarifa_auto_RD$': quote['price'],
        'route_type': quote['route_type'],
        'fee_platform_pct': quote.get('fee_platform_pct'),
        'payout_courier': quote.get('payout_courier'),
        'tracking_url': _tracking_url(order_id),
        'created_at': now,
        'updated_at': now,
        'hub_suggested': hub_suggested,
        'location_id_hub': '',
        'package_id': package_id,
        'qr_package': f'PKG|{package_id}|PED|{order_id}',
        'structured_address_ok': structured_ok,
        'address_risk_level': risk_level,
    }
    apply_customer_snapshot(order)
    save_order(order)
    save_package_hub(
        {
            'package_id': package_id,
            'pedido_id': order_id,
            'tenant_id': order['tenant_id'],
            'hub_id': hub_suggested,
            'location_id': '',
            'estado': 'CREADO',
            'qr_value': order['qr_package'],
            'sello_seguridad': '',
            'fecha_ingreso': now,
            'fecha_ultimo_movimiento': now,
            'usuario_ultimo_movimiento': payload.customer_phone,
            'observacion': payload.notes,
        }
    )
    append_hub_movement(
        {
            'mov_id': new_movement_id(),
            'package_id': package_id,
            'accion': 'ORDER_CREATED',
            'hub_origen': '',
            'location_origen': '',
            'hub_destino': hub_suggested,
            'location_destino': '',
            'usuario': payload.customer_phone,
            'rol_usuario': 'API',
            'evidencia_url': '',
            'observacion': 'Paquete creado automáticamente con la orden.',
        }
    )
    append_event(order['order_id'], 'CREATED', actor_role='API', actor_phone=payload.customer_phone, metadata={'source': payload.source, 'source_page': payload.source_page, 'request_type': payload.request_type})
    order['proforma'] = ensure_order_invoice(order)
    if SETTINGS.auto_dispatch_on_create:
        order['dispatch'] = dispatch_order(order['order_id'])
    return order




@router.get('/orders/{order_id}/proforma')
def public_order_proforma(order_id: str) -> dict:
    order = get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail='Order not found')
    invoice = get_invoice_by_order(order_id) or ensure_order_invoice(order)
    return {'ok': True, 'proforma': invoice}


@router.get('/proformas/{invoice_id}')
def public_proforma(invoice_id: str) -> dict:
    invoice = get_invoice(invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail='Proforma not found')
    return {'ok': True, 'proforma': invoice}

@router.get('/intake/catalog')
def public_intake_catalog() -> dict:
    return intake_catalog_payload()


@router.get('/intake/status')
def public_intake_status() -> dict:
    return intake_status_payload()


@router.get('/intake/board')
def public_intake_board(limit: int = Query(20, ge=1, le=50), queue: str = Query(default=''), owner: str = Query(default=''), lead_status: str = Query(default=''), priority: str = Query(default=''), service: str = Query(default='')) -> dict:
    return lead_board_payload(limit=limit, queue=queue, owner=owner, lead_status=lead_status, priority=priority, service=service)


@router.get('/intake/audit')
def public_intake_audit(lead_id: str = Query(default=''), limit: int = Query(default=30, ge=1, le=100)) -> dict:
    return lead_audit_payload(lead_id=lead_id, limit=limit)


@router.get('/intake/checklist')
def public_intake_checklist() -> dict:
    return checklist_payload()


@router.get('/intake/playbooks')
def public_intake_playbooks() -> dict:
    return playbooks_payload()


@router.post('/intake/board/action')
def public_intake_board_action(payload: LeadBoardActionRequest) -> dict:
    return apply_lead_board_action(payload.lead_id, payload.action_code, payload.assignee, payload.note, payload.outcome, payload.next_step, payload.lead_status)


@router.post('/intake/request')
def create_intake_request(payload: IntakeRequest) -> dict:
    intake_payload = {
        **payload.payload,
        'campaign': payload.campaign,
        'city': payload.city,
        'customer_name': payload.customer_name,
        'customer_phone': payload.customer_phone,
        'source_page': payload.source_page,
    }
    decision = evaluate_intake(payload.kind, payload.desired_service, intake_payload, payload.source, payload.channel)
    row = save_lead(
        payload.kind,
        {
            'title': payload.title,
            'customer_name': payload.customer_name,
            'customer_phone': payload.customer_phone,
            'city': payload.city,
            'desired_service': payload.desired_service,
            'source': payload.source,
            'source_page': payload.source_page,
            'campaign': payload.campaign,
            'channel': payload.channel,
            'decision': decision,
            **payload.payload,
        },
    )
    return {'ok': True, 'lead': row, 'decision': decision}


@router.post('/leads')
def create_lead(payload: LeadRequest) -> dict:
    lead_payload = {
        **payload.payload,
        'campaign': payload.campaign,
        'source_page': payload.source_page,
    }
    decision = evaluate_intake(payload.kind, payload.desired_service, lead_payload, payload.source, payload.channel)
    row = save_lead(
        payload.kind,
        {
            'title': payload.title,
            'source': payload.source,
            'source_page': payload.source_page,
            'campaign': payload.campaign,
            'channel': payload.channel,
            'desired_service': payload.desired_service,
            'decision': decision,
            **payload.payload,
        },
    )
    return {'ok': True, 'lead': row, 'decision': decision}


@router.get('/transport/catalog')
def public_transport_catalog() -> dict:
    return transport_catalog()


@router.post('/transport/requests')
def create_transport_request(payload: TransportRequestCreate) -> dict:
    now = utc_now_iso()
    solicitud_id = new_order_id().replace('IP-', 'SOL-')
    row = {
        'solicitud_id': solicitud_id,
        'fecha': now,
        'cliente_nombre': payload.cliente_nombre,
        'telefono': payload.telefono,
        'origen_ciudad': payload.origen_ciudad,
        'origen_sector': payload.origen_sector,
        'origen_subsector': payload.origen_subsector,
        'destino_ciudad': payload.destino_ciudad,
        'destino_sector': payload.destino_sector,
        'destino_subsector': payload.destino_subsector,
        'tipo_servicio': payload.tipo_servicio,
        'tipo_carga': payload.tipo_carga,
        'peso_estimado_kg': payload.peso_estimado_kg,
        'volumen_estimado_m3': payload.volumen_estimado_m3,
        'tipo_camion_sugerido': payload.tipo_camion_sugerido,
        'ayudantes_requeridos': payload.ayudantes_requeridos,
        'piso_origen': payload.piso_origen,
        'piso_destino': payload.piso_destino,
        'horas_espera': payload.horas_espera,
        'descripcion': payload.descripcion,
        'estado_solicitud': 'NUEVA',
        'canal': payload.canal,
        'notas': payload.notas,
        'origen_direccion': payload.origen_direccion,
        'destino_direccion': payload.destino_direccion,
    }
    save_transport_request(row)
    save_lead('transport', {'title': 'Solicitud transporte', **row})
    return {'ok': True, 'solicitud': row}


@router.post('/transport/quote')
def public_transport_quote(payload: TransportQuoteCreate) -> dict:
    if payload.solicitud_id:
        quote = build_transport_quote_from_request(payload.solicitud_id, payload.model_dump(exclude_unset=True))
        solicitud = quote.pop('solicitud', None)
        cotizacion_id = new_order_id().replace('IP-', 'COT-')
        quote_row = {
            'cotizacion_id': cotizacion_id,
            'fecha': utc_now_iso(),
            'solicitud_id': payload.solicitud_id,
            **{k: v for k, v in quote.items() if k != 'tariff_row'},
            'observacion': payload.observacion,
        }
        save_cargo_quote(quote_row)
        return {'ok': bool(quote.get('ok')), 'quote': quote_row, 'solicitud': solicitud}
    quote = build_transport_quote(payload.model_dump(exclude_unset=True))
    return {'ok': bool(quote.get('ok')), 'quote': quote}


@router.post('/transport/orders')
def public_transport_order(payload: CargoOrderCreate) -> dict:
    existing_quote = None
    from app.storage.transport_ops_store import get_cargo_quote
    existing_quote = get_cargo_quote(payload.cotizacion_id)
    if not existing_quote:
        raise HTTPException(status_code=404, detail='Cotización de carga no encontrada')
    solicitud = get_transport_request(existing_quote.get('solicitud_id') or '') or {}
    orden_carga_id = new_order_id().replace('IP-', 'OCG-')
    row = {
        'orden_carga_id': orden_carga_id,
        'fecha': utc_now_iso(),
        'cotizacion_id': payload.cotizacion_id,
        'solicitud_id': existing_quote.get('solicitud_id') or solicitud.get('solicitud_id'),
        'cliente_nombre': payload.cliente_nombre or solicitud.get('cliente_nombre'),
        'telefono': payload.telefono or solicitud.get('telefono'),
        'tipo_servicio': existing_quote.get('tipo_servicio') or solicitud.get('tipo_servicio'),
        'tipo_camion': existing_quote.get('tipo_camion') or solicitud.get('tipo_camion_sugerido'),
        'transportista_carga_id': payload.transportista_carga_id,
        'camion_id': payload.camion_id,
        'origen_ciudad': existing_quote.get('origen_ciudad') or solicitud.get('origen_ciudad'),
        'destino_ciudad': existing_quote.get('destino_ciudad') or solicitud.get('destino_ciudad'),
        'direccion_origen': payload.direccion_origen or solicitud.get('origen_direccion'),
        'direccion_destino': payload.direccion_destino or solicitud.get('destino_direccion'),
        'ayudantes': existing_quote.get('ayudantes') or solicitud.get('ayudantes_requeridos') or 0,
        'total_pactado_RD$': existing_quote.get('total_estimado_RD$') or 0,
        'estado_orden_carga': 'PENDIENTE_COORDINACION',
        'fecha_programada': payload.fecha_programada,
        'observacion': payload.observacion,
    }
    save_cargo_order(row)
    return {'ok': True, 'orden_carga': row}


@router.get('/orders/{order_id}')
def read_order(order_id: str) -> dict:
    order = get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail='Order not found')
    events = list_events(order_id)
    return _normalize_tracking_payload(order, events)


@legacy_router.post('/request')
def legacy_request(payload: dict[str, Any] = Body(...)) -> dict:
    normalized_keys = {str(k).strip().lower(): v for k, v in payload.items()}
    has_order_fields = any(key in normalized_keys for key in ['recogida', 'pickup', 'pickup_text']) and any(key in normalized_keys for key in ['entrega', 'dropoff', 'dropoff_text'])
    if has_order_fields:
        cod_text = str(normalized_keys.get('cod') or '').strip().lower()
        cod_total = normalized_keys.get('monto cod') or normalized_keys.get('monto_cod') or normalized_keys.get('cod_total') or 0
        if cod_text in {'no', '0', 'false', ''}:
            cod_total = 0
        req = CreateOrderRequest(
            customer_name=str(normalized_keys.get('nombre') or normalized_keys.get('customer_name') or 'Cliente'),
            customer_phone=str(normalized_keys.get('telefono') or normalized_keys.get('customer_phone') or ''),
            pickup_text=str(normalized_keys.get('recogida') or normalized_keys.get('pickup') or normalized_keys.get('pickup_text') or ''),
            dropoff_text=str(normalized_keys.get('entrega') or normalized_keys.get('dropoff') or normalized_keys.get('dropoff_text') or ''),
            cod_total=float(cod_total or 0),
            notes=str(normalized_keys.get('observaciones') or normalized_keys.get('notes') or ''),
            source='website',
        )
        return create_order(req)

    row = save_lead('generic', payload)
    return {'ok': True, 'lead': row}



@router.get('/release/manifest')
def public_release_manifest(request: Request) -> dict:
    return _runtime_route_manifest(request)


@router.get('/release/diff')
def public_release_diff() -> dict:
    return release_diff_payload()


@router.get('/release/audit')
def public_release_audit(request: Request) -> dict:
    return release_audit_payload(route_manifest=_runtime_route_manifest(request))
