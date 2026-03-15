from __future__ import annotations

from typing import Any

from app.data.loaders import load_config
from app.settings import get_settings
from app.storage.repository import read_json, write_json
from app.utils.ids import new_movement_id
from app.utils.time import utc_now_iso
from app.utils.runtime_logging import log_runtime_error

SETTINGS = get_settings()


def _safe_text(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ''):
            return default
        return float(value)
    except Exception:
        return default


def _invoice_config() -> dict[str, Any]:
    raw = load_config() or {}
    business = dict(raw.get('business') or {})
    public = dict(raw.get('public') or {})
    pricing = dict(raw.get('pricing') or {})
    defaults = dict(raw.get('defaults') or {})

    tax_rate = pricing.get('invoice_itbis_pct')
    if tax_rate in (None, ''):
        tax_rate = pricing.get('itbis_pct')
    if tax_rate in (None, ''):
        tax_rate = defaults.get('invoice_itbis_pct')
    try:
        parsed_tax = float(tax_rate)
        if parsed_tax > 1:
            parsed_tax = parsed_tax / 100.0
    except Exception:
        parsed_tax = 0.0

    return {
        'company_name': _safe_text(business.get('company_name') or business.get('agent_name') or 'IceysPack'),
        'agent_name': _safe_text(business.get('agent_name') or business.get('company_name') or 'IceysPack'),
        'contact_email': _safe_text(business.get('contact_email') or ''),
        'support_whatsapp': _safe_text(business.get('support_whatsapp') or business.get('phone') or ''),
        'phone': _safe_text(business.get('phone') or business.get('support_whatsapp') or ''),
        'address': _safe_text(business.get('address') or business.get('direccion') or ''),
        'rnc': _safe_text(business.get('rnc') or business.get('tax_id') or ''),
        'itbis_pct': max(0.0, parsed_tax),
        'tracking_enabled': bool(public.get('tracking_enabled', True)),
    }


def list_invoices() -> list[dict[str, Any]]:
    return read_json(SETTINGS.invoices_path, default=[]) or []


def get_invoice(invoice_id: str) -> dict[str, Any] | None:
    wanted = _safe_text(invoice_id)
    if not wanted:
        return None
    for row in list_invoices():
        if _safe_text(row.get('invoice_id')) == wanted or _safe_text(row.get('factura_id')) == wanted:
            return row
    return None


def get_invoice_by_order(order_id: str) -> dict[str, Any] | None:
    wanted = _safe_text(order_id)
    if not wanted:
        return None
    for row in list_invoices():
        if _safe_text(row.get('order_id')) == wanted or _safe_text(row.get('pedido_id')) == wanted:
            return row
    return None


def _build_invoice_preview(invoice: dict[str, Any]) -> str:
    business = invoice.get('business') or {}
    lines_html = ''.join(
        f"<tr><td style='padding:6px 8px;border:1px solid #ddd'>{_safe_text(line.get('descripcion'))}</td><td style='padding:6px 8px;border:1px solid #ddd;text-align:right'>{line.get('cantidad') or 1}</td><td style='padding:6px 8px;border:1px solid #ddd;text-align:right'>RD$ {float(line.get('monto_unitario_RD$') or 0):,.2f}</td><td style='padding:6px 8px;border:1px solid #ddd;text-align:right'>RD$ {float(line.get('total_linea_RD$') or 0):,.2f}</td></tr>"
        for line in (invoice.get('line_items') or [])
    )
    return (
        "<html><body style='font-family:Arial,sans-serif;color:#222'>"
        f"<h2>Proforma {invoice.get('invoice_id')}</h2>"
        f"<p><strong>{business.get('company_name') or 'IceysPack'}</strong><br>"
        f"RNC: {business.get('rnc') or '-'}<br>"
        f"Dirección: {business.get('address') or '-'}<br>"
        f"Tel: {business.get('phone') or '-'} · Email: {business.get('contact_email') or '-'}</p>"
        f"<p><strong>Cliente:</strong> {invoice.get('cliente_nombre') or '-'}<br>"
        f"<strong>Pedido:</strong> {invoice.get('order_id') or '-'}<br>"
        f"<strong>Fecha:</strong> {invoice.get('created_at') or ''}</p>"
        "<table style='border-collapse:collapse;width:100%'><thead><tr>"
        "<th style='padding:6px 8px;border:1px solid #ddd;text-align:left'>Descripción</th>"
        "<th style='padding:6px 8px;border:1px solid #ddd;text-align:right'>Cant.</th>"
        "<th style='padding:6px 8px;border:1px solid #ddd;text-align:right'>Unitario</th>"
        "<th style='padding:6px 8px;border:1px solid #ddd;text-align:right'>Total</th>"
        f"</tr></thead><tbody>{lines_html}</tbody></table>"
        f"<p style='margin-top:16px'><strong>Subtotal:</strong> RD$ {float(invoice.get('subtotal_RD$') or 0):,.2f}<br>"
        f"<strong>ITBIS:</strong> RD$ {float(invoice.get('itbis_RD$') or 0):,.2f}<br>"
        f"<strong>Total:</strong> RD$ {float(invoice.get('total_RD$') or 0):,.2f}</p>"
        f"<p><strong>Notas:</strong> {invoice.get('notes') or 'Proforma generada automáticamente desde el pedido.'}</p>"
        "</body></html>"
    )


