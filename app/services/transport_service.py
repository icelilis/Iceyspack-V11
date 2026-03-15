from __future__ import annotations

from typing import Any

from app.data.loaders import load_camiones_carga, load_tarifas_carga_mudanza, load_transportistas_carga
from app.storage.transport_ops_store import get_transport_request
from app.utils.ids import new_movement_id


def _txt(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _txt_upper(value: Any) -> str:
    return _txt(value).upper()


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ''):
            return default
        return float(value)
    except Exception:
        return default


def _int(value: Any, default: int = 0) -> int:
    try:
        if value in (None, ''):
            return default
        return int(float(value))
    except Exception:
        return default


def _is_active(value: Any) -> bool:
    return _txt_upper(value) in {'SI', 'SÍ', 'YES', 'TRUE', '1', 'ACTIVO'} or value is True


def _canonical_service_type(value: Any) -> str:
    raw = _txt_upper(value)
    aliases = {
        'MUDANZA': 'mudanza',
        'MUDANZAS': 'mudanza',
        'CARGA_PESADA': 'carga_pesada',
        'CARGA PESADA': 'carga_pesada',
        'CARGA': 'carga_pesada',
        'FLETE': 'carga_pesada',
    }
    return aliases.get(raw, _txt(value).lower() or 'carga_pesada')


def _canonical_truck_type(value: Any) -> str:
    raw = _txt_upper(value).replace(' ', '_')
    aliases = {
        'CAMION_CERRADO': 'camion_cerrado',
        'CAMION_ABIERTO': 'camion_abierto',
        'FURGON': 'camion_cerrado',
    }
    return aliases.get(raw, _txt(value).lower() or '')


def _coverage_match(scope: str, city: str) -> bool:
    scope_u = _txt_upper(scope)
    city_u = _txt_upper(city)
    if not scope_u or scope_u in {'*', 'TODO EL PAIS', 'TODO EL PAÍS', 'NACIONAL', 'TODAS'}:
        return True
    return scope_u == city_u


def _pick_tariff(tarifa_id: str | None, tipo_servicio: str, origen_ciudad: str, destino_ciudad: str, tipo_camion: str) -> dict[str, Any] | None:
    tariffs = load_tarifas_carga_mudanza()
    tarifa_id_u = _txt_upper(tarifa_id)
    if tarifa_id_u:
        for row in tariffs:
            if _txt_upper(row.get('tarifa_id')) == tarifa_id_u:
                return row
    tipo_servicio_u = _txt_upper(_canonical_service_type(tipo_servicio))
    tipo_camion_u = _txt_upper(_canonical_truck_type(tipo_camion))
    candidates: list[tuple[int, dict[str, Any]]] = []
    for row in tariffs:
        if not _is_active(row.get('activo') or 'SI'):
            continue
        row_tipo = _txt_upper(_canonical_service_type(row.get('tipo_servicio')))
        if row_tipo and row_tipo not in {tipo_servicio_u, '*', 'TODOS'}:
            continue
        if not _coverage_match(row.get('cobertura_origen'), origen_ciudad):
            continue
        if not _coverage_match(row.get('cobertura_destino'), destino_ciudad):
            continue
        row_camion = _txt_upper(_canonical_truck_type(row.get('tipo_camion')))
        if row_camion and row_camion not in {tipo_camion_u, '*', 'TODOS'}:
            continue
        priority = _int(row.get('prioridad') or 999, 999)
        candidates.append((priority, row))
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1] if candidates else None


def _default_transport_pricing(tipo_servicio: str, tipo_camion: str) -> dict[str, float]:
    service = _canonical_service_type(tipo_servicio)
    truck = _canonical_truck_type(tipo_camion)
    table: dict[tuple[str, str], dict[str, float]] = {
        ('mudanza', 'camion_cerrado'): {'base': 1800, 'km': 85, 'piso': 250, 'espera': 350, 'extra_helper': 450, 'minimo': 2500},
        ('mudanza', 'camion_abierto'): {'base': 1500, 'km': 75, 'piso': 220, 'espera': 300, 'extra_helper': 400, 'minimo': 2200},
        ('carga_pesada', 'camion_abierto'): {'base': 2200, 'km': 95, 'piso': 0, 'espera': 400, 'extra_helper': 500, 'minimo': 3000},
        ('carga_pesada', 'camion_cerrado'): {'base': 2400, 'km': 100, 'piso': 0, 'espera': 450, 'extra_helper': 500, 'minimo': 3200},
    }
    return table.get((service, truck)) or table.get((service, 'camion_cerrado')) or {'base': 1800, 'km': 85, 'piso': 200, 'espera': 350, 'extra_helper': 450, 'minimo': 2500}


