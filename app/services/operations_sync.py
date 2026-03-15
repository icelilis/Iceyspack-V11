from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock
from typing import Any

from openpyxl import load_workbook

from app.core.status_catalog import public_status_label, public_status_short, status_progress
from app.data.loaders import load_config
from app.integrations.google_sheets import (
    GoogleSheetsUnavailable,
    append_unique_rows as gs_append_unique_rows,
    upsert_rows_by_key as gs_upsert_rows_by_key,
    upsert_rows_by_signature as gs_upsert_rows_by_signature,
)
from app.settings import BASE_DIR, get_settings
from app.services.reputation_service import list_customer_profiles, list_driver_profiles
from app.services.invoice_service import list_invoices
from app.services.storage_billing_service import list_storage_billing, rebuild_storage_billing
from app.services.warehouse_service import compute_capacity_rows
from app.storage.mobile_store import list_delivery_evidence, list_driver_incidents, list_push_devices, list_users, read_jsonl as mobile_read_jsonl
from app.storage.repository import read_json
from app.utils.runtime_logging import log_runtime_error, log_runtime_event

SETTINGS = get_settings()
_SYNC_LOCK = RLock()


def _read_json(path: Path, default: Any):
    return read_json(path, default=default)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def autosync_enabled() -> bool:
    raw = os.getenv('OPERATIONS_AUTOSYNC_ENABLED', 'true').strip().lower()
    return raw in {'1', 'true', 'yes', 'si', 'sí', 'on'}


def resolve_operations_workbook_path() -> Path | None:
    override = os.getenv('OPERATIONS_WORKBOOK_PATH', '').strip()
    if override:
        path = Path(override)
        if not path.is_absolute():
            path = BASE_DIR / path
        return path

    config = load_config() or {}
    workbook_name = str(config.get('operations', {}).get('workbook_name') or '').strip()
    workbooks_dir = BASE_DIR / 'workbooks'
    if workbook_name:
        candidate = workbooks_dir / workbook_name
        if candidate.exists():
            return candidate
    preferred = workbooks_dir / 'IceysPack_Operaciones_Santiago_PRO.xlsx'
    if preferred.exists():
        return preferred
    matches = sorted(workbooks_dir.glob('*Operaciones*.xlsx'))
    return matches[0] if matches else None


def _sheet_headers(ws) -> dict[str, int]:
    return {str(cell.value).strip(): idx for idx, cell in enumerate(ws[1], start=1) if cell.value}


def _json_text(value: Any) -> str:
    if value in (None, '', {}):
        return ''
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return str(value)


def _orders_rows() -> list[dict[str, Any]]:
    orders = _read_json(SETTINGS.orders_dir / 'orders.json', []) or []
    out: list[dict[str, Any]] = []
    for order in orders:
        price = float(order.get('price') or 0)
        payout = float(order.get('payout_courier') or 0)
        fee_pct = float(order.get('fee_platform_pct') or 0)
        platform_amount = order.get('platform_amount')
        if platform_amount in (None, ''):
            platform_amount = round(price - payout, 2)
        out.append(
            {
                'pedido_id': order.get('order_id'),
                'fecha_hora': order.get('created_at') or order.get('updated_at'),
                'tenant_id': order.get('tenant_id'),
                'cliente_nombre': order.get('customer_name'),
                'cliente_whatsapp': order.get('customer_phone'),
                'recogida': order.get('pickup_text'),
                'entrega': order.get('dropoff_text'),
                'zona_origen': order.get('pickup_zone'),
                'zona_destino': order.get('dropoff_zone'),
                'precio_base_RD$': order.get('base_price') or price,
                'ajuste_RD$': order.get('price_adjustment') or 0,
                'precio_total_RD$': price,
                'porcentaje_comision': fee_pct,
                'monto_iceys_pack_RD$': platform_amount,
                'monto_repartidor_RD$': payout,
                'cod_total_RD$': order.get('cod_total') or 0,
                'metodo_pago': order.get('payment_method') or ('PAGO CONTRA ENTREGA' if float(order.get('cod_total') or 0) > 0 else 'POR DEFINIR'),
                'transportista_id': order.get('transportista_id'),
                'mensajero_asignado': order.get('courier_id') or order.get('courier_name') or order.get('assigned_courier'),
                'estado': order.get('status'),
                'tracking_id': order.get('tracking_code') or order.get('order_id'),
                'prueba_entrega_url': order.get('proof_url') or order.get('proof_of_delivery_url'),
                'observaciones': order.get('notes'),
                'v2__order_id': order.get('order_id'),
                'v2__tracking_code': order.get('tracking_code') or order.get('order_id'),
                'v2__tracking_url': order.get('tracking_url'),
                'v2__created_at': order.get('created_at') or order.get('updated_at'),
                'v2__customer_name': order.get('customer_name'),
                'v2__customer_phone': order.get('customer_phone'),
                'v2__pickup_text': order.get('pickup_text'),
                'v2__dropoff_text': order.get('dropoff_text'),
                'v2__pickup_zone': order.get('pickup_zone'),
                'v2__dropoff_zone': order.get('dropoff_zone'),
                'v2__cod_total': order.get('cod_total') or 0,
                'v2__notes': order.get('notes'),
                'v2__quote_price': price,
                'v2__route_type': order.get('route_type'),
                'v2__assigned_transport': order.get('transportista_name') or order.get('transportista_id'),
                'v2__assigned_courier': order.get('courier_name') or order.get('assigned_courier'),
                'v2__status': order.get('status'),
                'v2__public_status': order.get('public_status') or public_status_label(order.get('status')),
                'v2__progress_pct': order.get('progress_pct') or status_progress(order.get('status')),
                'v2__courier_level': order.get('courier_level'),
                'v2__courier_rating': order.get('courier_rating'),
                'v2__courier_trust_score': order.get('courier_trust_score'),
                'v2__customer_tier': order.get('customer_tier'),
                'v2__customer_rating': order.get('customer_rating'),
                'v2__customer_trust_score': order.get('customer_trust_score'),
                'v2__source_channel': order.get('channel') or order.get('source'),
                'v2__source_page': order.get('source_page'),
                'v2__request_type': order.get('request_type'),
                'v2__tenant': order.get('tenant_id'),
                'ciudad_origen': order.get('pickup_city'),
                'sector_origen': order.get('pickup_sector'),
                'subsector_origen': order.get('pickup_subsector'),
                'codigo_origen': order.get('pickup_code'),
                'referencia_origen': order.get('pickup_reference'),
                'ciudad_destino': order.get('dropoff_city'),
                'sector_destino': order.get('dropoff_sector'),
                'subsector_destino': order.get('dropoff_subsector'),
                'codigo_destino': order.get('dropoff_code'),
                'referencia_destino': order.get('dropoff_reference'),
                'validacion_origen': order.get('pickup_validation'),
                'validacion_destino': order.get('dropoff_validation'),
                'hub_sugerido': order.get('hub_suggested'),
                'package_id': order.get('package_id'),
                'location_id_hub': order.get('location_id_hub'),
                'qr_package': order.get('qr_package'),
                'direccion_estructurada_ok': order.get('structured_address_ok'),
                'tarifa_auto_RD$': order.get('tarifa_auto_RD$') or price,
                'riesgo_direccion': order.get('address_risk_level'),
            }
        )
    return out