def build_order_invoice(order: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    config = _invoice_config()
    shipping = round(_safe_float(order.get('price') or order.get('tarifa_auto_RD$') or 0), 2)
    subtotal = shipping
    itbis = round(subtotal * config['itbis_pct'], 2)
    total = round(subtotal + itbis, 2)
    created_at = _safe_text((existing or {}).get('created_at') or utc_now_iso())
    invoice_id = _safe_text((existing or {}).get('invoice_id') or (existing or {}).get('factura_id') or new_movement_id('FAC'))
    notes = _safe_text(order.get('notes') or (existing or {}).get('notes') or 'Proforma generada automáticamente desde el pedido.')
    line_items = [
        {
            'descripcion': f"Servicio de envío {order.get('pickup_zone') or ''} → {order.get('dropoff_zone') or ''}".strip(),
            'cantidad': 1,
            'monto_unitario_RD$': shipping,
            'total_linea_RD$': shipping,
        }
    ]
    if _safe_float(order.get('cod_total')) > 0:
        line_items.append(
            {
                'descripcion': 'Gestión de cobro contra entrega (informativo)',
                'cantidad': 1,
                'monto_unitario_RD$': 0,
                'total_linea_RD$': 0,
                'monto_cod_RD$': round(_safe_float(order.get('cod_total')), 2),
            }
        )

    invoice = {
        'invoice_id': invoice_id,
        'factura_id': invoice_id,
        'document_type': 'PROFORMA',
        'status': 'BORRADOR',
        'estado': 'BORRADOR',
        'order_id': order.get('order_id'),
        'pedido_id': order.get('order_id'),
        'tracking_code': order.get('tracking_code') or order.get('order_id'),
        'tenant_id': order.get('tenant_id') or 'PARTICULAR',
        'cliente_nombre': order.get('customer_name') or '',
        'customer_phone': order.get('customer_phone') or '',
        'rnc_cliente': _safe_text(order.get('customer_tax_id') or order.get('rnc_cliente') or ''),
        'ncf': _safe_text((existing or {}).get('ncf') or ''),
        'subtotal_RD$': subtotal,
        'subtotal': subtotal,
        'itbis_RD$': itbis,
        'itbis': itbis,
        'total_RD$': total,
        'total': total,
        'shipping_cost_RD$': shipping,
        'cod_total_RD$': round(_safe_float(order.get('cod_total')), 2),
        'fecha': created_at,
        'created_at': created_at,
        'updated_at': utc_now_iso(),
        'pdf_url': _safe_text((existing or {}).get('pdf_url') or ''),
        'notes': notes,
        'business': config,
        'line_items': line_items,
        'preview_html': '',
        'v2__invoice_id': invoice_id,
        'v2__order_id': order.get('order_id'),
        'v2__created_at': created_at,
        'v2__amount': total,
        'v2__status': 'BORRADOR',
        'v2__notes': notes,
    }
    invoice['preview_html'] = _build_invoice_preview(invoice)
    return invoice


def save_invoice(invoice: dict[str, Any]) -> dict[str, Any]:
    rows = list_invoices()
    key = _safe_text(invoice.get('invoice_id') or invoice.get('factura_id'))
    existing_idx = next((i for i, row in enumerate(rows) if _safe_text(row.get('invoice_id') or row.get('factura_id')) == key), None)
    if existing_idx is None:
        rows.append(invoice)
    else:
        rows[existing_idx] = invoice
    write_json(SETTINGS.invoices_path, rows)
    try:
        from app.services.operations_sync import trigger_operations_autosync
        trigger_operations_autosync('save_invoice')
    except Exception as exc:
        log_runtime_error('invoice_autosync_failed', exc, {'invoice_id': key}, channel='billing')
    return invoice


def ensure_order_invoice(order: dict[str, Any], regenerate: bool = False) -> dict[str, Any]:
    existing = None if regenerate else get_invoice_by_order(_safe_text(order.get('order_id')))
    invoice = build_order_invoice(order, existing=existing)
    return save_invoice(invoice)