def _blank_tariff(row: dict[str, Any] | None) -> bool:
    if not row:
        return False
    watched = ['base_RD$', 'tarifa_km_RD$', 'tarifa_piso_RD$', 'tarifa_hora_espera_RD$', 'tarifa_ayudante_extra_RD$', 'minimo_RD$']
    return all(_float(row.get(key), 0) == 0 for key in watched)


def transport_catalog() -> dict[str, Any]:
    transportistas = load_transportistas_carga()
    camiones = load_camiones_carga()
    tarifas = load_tarifas_carga_mudanza()
    service_types = sorted({_txt(row.get('tipo_servicio')) for row in tarifas if _txt(row.get('tipo_servicio'))})
    truck_types = sorted({_txt(row.get('tipo_camion')) for row in tarifas if _txt(row.get('tipo_camion'))} | {_txt(row.get('tipo_camion')) for row in camiones if _txt(row.get('tipo_camion'))})
    cities = sorted({_txt(row.get('cobertura_origen')) for row in tarifas if _txt(row.get('cobertura_origen')) and _txt_upper(row.get('cobertura_origen')) not in {'TODO EL PAIS', 'TODO EL PAÍS', 'NACIONAL'}} | {_txt(row.get('cobertura_destino')) for row in tarifas if _txt(row.get('cobertura_destino')) and _txt_upper(row.get('cobertura_destino')) not in {'TODO EL PAIS', 'TODO EL PAÍS', 'NACIONAL'}})
    return {
        'service_types': service_types,
        'truck_types': truck_types,
        'cities': cities,
        'transportistas': transportistas,
        'camiones': camiones,
        'tarifas': tarifas,
    }


def build_transport_quote(payload: dict[str, Any]) -> dict[str, Any]:
    tarifa_id = _txt(payload.get('tarifa_id'))
    tipo_servicio = _canonical_service_type(payload.get('tipo_servicio') or payload.get('service_type') or 'carga_pesada')
    tipo_camion = _canonical_truck_type(payload.get('tipo_camion') or payload.get('truck_type') or payload.get('tipo_camion_sugerido'))
    origen_ciudad = _txt(payload.get('origen_ciudad'))
    destino_ciudad = _txt(payload.get('destino_ciudad'))
    km_estimados = _float(payload.get('km_estimados'))
    ayudantes = _int(payload.get('ayudantes') if payload.get('ayudantes') not in (None, '') else payload.get('ayudantes_requeridos'))
    piso_origen = _int(payload.get('piso_origen'))
    piso_destino = _int(payload.get('piso_destino'))
    horas_espera = _float(payload.get('horas_espera'))

    tariff = _pick_tariff(tarifa_id, tipo_servicio, origen_ciudad, destino_ciudad, tipo_camion)
    if not tariff:
        return {
            'ok': False,
            'message': 'No encontré una tarifa activa para esta combinación. Queda para revisión manual.',
            'estado_cotizacion': 'REVISION_MANUAL',
            'tarifa_id': tarifa_id,
            'tipo_servicio': tipo_servicio,
            'tipo_camion': tipo_camion,
            'origen_ciudad': origen_ciudad,
            'destino_ciudad': destino_ciudad,
            'km_estimados': km_estimados,
            'ayudantes': ayudantes,
            'base_RD$': 0,
            'tarifa_km_RD$': 0,
            'subtotal_km_RD$': 0,
            'piso_origen': piso_origen,
            'piso_destino': piso_destino,
            'fee_pisos_RD$': 0,
            'horas_espera': horas_espera,
            'fee_espera_RD$': 0,
            'fee_ayudantes_RD$': 0,
            'minimo_RD$': 0,
            'total_estimado_RD$': 0,
            'tariff_row': None,
            'pricing_source': 'missing_tariff',
            'needs_review': True,
        }

    pricing_source = 'master_tariff'
    if _blank_tariff(tariff):
        defaults = _default_transport_pricing(tipo_servicio, tipo_camion)
        pricing_source = 'fallback_defaults'
        base = defaults['base']
        tarifa_km = defaults['km']
        tarifa_piso = defaults['piso']
        tarifa_espera = defaults['espera']
        ayudantes_incluidos = 1 if tipo_servicio == 'mudanza' else 0
        tarifa_ayudante = defaults['extra_helper']
        minimo = defaults['minimo']
    else:
        base = _float(tariff.get('base_RD$'))
        tarifa_km = _float(tariff.get('tarifa_km_RD$'))
        tarifa_piso = _float(tariff.get('tarifa_piso_RD$'))
        tarifa_espera = _float(tariff.get('tarifa_hora_espera_RD$'))
        ayudantes_incluidos = _int(tariff.get('ayudantes_incluidos'))
        tarifa_ayudante = _float(tariff.get('tarifa_ayudante_extra_RD$'))
        minimo = _float(tariff.get('minimo_RD$'))

    subtotal_km = km_estimados * tarifa_km
    fee_pisos = (piso_origen + piso_destino) * tarifa_piso
    fee_espera = horas_espera * tarifa_espera
    fee_ayudantes = max(0, ayudantes - ayudantes_incluidos) * tarifa_ayudante
    total = max(minimo, base + subtotal_km + fee_pisos + fee_espera + fee_ayudantes)
    needs_review = pricing_source != 'master_tariff'
    status = 'ESTIMADA' if not needs_review else 'ESTIMADA_CON_DEFAULTS'
    message = 'Cotización estimada generada.' if not needs_review else 'Cotización estimada generada con valores por defecto. Requiere revisión comercial.'

    return {
        'ok': True,
        'message': message,
        'estado_cotizacion': status,
        'tarifa_id': _txt(tariff.get('tarifa_id')),
        'tipo_servicio': _canonical_service_type(tariff.get('tipo_servicio') or tipo_servicio),
        'tipo_camion': _canonical_truck_type(tariff.get('tipo_camion') or tipo_camion),
        'origen_ciudad': origen_ciudad,
        'destino_ciudad': destino_ciudad,
        'km_estimados': km_estimados,
        'ayudantes': ayudantes,
        'base_RD$': round(base, 2),
        'tarifa_km_RD$': round(tarifa_km, 2),
        'subtotal_km_RD$': round(subtotal_km, 2),
        'piso_origen': piso_origen,
        'piso_destino': piso_destino,
        'fee_pisos_RD$': round(fee_pisos, 2),
        'horas_espera': horas_espera,
        'fee_espera_RD$': round(fee_espera, 2),
        'fee_ayudantes_RD$': round(fee_ayudantes, 2),
        'minimo_RD$': round(minimo, 2),
        'total_estimado_RD$': round(total, 2),
        'tariff_row': tariff,
        'pricing_source': pricing_source,
        'needs_review': needs_review,
    }