def _events_rows() -> list[dict[str, Any]]:
    events = _read_jsonl(SETTINGS.events_dir / 'events.jsonl')
    out: list[dict[str, Any]] = []
    for row in events:
        metadata = row.get('metadata') or {}
        out.append(
            {
                'timestamp': row.get('timestamp'),
                'pedido_id': row.get('order_id'),
                'event': row.get('event'),
                'actor_role': row.get('actor_role'),
                'actor_id': row.get('actor_phone'),
                'canal': metadata.get('channel') or metadata.get('source') or '',
                'meta_json': _json_text(metadata),
                'v2__order_id': row.get('order_id'),
                'v2__timestamp': row.get('timestamp'),
                'v2__event_type': row.get('event'),
                'v2__description': metadata.get('description') or '',
                'v2__actor': row.get('actor_role'),
                'v2__payload_json': _json_text(metadata),
            }
        )
    return out


def _invoice_rows() -> list[dict[str, Any]]:
    rows = list_invoices() or []
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                'factura_id': row.get('factura_id') or row.get('invoice_id'),
                'pedido_id': row.get('pedido_id') or row.get('order_id'),
                'tenant_id': row.get('tenant_id'),
                'cliente_nombre': row.get('cliente_nombre'),
                'rnc_cliente': row.get('rnc_cliente'),
                'ncf': row.get('ncf'),
                'subtotal_RD$': row.get('subtotal_RD$') or row.get('subtotal') or 0,
                'itbis_RD$': row.get('itbis_RD$') or row.get('itbis') or 0,
                'total_RD$': row.get('total_RD$') or row.get('total') or 0,
                'fecha': row.get('fecha') or row.get('created_at'),
                'pdf_url': row.get('pdf_url'),
                'estado': row.get('estado') or row.get('status'),
                'v2__invoice_id': row.get('v2__invoice_id') or row.get('invoice_id') or row.get('factura_id'),
                'v2__order_id': row.get('v2__order_id') or row.get('order_id') or row.get('pedido_id'),
                'v2__created_at': row.get('v2__created_at') or row.get('created_at') or row.get('fecha'),
                'v2__amount': row.get('v2__amount') or row.get('total_RD$') or row.get('total') or 0,
                'v2__status': row.get('v2__status') or row.get('status') or row.get('estado'),
                'v2__notes': row.get('v2__notes') or row.get('notes') or '',
            }
        )
    return out


