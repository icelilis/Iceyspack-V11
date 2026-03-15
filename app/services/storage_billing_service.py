from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.data.loaders import load_hub_locations, load_storage_clients, load_storage_products, load_storage_tariffs
from app.settings import get_settings
from app.storage.repository import read_json, write_json
from app.utils.time import utc_now_iso

SETTINGS = get_settings()


def _clean(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _f(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ''):
            return default
        return float(value)
    except Exception:
        return default


def _read_jsonl(path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    import json
    out: list[dict[str, Any]] = []
    with path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            out.append(json.loads(line))
    return out


def _period_from_value(value: str | None) -> str:
    text = _clean(value)
    if not text:
        return utc_now_iso()[:7]
    if len(text) >= 7 and text[4] == '-':
        return text[:7]
    return text[:7]


def list_storage_inventory_raw() -> list[dict[str, Any]]:
    return read_json(SETTINGS.storage_inventory_path, default=[]) or []


def list_storage_movements_raw() -> list[dict[str, Any]]:
    return _read_jsonl(SETTINGS.storage_movements_path)


def _client_index() -> dict[str, dict[str, Any]]:
    return {str(row.get('cliente_id') or '').strip(): row for row in load_storage_clients() if str(row.get('cliente_id') or '').strip()}


def _tariff_index() -> dict[str, dict[str, Any]]:
    return {str(row.get('plan_id') or '').strip(): row for row in load_storage_tariffs() if str(row.get('plan_id') or '').strip()}


def _product_index() -> dict[tuple[str, str], dict[str, Any]]:
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for row in load_storage_products():
        key = (str(row.get('cliente_id') or '').strip(), str(row.get('sku') or '').strip())
        if all(key):
            out[key] = row
    return out


def _location_index() -> dict[str, dict[str, Any]]:
    return {str(row.get('location_id') or '').strip(): row for row in load_hub_locations() if str(row.get('location_id') or '').strip()}


def _client_tariff_fields(cliente_id: str) -> dict[str, Any]:
    clients = _client_index()
    tariffs = _tariff_index()
    client = clients.get(cliente_id, {})
    plan = tariffs.get(str(client.get('plan_id') or '').strip(), {})
    return {
        'cliente': client,
        'plan': plan,
        'modelo_cobro': (_clean(client.get('modelo_cobro')) or _clean(plan.get('modelo_cobro')) or 'm3').lower(),
        'tarifa_m3': _f(client.get('tarifa_m3_mensual_RD$'), _f(plan.get('tarifa_m3_mensual_RD$'))),
        'tarifa_rack': _f(client.get('tarifa_rack_mensual_RD$'), _f(plan.get('tarifa_rack_mensual_RD$'))),
        'tarifa_unidad': _f(client.get('tarifa_unidad_mensual_RD$'), _f(plan.get('tarifa_unidad_mensual_RD$'))),
        'unidad_tipo': _clean(client.get('unidad_tipo')) or _clean(plan.get('unidad_tipo')),
        'unidades_incluidas': _f(client.get('unidades_incluidas'), _f(plan.get('unidades_incluidas'))),
        'unidades_contratadas': _f(client.get('unidades_contratadas'), 0.0),
        'volumen_incluido': _f(client.get('volumen_incluido_m3'), _f(plan.get('volumen_incluido_m3'))),
        'minimo_mensual': _f(client.get('minimo_mensual_RD$'), _f(plan.get('minimo_mensual_RD$'))),
        'tarifa_exceso_m3': _f(client.get('tarifa_exceso_m3_RD$'), _f(plan.get('tarifa_exceso_m3_RD$'))),
        'fee_recepcion': _f(client.get('fee_recepcion_RD$'), _f(plan.get('fee_recepcion_RD$'))),
        'fee_pick_base': _f(client.get('fee_pick_base_RD$'), _f(plan.get('fee_pick_base_RD$'))),
        'fee_item_extra': _f(client.get('fee_item_extra_RD$'), _f(plan.get('fee_item_extra_RD$'))),
        'racks_contratados': _f(client.get('racks_contratados'), 0.0),
    }


def estimate_product_volume(cliente_id: str, sku: str) -> float:
    product = _product_index().get((cliente_id, sku), {})
    if product.get('volumen_unitario_m3') not in (None, ''):
        return _f(product.get('volumen_unitario_m3'))
    largo = _f(product.get('largo_cm'))
    ancho = _f(product.get('ancho_cm'))
    alto = _f(product.get('alto_cm'))
    if largo and ancho and alto:
        return (largo * ancho * alto) / 1_000_000.0
    return 0.0


def enrich_inventory_row(row: dict[str, Any]) -> dict[str, Any]:
    cliente_id = _clean(row.get('cliente_id'))
    sku = _clean(row.get('sku'))
    location_id = _clean(row.get('location_id'))
    loc = _location_index().get(location_id, {})
    tariff = _client_tariff_fields(cliente_id)
    cantidad = _f(row.get('cantidad_en_stock'))
    volumen_unitario = _f(row.get('volumen_unitario_m3'), estimate_product_volume(cliente_id, sku))
    if volumen_unitario == 0.0:
        volumen_unitario = estimate_product_volume(cliente_id, sku)
    volumen_total = _f(row.get('volumen_total_m3'))
    if volumen_total == 0.0 and cantidad and volumen_unitario:
        volumen_total = round(cantidad * volumen_unitario, 6)
    zone = _clean(row.get('zona')) or _clean(loc.get('zona'))
    return {
        'fecha_snapshot': row.get('fecha_snapshot') or utc_now_iso(),
        'cliente_id': cliente_id,
        'sku': sku,
        'hub_id': _clean(row.get('hub_id')) or _clean(loc.get('hub_id')),
        'location_id': location_id,
        'zona': zone,
        'cantidad_en_stock': cantidad,
        'volumen_unitario_m3': round(volumen_unitario, 6),
        'volumen_total_m3': round(volumen_total, 6),
        'modelo_cobro': tariff['modelo_cobro'],
        'racks_contratados': tariff['racks_contratados'],
        'unidad_tipo': tariff['unidad_tipo'],
        'unidades_contratadas': tariff['unidades_contratadas'],
        'estado_stock': _clean(row.get('estado_stock')) or ('VACIO' if cantidad <= 0 else 'ACTIVO'),
        'observacion': _clean(row.get('observacion')),
    }


def _movement_period(row: dict[str, Any]) -> str:
    return _period_from_value(_clean(row.get('periodo_yyyy_mm')) or _clean(row.get('fecha')))


def compute_storage_billing(period: str | None = None) -> list[dict[str, Any]]:
    target_period = _period_from_value(period)
    inventory = [enrich_inventory_row(row) for row in list_storage_inventory_raw()]
    movements = list_storage_movements_raw()
    volume_by_client: dict[str, float] = defaultdict(float)
    for row in inventory:
        cliente_id = _clean(row.get('cliente_id'))
        if not cliente_id:
            continue
        qty = _f(row.get('cantidad_en_stock'))
        if qty <= 0:
            continue
        volume_by_client[cliente_id] += _f(row.get('volumen_total_m3'))

    movement_stats: dict[str, dict[str, float]] = defaultdict(lambda: {'recepciones': 0.0, 'pick_registros': 0.0, 'items_pickeados': 0.0})
    for row in movements:
        if _movement_period(row) != target_period:
            continue
        cliente_id = _clean(row.get('cliente_id'))
        if not cliente_id:
            continue
        tipo = _clean(row.get('tipo_movimiento')).upper()
        cantidad = max(0.0, _f(row.get('cantidad'), 0.0))
        if tipo in {'RECEPCION', 'INGRESO', 'ADD', 'AJUSTE_POSITIVO', 'PUTAWAY'}:
            movement_stats[cliente_id]['recepciones'] += 1.0
        if tipo in {'PICK', 'PICKING', 'SALIDA', 'EGRESO', 'DESPACHO', 'CONSUMO'}:
            movement_stats[cliente_id]['pick_registros'] += 1.0
            movement_stats[cliente_id]['items_pickeados'] += cantidad if cantidad > 0 else 1.0

    client_ids = set(volume_by_client.keys()) | set(_client_index().keys()) | set(movement_stats.keys())
    out: list[dict[str, Any]] = []
    for cliente_id in sorted(cid for cid in client_ids if cid):
        pricing = _client_tariff_fields(cliente_id)
        modelo = pricing['modelo_cobro']
        volumen = round(volume_by_client.get(cliente_id, 0.0), 6)
        recepciones = int(round(movement_stats[cliente_id]['recepciones']))
        pick_registros = int(round(movement_stats[cliente_id]['pick_registros']))
        items_pickeados = int(round(movement_stats[cliente_id]['items_pickeados']))
        racks = pricing['racks_contratados']
        unidades_contratadas = pricing['unidades_contratadas']
        storage_base = 0.0
        storage_exceso = 0.0
        if modelo == 'rack':
            storage_base = max(pricing['minimo_mensual'], racks * pricing['tarifa_rack'])
            if pricing['volumen_incluido'] > 0 and volumen > pricing['volumen_incluido'] and pricing['tarifa_exceso_m3'] > 0:
                storage_exceso = (volumen - pricing['volumen_incluido']) * pricing['tarifa_exceso_m3']
        elif modelo == 'unidad':
            storage_base = max(pricing['minimo_mensual'], unidades_contratadas * pricing['tarifa_unidad'])
        elif modelo == 'mixto':
            storage_base = pricing['minimo_mensual']
            if storage_base == 0 and pricing['volumen_incluido'] > 0 and pricing['tarifa_m3'] > 0:
                storage_base = pricing['volumen_incluido'] * pricing['tarifa_m3']
            if pricing['volumen_incluido'] > 0 and volumen > pricing['volumen_incluido']:
                storage_exceso = (volumen - pricing['volumen_incluido']) * pricing['tarifa_exceso_m3']
            elif pricing['volumen_incluido'] == 0 and pricing['tarifa_m3'] > 0 and volumen > 0:
                storage_exceso = volumen * pricing['tarifa_m3']
        else:
            storage_base = max(pricing['minimo_mensual'], volumen * pricing['tarifa_m3'])
        monto_servicios = (recepciones * pricing['fee_recepcion']) + (pick_registros * pricing['fee_pick_base']) + (max(0, items_pickeados - pick_registros) * pricing['fee_item_extra'])
        total = round(storage_base + storage_exceso + monto_servicios, 2)
        out.append({
            'billing_id': f'BILL-{target_period}-{cliente_id}',
            'periodo': target_period,
            'cliente_id': cliente_id,
            'modelo_cobro': modelo,
            'volumen_facturable_m3': round(volumen, 6),
            'racks_contratados': racks,
            'recepciones_mes': recepciones,
            'items_pickeados_mes': items_pickeados,
            'monto_storage_base_RD$': round(storage_base, 2),
            'monto_storage_exceso_RD$': round(storage_exceso, 2),
            'monto_servicios_RD$': round(monto_servicios, 2),
            'total_factura_RD$': total,
            'estado_facturacion': 'BORRADOR',
            'notas': '',
        })
    return out


def list_storage_billing() -> list[dict[str, Any]]:
    return read_json(SETTINGS.storage_billing_path, default=[]) or []


def rebuild_storage_billing(period: str | None = None, persist: bool = True) -> list[dict[str, Any]]:
    rows = compute_storage_billing(period=period)
    if persist:
        existing = list_storage_billing()
        period_key = _period_from_value(period)
        keep = [row for row in existing if _period_from_value(row.get('periodo')) != period_key]
        keep.extend(rows)
        write_json(SETTINGS.storage_billing_path, keep)
    return rows