def build_transport_quote_from_request(solicitud_id: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    request = get_transport_request(solicitud_id)
    if not request:
        raise ValueError('Solicitud no encontrada')
    overrides = overrides or {}
    payload = {
        'tarifa_id': overrides.get('tarifa_id') or request.get('tarifa_id'),
        'tipo_servicio': overrides.get('tipo_servicio') if overrides.get('tipo_servicio') not in (None, '') else request.get('tipo_servicio'),
        'tipo_camion': overrides.get('tipo_camion') or request.get('tipo_camion_sugerido'),
        'origen_ciudad': overrides.get('origen_ciudad') or request.get('origen_ciudad'),
        'destino_ciudad': overrides.get('destino_ciudad') or request.get('destino_ciudad'),
        'km_estimados': overrides.get('km_estimados') if overrides.get('km_estimados') not in (None, '') else request.get('km_estimados'),
        'ayudantes': overrides.get('ayudantes') if overrides.get('ayudantes') not in (None, '') else request.get('ayudantes_requeridos'),
        'piso_origen': overrides.get('piso_origen') if overrides.get('piso_origen') not in (None, '') else request.get('piso_origen'),
        'piso_destino': overrides.get('piso_destino') if overrides.get('piso_destino') not in (None, '') else request.get('piso_destino'),
        'horas_espera': overrides.get('horas_espera') if overrides.get('horas_espera') not in (None, '') else request.get('horas_espera'),
    }
    quote = build_transport_quote(payload)
    quote['solicitud'] = request
    return quote


def default_cargo_movement_row(orden_carga_id: str, estado_anterior: str, estado_nuevo: str, transportista_carga_id: str = '', camion_id: str = '', usuario: str = '', observacion: str = '') -> dict[str, Any]:
    return {
        'mov_carga_id': new_movement_id('MCG'),
        'orden_carga_id': orden_carga_id,
        'estado_anterior': estado_anterior,
        'estado_nuevo': estado_nuevo,
        'transportista_carga_id': transportista_carga_id,
        'camion_id': camion_id,
        'usuario': usuario,
        'evidencia_url': '',
        'observacion': observacion,
    }