def _lead_value(payload: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = payload.get(key)
        if value not in (None, ''):
            return str(value)
    return ''


def _leads_rows() -> list[dict[str, Any]]:
    rows = _read_jsonl(SETTINGS.leads_dir / 'leads.jsonl')
    out: list[dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        payload = row.get('payload') or {}
        out.append(
            {
                'lead_id': payload.get('lead_id') or f'LEAD-{idx:05d}',
                'created_at': row.get('timestamp'),
                'kind': row.get('kind'),
                'name': _lead_value(payload, 'name', 'nombre', 'contact_name'),
                'phone': _lead_value(payload, 'phone', 'telefono', 'whatsapp', 'customer_phone'),
                'city': _lead_value(payload, 'city', 'ciudad'),
                'business_name': _lead_value(payload, 'business_name', 'empresa', 'company'),
                'vehicle': _lead_value(payload, 'vehicle', 'vehiculo'),
                'zones': _lead_value(payload, 'zones', 'zonas', 'coverage'),
                'message': _lead_value(payload, 'message', 'mensaje', 'notes', 'title'),
                'source': _lead_value(payload, 'source', 'canal') or 'web',
                'payload_json': _json_text(payload),
                'status': _lead_value(payload, 'status') or 'NEW',
                'assigned_to': _lead_value(payload, 'assigned_to', 'asignado_a'),
                'notes': _lead_value(payload, 'notes', 'observaciones'),
            }
        )
    return out


def _sessions_rows() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not SETTINGS.sessions_dir.exists():
        return out
    for path in sorted(SETTINGS.sessions_dir.glob('*.json')):
        session = _read_json(path, {}) or {}
        out.append(
            {
                'phone': path.stem,
                'state': session.get('stage') or session.get('state'),
                'pick_text': session.get('pickup_text') or session.get('pick_text'),
                'drop_text': session.get('dropoff_text') or session.get('drop_text'),
                'pick_codigo': session.get('pickup_code') or session.get('pick_codigo'),
                'drop_codigo': session.get('dropoff_code') or session.get('drop_codigo'),
                'pick_zona': session.get('pickup_zone') or session.get('pick_zona'),
                'drop_zona': session.get('dropoff_zone') or session.get('drop_zona'),
                'price_RD$': session.get('price'),
                'cod_total_RD$': session.get('cod_total') or 0,
                'last_order_id': session.get('last_order_id'),
                'updated_at': session.get('updated_at'),
                'assigned_transportista': session.get('assigned_transportista') or session.get('transportista_id'),
                'notas': session.get('notes') or session.get('notas'),
                'v2__session_id': path.stem,
                'v2__channel': session.get('channel'),
                'v2__user_id': session.get('user_id') or path.stem,
                'v2__state': session.get('stage') or session.get('state'),
                'v2__last_update': session.get('updated_at'),
                'v2__payload_json': _json_text(session),
            }
        )
    return out


def _chat_rows() -> list[dict[str, Any]]:
    rows = _read_jsonl(SETTINGS.logs_dir / 'chat_log.jsonl')
    if rows:
        out: list[dict[str, Any]] = []
        for idx, row in enumerate(rows, start=1):
            out.append(
                {
                    'timestamp': row.get('timestamp'),
                    'phone': row.get('phone'),
                    'role': row.get('role'),
                    'message': row.get('message'),
                    'attachment_url': row.get('attachment_url'),
                    'order_id': row.get('order_id'),
                    'meta_json': _json_text(row.get('metadata') or {}),
                    'v2__chat_id': row.get('chat_id') or f'CHAT-{idx:06d}',
                    'v2__timestamp': row.get('timestamp'),
                    'v2__channel': row.get('channel'),
                    'v2__user_id': row.get('phone'),
                    'v2__role': row.get('role'),
                    'v2__message': row.get('message'),
                    'v2__payload_json': _json_text(row),
                }
            )
        return out

    out = []
    outbound = _read_jsonl(SETTINGS.logs_dir / 'outbound_messages.jsonl')
    for idx, row in enumerate(outbound, start=1):
        out.append(
            {
                'timestamp': row.get('timestamp'),
                'phone': row.get('to'),
                'role': 'assistant',
                'message': row.get('body'),
                'attachment_url': '',
                'order_id': (row.get('metadata') or {}).get('order_id'),
                'meta_json': _json_text(row.get('metadata') or {}),
                'v2__chat_id': f'OUT-{idx:06d}',
                'v2__timestamp': row.get('timestamp'),
                'v2__channel': row.get('channel'),
                'v2__user_id': row.get('to'),
                'v2__role': 'assistant',
                'v2__message': row.get('body'),
                'v2__payload_json': _json_text(row),
            }
        )
    return out


def _tracking_rows() -> list[dict[str, Any]]:
    orders = _orders_rows()
    events = _events_rows()
    latest_by_order: dict[str, str] = {}
    for event in events:
        oid = str(event.get('pedido_id') or '').strip()
        ts = str(event.get('timestamp') or '').strip()
        if oid and ts and ts >= latest_by_order.get(oid, ''):
            latest_by_order[oid] = ts
    out: list[dict[str, Any]] = []
    for order in orders:
        order_id = str(order.get('pedido_id') or '').strip()
        if not order_id:
            continue
        raw_status = order.get('v2__status') or order.get('estado')
        out.append(
            {
                'tracking_code': order.get('v2__tracking_code') or order_id,
                'order_id': order_id,
                'tracking_url': order.get('v2__tracking_url') or '',
                'public_status': order.get('v2__public_status') or public_status_label(raw_status),
                'public_status_code': public_status_short(raw_status),
                'progress_pct': order.get('v2__progress_pct') or status_progress(raw_status),
                'eta': '',
                'last_update': latest_by_order.get(order_id) or order.get('fecha_hora') or '',
            }
        )
    return out




def _driver_reputation_rows() -> list[dict[str, Any]]:
    rows = []
    for row in list_driver_profiles():
        rows.append(
            {
                'courier_id': row.get('courier_id'),
                'name': row.get('name'),
                'phone': row.get('phone'),
                'zone': row.get('zone'),
                'active': row.get('active'),
                'level': row.get('level'),
                'fee_pct': row.get('fee_pct'),
                'rating': row.get('rating'),
                'trust_score': row.get('trust_score'),
                'orders_total': row.get('orders_total'),
                'completed_orders': row.get('completed_orders'),
                'cancelled_orders': row.get('cancelled_orders'),
                'acceptance_rate': row.get('acceptance_rate'),
                'on_time_rate': row.get('on_time_rate'),
                'cancel_rate': row.get('cancel_rate'),
                'avg_delivery_minutes': row.get('avg_delivery_minutes'),
            }
        )
    return rows


def _customer_reputation_rows() -> list[dict[str, Any]]:
    rows = []
    for row in list_customer_profiles():
        rows.append(
            {
                'customer_phone': row.get('customer_phone'),
                'customer_name': row.get('customer_name'),
                'tier': row.get('tier'),
                'rating': row.get('rating'),
                'trust_score': row.get('trust_score'),
                'orders_total': row.get('orders_total'),
                'completed_orders': row.get('completed_orders'),
                'cancelled_orders': row.get('cancelled_orders'),
                'cancel_rate': row.get('cancel_rate'),
                'total_spend': row.get('total_spend'),
                'flags': ', '.join(row.get('flags') or []),
                'last_order_id': row.get('last_order_id'),
            }
        )
    return rows


def _sync_sheet_reputation_drivers(wb) -> None:
    if 'REPUTACION_REPARTIDORES' not in wb.sheetnames:
        return
    ws = wb['REPUTACION_REPARTIDORES']
    rows = _driver_reputation_rows()
    _upsert_rows(ws, rows, 'courier_id', 'courier_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_reputation_customers(wb) -> None:
    if 'REPUTACION_CLIENTES' not in wb.sheetnames:
        return
    ws = wb['REPUTACION_CLIENTES']
    rows = _customer_reputation_rows()
    _upsert_rows(ws, rows, 'customer_phone', 'customer_phone', [(k, k) for k in rows[0].keys()] if rows else [])

def _packages_hub_rows() -> list[dict[str, Any]]:
    rows = _read_json(SETTINGS.packages_hub_path, []) or []
    return [
        {
            'package_id': row.get('package_id'),
            'pedido_id': row.get('pedido_id') or row.get('order_id'),
            'tenant_id': row.get('tenant_id'),
            'hub_id': row.get('hub_id'),
            'location_id': row.get('location_id'),
            'estado': row.get('estado'),
            'qr_value': row.get('qr_value'),
            'sello_seguridad': row.get('sello_seguridad'),
            'fecha_ingreso': row.get('fecha_ingreso'),
            'fecha_ultimo_movimiento': row.get('fecha_ultimo_movimiento'),
            'usuario_ultimo_movimiento': row.get('usuario_ultimo_movimiento'),
            'observacion': row.get('observacion'),
        }
        for row in rows
    ]


def _hub_movements_rows() -> list[dict[str, Any]]:
    rows = _read_jsonl(SETTINGS.hub_movements_path)
    return [
        {
            'mov_id': row.get('mov_id'),
            'timestamp': row.get('timestamp'),
            'package_id': row.get('package_id'),
            'accion': row.get('accion'),
            'hub_origen': row.get('hub_origen'),
            'location_origen': row.get('location_origen'),
            'hub_destino': row.get('hub_destino'),
            'location_destino': row.get('location_destino'),
            'usuario': row.get('usuario'),
            'rol_usuario': row.get('rol_usuario'),
            'evidencia_url': row.get('evidencia_url'),
            'observacion': row.get('observacion'),
        }
        for row in rows
    ]


def _inventory_storage_rows() -> list[dict[str, Any]]:
    rows = _read_json(SETTINGS.storage_inventory_path, []) or []
    return [
        {
            'fecha_snapshot': row.get('fecha_snapshot'),
            'cliente_id': row.get('cliente_id'),
            'sku': row.get('sku'),
            'hub_id': row.get('hub_id'),
            'location_id': row.get('location_id'),
            'zona': row.get('zona'),
            'cantidad_en_stock': row.get('cantidad_en_stock'),
            'volumen_unitario_m3': row.get('volumen_unitario_m3'),
            'volumen_total_m3': row.get('volumen_total_m3'),
            'modelo_cobro': row.get('modelo_cobro'),
            'racks_contratados': row.get('racks_contratados'),
            'estado_stock': row.get('estado_stock'),
            'observacion': row.get('observacion'),
        }
        for row in rows
    ]


def _storage_movements_rows() -> list[dict[str, Any]]:
    rows = _read_jsonl(SETTINGS.storage_movements_path)
    return [
        {
            'mov_id': row.get('mov_id'),
            'fecha': row.get('fecha'),
            'tipo_movimiento': row.get('tipo_movimiento'),
            'cliente_id': row.get('cliente_id'),
            'sku': row.get('sku'),
            'hub_id': row.get('hub_id'),
            'location_id_origen': row.get('location_id_origen'),
            'location_id_destino': row.get('location_id_destino'),
            'cantidad': row.get('cantidad'),
            'package_id': row.get('package_id'),
            'referencia': row.get('referencia'),
            'usuario': row.get('usuario'),
            'evidencia_url': row.get('evidencia_url'),
            'observacion': row.get('observacion'),
            'periodo_yyyy_mm': row.get('periodo_yyyy_mm'),
        }
        for row in rows
    ]


def _billing_storage_rows() -> list[dict[str, Any]]:
    rows = list_storage_billing() or []
    if not rows:
        rows = rebuild_storage_billing(period=None, persist=True)
    return [
        {
            'billing_id': row.get('billing_id'),
            'periodo': row.get('periodo'),
            'cliente_id': row.get('cliente_id'),
            'modelo_cobro': row.get('modelo_cobro'),
            'volumen_facturable_m3': row.get('volumen_facturable_m3'),
            'racks_contratados': row.get('racks_contratados'),
            'recepciones_mes': row.get('recepciones_mes'),
            'items_pickeados_mes': row.get('items_pickeados_mes'),
            'monto_storage_base_RD$': row.get('monto_storage_base_RD$'),
            'monto_storage_exceso_RD$': row.get('monto_storage_exceso_RD$'),
            'monto_servicios_RD$': row.get('monto_servicios_RD$'),
            'total_factura_RD$': row.get('total_factura_RD$'),
            'estado_facturacion': row.get('estado_facturacion'),
            'notas': row.get('notas'),
        }
        for row in rows
    ]


def _capacity_hub_rows() -> list[dict[str, Any]]:
    return compute_capacity_rows()

def _transport_requests_rows() -> list[dict[str, Any]]:
    rows = _read_json(SETTINGS.transport_requests_path, []) or []
    return [
        {
            'solicitud_id': row.get('solicitud_id'),
            'fecha': row.get('fecha'),
            'cliente_nombre': row.get('cliente_nombre'),
            'telefono': row.get('telefono'),
            'origen_ciudad': row.get('origen_ciudad'),
            'origen_sector': row.get('origen_sector'),
            'origen_subsector': row.get('origen_subsector'),
            'destino_ciudad': row.get('destino_ciudad'),
            'destino_sector': row.get('destino_sector'),
            'destino_subsector': row.get('destino_subsector'),
            'tipo_servicio': row.get('tipo_servicio'),
            'tipo_carga': row.get('tipo_carga'),
            'peso_estimado_kg': row.get('peso_estimado_kg'),
            'volumen_estimado_m3': row.get('volumen_estimado_m3'),
            'tipo_camion_sugerido': row.get('tipo_camion_sugerido'),
            'ayudantes_requeridos': row.get('ayudantes_requeridos'),
            'piso_origen': row.get('piso_origen'),
            'piso_destino': row.get('piso_destino'),
            'horas_espera': row.get('horas_espera'),
            'origen_direccion': row.get('origen_direccion'),
            'destino_direccion': row.get('destino_direccion'),
            'descripcion': row.get('descripcion'),
            'estado_solicitud': row.get('estado_solicitud'),
            'canal': row.get('canal'),
            'notas': row.get('notas'),
        }
        for row in rows
    ]


def _cargo_quotes_rows() -> list[dict[str, Any]]:
    rows = _read_json(SETTINGS.cargo_quotes_path, []) or []
    headers = ['cotizacion_id','fecha','solicitud_id','tarifa_id','tipo_servicio','tipo_camion','origen_ciudad','destino_ciudad','km_estimados','ayudantes','base_RD$','tarifa_km_RD$','subtotal_km_RD$','piso_origen','piso_destino','fee_pisos_RD$','horas_espera','fee_espera_RD$','fee_ayudantes_RD$','minimo_RD$','total_estimado_RD$','estado_cotizacion','observacion']
    out=[]
    for row in rows:
        out.append({h: row.get(h) for h in headers})
    return out


def _cargo_orders_rows() -> list[dict[str, Any]]:
    rows = _read_json(SETTINGS.cargo_orders_path, []) or []
    headers = ['orden_carga_id','fecha','cotizacion_id','solicitud_id','cliente_nombre','telefono','tipo_servicio','tipo_camion','transportista_carga_id','camion_id','origen_ciudad','destino_ciudad','direccion_origen','direccion_destino','ayudantes','total_pactado_RD$','estado_orden_carga','fecha_programada','observacion']
    out=[]
    for row in rows:
        out.append({h: row.get(h) for h in headers})
    return out


def _cargo_movements_rows() -> list[dict[str, Any]]:
    rows = _read_jsonl(SETTINGS.cargo_movements_path)
    headers = ['mov_carga_id','fecha_hora','orden_carga_id','estado_anterior','estado_nuevo','transportista_carga_id','camion_id','usuario','evidencia_url','observacion']
    out=[]
    for row in rows:
        out.append({h: row.get(h) for h in headers})
    return out




def _existing_row_map(ws, key_header: str) -> dict[str, int]:
    headers = _sheet_headers(ws)
    key_col = headers.get(key_header)
    if not key_col:
        return {}
    out: dict[str, int] = {}
    for row_idx in range(2, ws.max_row + 1):
        value = ws.cell(row=row_idx, column=key_col).value
        key = str(value).strip() if value not in (None, '') else ''
        if key:
            out[key] = row_idx
    return out


def _first_available_row(ws, key_header: str) -> int:
    headers = _sheet_headers(ws)
    key_col = headers.get(key_header)
    if not key_col:
        return ws.max_row + 1 if ws.max_row >= 1 else 2
    for row_idx in range(2, ws.max_row + 1):
        value = ws.cell(row=row_idx, column=key_col).value
        if value in (None, ''):
            return row_idx
    return ws.max_row + 1 if ws.max_row >= 1 else 2


def _upsert_rows(ws, rows: list[dict[str, Any]], key_header: str, key_field: str, mapping: list[tuple[str, str]]) -> int:
    headers = _sheet_headers(ws)
    existing = _existing_row_map(ws, key_header)
    written = 0
    for row in rows:
        key = str(row.get(key_field) or '').strip()
        if not key:
            continue
        row_idx = existing.get(key)
        if row_idx is None:
            row_idx = _first_available_row(ws, key_header)
            existing[key] = row_idx
        for field, header in mapping:
            col = headers.get(header)
            if not col:
                continue
            if field in row:
                ws.cell(row=row_idx, column=col).value = row.get(field)
        written += 1
    return written


def _upsert_rows_by_signature(ws, rows: list[dict[str, Any]], signature_headers: list[str], signature_fields: list[str], mapping: list[tuple[str, str]]) -> int:
    headers = _sheet_headers(ws)
    header_cols = [headers.get(h) for h in signature_headers]
    if not all(header_cols):
        return 0
    existing: dict[tuple[str, ...], int] = {}
    for row_idx in range(2, ws.max_row + 1):
        sig = tuple(str(ws.cell(row=row_idx, column=col).value or '').strip() for col in header_cols if col)
        if any(sig):
            existing[sig] = row_idx
    written = 0
    for row in rows:
        sig = tuple(str(row.get(field) or '').strip() for field in signature_fields)
        if not any(sig):
            continue
        row_idx = existing.get(sig)
        if row_idx is None:
            row_idx = _first_available_row(ws, signature_headers[0])
            existing[sig] = row_idx
        for field, header in mapping:
            col = headers.get(header)
            if not col:
                continue
            if field in row:
                ws.cell(row=row_idx, column=col).value = row.get(field)
        written += 1
    return written


def _append_unique_rows(ws, rows: list[dict[str, Any]], signature_headers: list[str], mapping: list[tuple[str, str]], signature_fields: list[str] | None = None) -> int:
    headers = _sheet_headers(ws)
    existing: set[tuple[str, ...]] = set()
    header_cols = [headers.get(h) for h in signature_headers]
    if all(header_cols):
        for row_idx in range(2, ws.max_row + 1):
            sig = tuple(str(ws.cell(row=row_idx, column=col).value or '').strip() for col in header_cols if col)
            if any(sig):
                existing.add(sig)
    fields = signature_fields or signature_headers
    written = 0
    next_row = _first_available_row(ws, signature_headers[0])
    for row in rows:
        sig = tuple(str(row.get(field) or '').strip() for field in fields)
        if not any(sig) or sig in existing:
            continue
        row_idx = next_row
        next_row += 1
        for field, header in mapping:
            col = headers.get(header)
            if not col:
                continue
            if field in row:
                ws.cell(row=row_idx, column=col).value = row.get(field)
        existing.add(sig)
        written += 1
    return written




def _app_users_rows() -> list[dict[str, Any]]:
    rows = []
    for row in list_users():
        rows.append({
            'user_id': row.get('user_id'),
            'role': row.get('role'),
            'identifier': row.get('identifier'),
            'display_name': row.get('display_name'),
            'phone': row.get('phone'),
            'email': row.get('email'),
            'courier_id': row.get('courier_id'),
            'availability': row.get('availability'),
            'created_at': row.get('created_at'),
            'updated_at': row.get('updated_at'),
        })
    return rows


def _push_devices_rows() -> list[dict[str, Any]]:
    return [
        {
            'device_id': row.get('device_id'),
            'user_id': row.get('user_id'),
            'role': row.get('role'),
            'platform': row.get('platform'),
            'push_token': row.get('push_token'),
            'created_at': row.get('created_at'),
            'updated_at': row.get('updated_at'),
        }
        for row in list_push_devices()
    ]


def _driver_locations_rows() -> list[dict[str, Any]]:
    rows = []
    for row in mobile_read_jsonl(SETTINGS.mobile_dir / 'driver_locations.jsonl'):
        rows.append({
            'timestamp': row.get('timestamp'),
            'order_id': row.get('order_id'),
            'driver_user_id': row.get('driver_user_id'),
            'courier_id': row.get('courier_id'),
            'latitude': row.get('latitude'),
            'longitude': row.get('longitude'),
            'heading': row.get('heading'),
            'accuracy': row.get('accuracy'),
        })
    return rows


def _delivery_evidence_rows() -> list[dict[str, Any]]:
    rows = []
    for row in list_delivery_evidence():
        rows.append({
            'evidence_id': row.get('evidence_id'),
            'timestamp': row.get('timestamp'),
            'order_id': row.get('order_id'),
            'driver_user_id': row.get('driver_user_id'),
            'image_url': row.get('image_url'),
            'signature_name': row.get('signature_name'),
            'note': row.get('note'),
        })
    return rows


def _operational_incidents_rows() -> list[dict[str, Any]]:
    rows = []
    for row in list_driver_incidents():
        rows.append({
            'incident_id': row.get('incident_id'),
            'timestamp': row.get('timestamp'),
            'order_id': row.get('order_id'),
            'driver_user_id': row.get('driver_user_id'),
            'kind': row.get('kind'),
            'note': row.get('note'),
        })
    return rows


def _admin_audit_rows() -> list[dict[str, Any]]:
    return _read_jsonl(SETTINGS.logs_dir / 'admin_audit.jsonl')


def _system_events_rows() -> list[dict[str, Any]]:
    return _read_jsonl(SETTINGS.logs_dir / 'system_events.jsonl')


def _system_errors_rows() -> list[dict[str, Any]]:
    return _read_jsonl(SETTINGS.logs_dir / 'errors.jsonl')


def _assignments_rows() -> list[dict[str, Any]]:
    rows = []
    for order in _read_json(SETTINGS.orders_dir / 'orders.json', []) or []:
        if not (order.get('courier_id') or order.get('courier_phone')):
            continue
        rows.append({
            'assignment_id': order.get('order_id'),
            'order_id': order.get('order_id'),
            'courier_id': order.get('courier_id'),
            'courier_phone': order.get('courier_phone'),
            'courier_name': order.get('courier_name'),
            'status': order.get('status'),
            'pickup': order.get('pickup_text'),
            'dropoff': order.get('dropoff_text'),
            'updated_at': order.get('updated_at'),
        })
    return rows

def _has_runtime_activity() -> bool:
    candidates = [
        SETTINGS.orders_dir / 'orders.json',
        SETTINGS.events_dir / 'events.jsonl',
        SETTINGS.leads_dir / 'leads.jsonl',
        SETTINGS.logs_dir / 'chat_log.jsonl',
        SETTINGS.logs_dir / 'outbound_messages.jsonl',
        SETTINGS.packages_hub_path,
        SETTINGS.hub_movements_path,
        SETTINGS.storage_inventory_path,
        SETTINGS.storage_movements_path,
        SETTINGS.transport_requests_path,
        SETTINGS.invoices_path,
        SETTINGS.cargo_quotes_path,
        SETTINGS.cargo_orders_path,
        SETTINGS.cargo_movements_path,
        SETTINGS.mobile_dir / 'users_app.json',
        SETTINGS.mobile_dir / 'push_devices.json',
        SETTINGS.mobile_dir / 'driver_locations.jsonl',
        SETTINGS.logs_dir / 'admin_audit.jsonl',
        SETTINGS.logs_dir / 'system_events.jsonl',
        SETTINGS.logs_dir / 'errors.jsonl',
    ]
    for path in candidates:
        if path.exists() and path.stat().st_size > 5:
            return True
    if SETTINGS.sessions_dir.exists() and any(SETTINGS.sessions_dir.glob('*.json')):
        return True
    return False


def _sync_sheet_orders(wb) -> None:
    if 'ORDENES' not in wb.sheetnames:
        return
    ws = wb['ORDENES']
    rows = _orders_rows()
    _upsert_rows(ws, rows, 'pedido_id', 'pedido_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_events(wb) -> None:
    if 'EVENTOS' not in wb.sheetnames:
        return
    ws = wb['EVENTOS']
    rows = _events_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['timestamp', 'pedido_id', 'event'], mapping, signature_fields=['timestamp', 'pedido_id', 'event'])


def _sync_sheet_leads(wb) -> None:
    if 'LEADS' not in wb.sheetnames:
        return
    ws = wb['LEADS']
    rows = _leads_rows()
    _upsert_rows(ws, rows, 'lead_id', 'lead_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_sessions(wb) -> None:
    if 'SESSIONS' not in wb.sheetnames:
        return
    ws = wb['SESSIONS']
    rows = _sessions_rows()
    _upsert_rows(ws, rows, 'phone', 'phone', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_chat_log(wb) -> None:
    if 'CHAT_LOG' not in wb.sheetnames:
        return
    ws = wb['CHAT_LOG']
    rows = _chat_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['timestamp', 'phone', 'role', 'message'], mapping, signature_fields=['timestamp', 'phone', 'role', 'message'])


def _sync_sheet_invoices(wb) -> None:
    if 'FACTURAS' not in wb.sheetnames:
        return
    ws = wb['FACTURAS']
    rows = _invoice_rows()
    _upsert_rows(ws, rows, 'factura_id', 'factura_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_tracking(wb) -> None:
    if 'TRACKING_PUBLIC' not in wb.sheetnames:
        return
    ws = wb['TRACKING_PUBLIC']
    rows = _tracking_rows()
    _upsert_rows(ws, rows, 'order_id', 'order_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_packages_hub(wb) -> None:
    if 'PAQUETES_HUB' not in wb.sheetnames:
        return
    ws = wb['PAQUETES_HUB']
    rows = _packages_hub_rows()
    _upsert_rows(ws, rows, 'package_id', 'package_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_movements_hub(wb) -> None:
    if 'MOVIMIENTOS_HUB' not in wb.sheetnames:
        return
    ws = wb['MOVIMIENTOS_HUB']
    rows = _hub_movements_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['mov_id'], mapping, signature_fields=['mov_id'])


def _sync_sheet_inventory_storage(wb) -> None:
    if 'INVENTARIO_STORAGE' not in wb.sheetnames:
        return
    ws = wb['INVENTARIO_STORAGE']
    rows = _inventory_storage_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _upsert_rows_by_signature(ws, rows, ['cliente_id', 'sku', 'hub_id', 'location_id'], ['cliente_id', 'sku', 'hub_id', 'location_id'], mapping)


def _sync_sheet_storage_movements(wb) -> None:
    if 'MOVIMIENTOS_INVENTARIO' not in wb.sheetnames:
        return
    ws = wb['MOVIMIENTOS_INVENTARIO']
    rows = _storage_movements_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['mov_id'], mapping, signature_fields=['mov_id'])


def _sync_sheet_billing_storage(wb) -> None:
    if 'BILLING_STORAGE' not in wb.sheetnames:
        return
    ws = wb['BILLING_STORAGE']
    rows = _billing_storage_rows()
    _upsert_rows(ws, rows, 'billing_id', 'billing_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_capacity_hub(wb) -> None:
    if 'CAPACIDAD_HUB' not in wb.sheetnames:
        return
    ws = wb['CAPACIDAD_HUB']
    rows = _capacity_hub_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _upsert_rows_by_signature(ws, rows, ['hub_id', 'zona'], ['hub_id', 'zona'], mapping)


def _sync_sheet_transport_requests(wb) -> None:
    if 'SOLICITUDES_TRANSPORTE' not in wb.sheetnames:
        return
    ws = wb['SOLICITUDES_TRANSPORTE']
    rows = _transport_requests_rows()
    _upsert_rows(ws, rows, 'solicitud_id', 'solicitud_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_cargo_quotes(wb) -> None:
    if 'COTIZACIONES_CARGA' not in wb.sheetnames:
        return
    ws = wb['COTIZACIONES_CARGA']
    rows = _cargo_quotes_rows()
    _upsert_rows(ws, rows, 'cotizacion_id', 'cotizacion_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_cargo_orders(wb) -> None:
    if 'ORDENES_CARGA' not in wb.sheetnames:
        return
    ws = wb['ORDENES_CARGA']
    rows = _cargo_orders_rows()
    _upsert_rows(ws, rows, 'orden_carga_id', 'orden_carga_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_cargo_movements(wb) -> None:
    if 'MOVIMIENTOS_CARGA' not in wb.sheetnames:
        return
    ws = wb['MOVIMIENTOS_CARGA']
    rows = _cargo_movements_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['mov_carga_id'], mapping, signature_fields=['mov_carga_id'])




def _sync_sheet_users_app(wb) -> None:
    if 'USUARIOS_APP' not in wb.sheetnames:
        return
    ws = wb['USUARIOS_APP']
    rows = _app_users_rows()
    _upsert_rows(ws, rows, 'user_id', 'user_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_push_devices(wb) -> None:
    if 'PUSH_DEVICES' not in wb.sheetnames:
        return
    ws = wb['PUSH_DEVICES']
    rows = _push_devices_rows()
    _upsert_rows(ws, rows, 'device_id', 'device_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_driver_assignments(wb) -> None:
    if 'ASIGNACIONES_REPARTIDOR' not in wb.sheetnames:
        return
    ws = wb['ASIGNACIONES_REPARTIDOR']
    rows = _assignments_rows()
    _upsert_rows(ws, rows, 'assignment_id', 'assignment_id', [(k, k) for k in rows[0].keys()] if rows else [])


def _sync_sheet_driver_locations(wb) -> None:
    if 'UBICACIONES_REPARTIDOR' not in wb.sheetnames:
        return
    ws = wb['UBICACIONES_REPARTIDOR']
    rows = _driver_locations_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['timestamp', 'order_id', 'driver_user_id'], mapping, signature_fields=['timestamp', 'order_id', 'driver_user_id'])


def _sync_sheet_delivery_evidence(wb) -> None:
    if 'EVIDENCIAS_ENTREGA' not in wb.sheetnames:
        return
    ws = wb['EVIDENCIAS_ENTREGA']
    rows = _delivery_evidence_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['evidence_id'], mapping, signature_fields=['evidence_id'])


def _sync_sheet_operational_incidents(wb) -> None:
    if 'INCIDENCIAS_OPERATIVAS' not in wb.sheetnames:
        return
    ws = wb['INCIDENCIAS_OPERATIVAS']
    rows = _operational_incidents_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['incident_id'], mapping, signature_fields=['incident_id'])


def _sync_sheet_admin_audit(wb) -> None:
    if 'ADMIN_AUDIT' not in wb.sheetnames:
        return
    ws = wb['ADMIN_AUDIT']
    rows = _admin_audit_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['timestamp', 'action'], mapping, signature_fields=['timestamp', 'action'])


def _sync_sheet_system_events(wb) -> None:
    if 'SYSTEM_EVENTS' not in wb.sheetnames:
        return
    ws = wb['SYSTEM_EVENTS']
    rows = _system_events_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['timestamp', 'channel', 'event'], mapping, signature_fields=['timestamp', 'channel', 'event'])


def _sync_sheet_system_errors(wb) -> None:
    if 'SYSTEM_ERRORS' not in wb.sheetnames:
        return
    ws = wb['SYSTEM_ERRORS']
    rows = _system_errors_rows()
    mapping = [(k, k) for k in rows[0].keys()] if rows else []
    _append_unique_rows(ws, rows, ['timestamp', 'channel', 'event'], mapping, signature_fields=['timestamp', 'channel', 'event'])

def _sync_integration_sheet(wb, reason: str) -> None:
    if '_INTEGRACION' not in wb.sheetnames:
        return
    ws = wb['_INTEGRACION']
    headers = _sheet_headers(ws)
    if not headers:
        return
    if 'clave' in headers and 'valor' in headers:
        target_row = None
        for row_idx in range(2, ws.max_row + 1):
            if str(ws.cell(row=row_idx, column=headers['clave']).value or '').strip() == 'runtime_autosync':
                target_row = row_idx
                break
        if target_row is None:
            target_row = ws.max_row + 1
            ws.cell(row=target_row, column=headers['clave']).value = 'runtime_autosync'
        ws.cell(row=target_row, column=headers['valor']).value = reason or 'auto'
        if 'descripcion' in headers:
            ws.cell(row=target_row, column=headers['descripcion']).value = 'Última razón de sincronización automática desde runtime.'


def resolve_operations_sheet_id() -> str | None:
    sheet_id = (SETTINGS.google_sheets_operations_id or '').strip()
    if sheet_id:
        return sheet_id
    config = load_config() or {}
    return str(config.get('operations', {}).get('google_sheets_id') or '').strip() or None


def sync_operations_google_sheet(reason: str = 'auto') -> str | None:
    if not autosync_enabled():
        return None
    if reason == 'startup' and not _has_runtime_activity():
        return resolve_operations_sheet_id()
    spreadsheet_id = resolve_operations_sheet_id()
    if not spreadsheet_id:
        return None

    with _SYNC_LOCK:
        try:
            gs_upsert_rows_by_key(spreadsheet_id, 'ORDENES', _orders_rows(), 'pedido_id', 'pedido_id', list((_orders_rows()[:1] or [{}])[0].keys()))
            gs_append_unique_rows(spreadsheet_id, 'EVENTOS', _events_rows(), ['timestamp', 'pedido_id', 'event'], list((_events_rows()[:1] or [{}])[0].keys()))
            gs_upsert_rows_by_key(spreadsheet_id, 'LEADS', _leads_rows(), 'lead_id', 'lead_id', list((_leads_rows()[:1] or [{}])[0].keys()))
            gs_upsert_rows_by_key(spreadsheet_id, 'SESSIONS', _sessions_rows(), 'phone', 'phone', list((_sessions_rows()[:1] or [{}])[0].keys()))
            gs_append_unique_rows(spreadsheet_id, 'CHAT_LOG', _chat_rows(), ['timestamp', 'phone', 'role', 'message'], list((_chat_rows()[:1] or [{}])[0].keys()))
            invoices = _invoice_rows()
            if invoices:
                gs_upsert_rows_by_key(spreadsheet_id, 'FACTURAS', invoices, 'factura_id', 'factura_id', list(invoices[0].keys()))
            gs_upsert_rows_by_key(spreadsheet_id, 'TRACKING_PUBLIC', _tracking_rows(), 'order_id', 'order_id', list((_tracking_rows()[:1] or [{}])[0].keys()))
            packages = _packages_hub_rows()
            if packages:
                gs_upsert_rows_by_key(spreadsheet_id, 'PAQUETES_HUB', packages, 'package_id', 'package_id', list(packages[0].keys()))
            hub_moves = _hub_movements_rows()
            if hub_moves:
                gs_append_unique_rows(spreadsheet_id, 'MOVIMIENTOS_HUB', hub_moves, ['mov_id'], list(hub_moves[0].keys()))
            inventory = _inventory_storage_rows()
            if inventory:
                gs_upsert_rows_by_signature(spreadsheet_id, 'INVENTARIO_STORAGE', inventory, ['cliente_id', 'sku', 'hub_id', 'location_id'], ['cliente_id', 'sku', 'hub_id', 'location_id'], list(inventory[0].keys()))
            storage_moves = _storage_movements_rows()
            if storage_moves:
                gs_append_unique_rows(spreadsheet_id, 'MOVIMIENTOS_INVENTARIO', storage_moves, ['mov_id'], list(storage_moves[0].keys()))
            billing = _billing_storage_rows()
            if billing:
                gs_upsert_rows_by_key(spreadsheet_id, 'BILLING_STORAGE', billing, 'billing_id', 'billing_id', list(billing[0].keys()))
            capacity = _capacity_hub_rows()
            if capacity:
                gs_upsert_rows_by_signature(spreadsheet_id, 'CAPACIDAD_HUB', capacity, ['hub_id', 'zona'], ['hub_id', 'zona'], list(capacity[0].keys()))
            transport_requests = _transport_requests_rows()
            if transport_requests:
                gs_upsert_rows_by_key(spreadsheet_id, 'SOLICITUDES_TRANSPORTE', transport_requests, 'solicitud_id', 'solicitud_id', list(transport_requests[0].keys()))
            cargo_quotes = _cargo_quotes_rows()
            if cargo_quotes:
                gs_upsert_rows_by_key(spreadsheet_id, 'COTIZACIONES_CARGA', cargo_quotes, 'cotizacion_id', 'cotizacion_id', list(cargo_quotes[0].keys()))
            cargo_orders = _cargo_orders_rows()
            if cargo_orders:
                gs_upsert_rows_by_key(spreadsheet_id, 'ORDENES_CARGA', cargo_orders, 'orden_carga_id', 'orden_carga_id', list(cargo_orders[0].keys()))
            cargo_moves = _cargo_movements_rows()
            if cargo_moves:
                gs_append_unique_rows(spreadsheet_id, 'MOVIMIENTOS_CARGA', cargo_moves, ['mov_carga_id'], list(cargo_moves[0].keys()))
            driver_rep = _driver_reputation_rows()
            if driver_rep:
                gs_upsert_rows_by_key(spreadsheet_id, 'REPUTACION_REPARTIDORES', driver_rep, 'courier_id', 'courier_id', list(driver_rep[0].keys()))
            customer_rep = _customer_reputation_rows()
            if customer_rep:
                gs_upsert_rows_by_key(spreadsheet_id, 'REPUTACION_CLIENTES', customer_rep, 'customer_phone', 'customer_phone', list(customer_rep[0].keys()))
            app_users = _app_users_rows()
            if app_users:
                gs_upsert_rows_by_key(spreadsheet_id, 'USUARIOS_APP', app_users, 'user_id', 'user_id', list(app_users[0].keys()))
            push_devices = _push_devices_rows()
            if push_devices:
                gs_upsert_rows_by_key(spreadsheet_id, 'PUSH_DEVICES', push_devices, 'device_id', 'device_id', list(push_devices[0].keys()))
            assignments = _assignments_rows()
            if assignments:
                gs_upsert_rows_by_key(spreadsheet_id, 'ASIGNACIONES_REPARTIDOR', assignments, 'assignment_id', 'assignment_id', list(assignments[0].keys()))
            driver_locations = _driver_locations_rows()
            if driver_locations:
                gs_append_unique_rows(spreadsheet_id, 'UBICACIONES_REPARTIDOR', driver_locations, ['timestamp', 'order_id', 'driver_user_id'], list(driver_locations[0].keys()))
            evidence = _delivery_evidence_rows()
            if evidence:
                gs_append_unique_rows(spreadsheet_id, 'EVIDENCIAS_ENTREGA', evidence, ['evidence_id'], list(evidence[0].keys()))
            incidents = _operational_incidents_rows()
            if incidents:
                gs_append_unique_rows(spreadsheet_id, 'INCIDENCIAS_OPERATIVAS', incidents, ['incident_id'], list(incidents[0].keys()))
            admin_audit = _admin_audit_rows()
            if admin_audit:
                gs_append_unique_rows(spreadsheet_id, 'ADMIN_AUDIT', admin_audit, ['timestamp', 'action'], list(admin_audit[0].keys()))
            system_events = _system_events_rows()
            if system_events:
                gs_append_unique_rows(spreadsheet_id, 'SYSTEM_EVENTS', system_events, ['timestamp', 'channel', 'event'], list(system_events[0].keys()))
            system_errors = _system_errors_rows()
            if system_errors:
                gs_append_unique_rows(spreadsheet_id, 'SYSTEM_ERRORS', system_errors, ['timestamp', 'channel', 'event'], list(system_errors[0].keys()))
            return spreadsheet_id
        except GoogleSheetsUnavailable:
            return None
        except Exception:
            return None


def sync_operations_workbook(reason: str = 'auto') -> Path | None:
    if not autosync_enabled():
        return None
    if reason == 'startup' and not _has_runtime_activity():
        return resolve_operations_workbook_path()
    workbook_path = resolve_operations_workbook_path()
    if not workbook_path or not workbook_path.exists():
        return None

    with _SYNC_LOCK:
        wb = load_workbook(workbook_path)
        _sync_sheet_orders(wb)
        _sync_sheet_events(wb)
        _sync_sheet_leads(wb)
        _sync_sheet_sessions(wb)
        _sync_sheet_chat_log(wb)
        _sync_sheet_invoices(wb)
        _sync_sheet_tracking(wb)
        _sync_sheet_packages_hub(wb)
        _sync_sheet_movements_hub(wb)
        _sync_sheet_inventory_storage(wb)
        _sync_sheet_storage_movements(wb)
        _sync_sheet_billing_storage(wb)
        _sync_sheet_capacity_hub(wb)
        _sync_sheet_transport_requests(wb)
        _sync_sheet_cargo_quotes(wb)
        _sync_sheet_cargo_orders(wb)
        _sync_sheet_cargo_movements(wb)
        _sync_sheet_reputation_drivers(wb)
        _sync_sheet_reputation_customers(wb)
        _sync_sheet_users_app(wb)
        _sync_sheet_push_devices(wb)
        _sync_sheet_driver_assignments(wb)
        _sync_sheet_driver_locations(wb)
        _sync_sheet_delivery_evidence(wb)
        _sync_sheet_operational_incidents(wb)
        _sync_sheet_admin_audit(wb)
        _sync_sheet_system_events(wb)
        _sync_sheet_system_errors(wb)
        _sync_integration_sheet(wb, reason)

        workbook_path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile('wb', suffix='.xlsx', delete=False, dir=str(workbook_path.parent)) as tmp:
            tmp_path = Path(tmp.name)
        wb.save(tmp_path)
        os.replace(tmp_path, workbook_path)
        return workbook_path


def trigger_operations_autosync(reason: str = 'auto') -> None:
    try:
        path = sync_operations_workbook(reason=reason)
        log_runtime_event('operations_workbook_autosync', {'reason': reason, 'path': str(path) if path else None}, channel='operations_sync')
    except Exception as exc:
        log_runtime_error('operations_workbook_autosync_failed', exc, {'reason': reason}, channel='operations_sync')
    try:
        sheet_id = sync_operations_google_sheet(reason=reason)
        log_runtime_event('operations_google_autosync', {'reason': reason, 'google_sheets_id': sheet_id}, channel='operations_sync')
    except Exception as exc:
        log_runtime_error('operations_google_autosync_failed', exc, {'reason': reason}, channel='operations_sync')
        return
