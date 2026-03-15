from __future__ import annotations

from typing import Any

from app.data.loaders import load_cod_cities, load_config, load_tarifas_carga_mudanza, load_tariffs, load_transportistas_carga, load_zones
from app.settings import get_settings



def _txt(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ''):
            return default
        return float(value)
    except Exception:
        return default


def _duplicate_values(rows: list[dict[str, Any]], key: str) -> list[str]:
    seen: set[str] = set()
    dupes: list[str] = []
    for row in rows:
        value = _txt(row.get(key))
        if not value:
            continue
        upper = value.upper()
        if upper in seen and upper not in dupes:
            dupes.append(upper)
        seen.add(upper)
    return dupes


def build_data_status_summary() -> dict:
    settings = get_settings()
    required = [
        settings.aliases_csv,
        settings.zones_csv,
        settings.tariffs_csv,
        settings.couriers_csv,
        settings.transportistas_csv,
        settings.routing_rules_csv,
        settings.config_json,
        settings.cod_cities_csv,
    ]
    optional = [
        settings.tenants_csv,
        settings.ally_points_csv,
        settings.hubs_csv,
        settings.transportistas_carga_csv,
        settings.camiones_carga_csv,
        settings.tarifas_carga_mudanza_csv,
    ]
    missing = [str(p.name) for p in required if not p.exists()]
    missing_optional = [str(p.name) for p in optional if not p.exists()]
    warnings: list[str] = []

    zones = load_zones()
    tariffs = load_tariffs()
    cargo_tariffs = load_tarifas_carga_mudanza()
    cod_rows = load_cod_cities()
    cargo_drivers = load_transportistas_carga()
    config = load_config() or {}
    business = dict(config.get('business') or {})

    blank_cargo = [
        row.get('tarifa_id')
        for row in cargo_tariffs
        if row and any(row.values()) and all((_float(row.get(k), 0) == 0) for k in ['base_RD$', 'tarifa_km_RD$', 'tarifa_piso_RD$', 'tarifa_hora_espera_RD$', 'tarifa_ayudante_extra_RD$', 'minimo_RD$'])
    ]
    if blank_cargo:
        warnings.append(f'TARIFAS_CARGA_MUDANZA con montos vacíos: {", ".join(str(x) for x in blank_cargo[:5])}')

    if cod_rows and any((row.get('cod_habilitado') in (None, '')) for row in cod_rows if row.get('ciudad')):
        warnings.append('COD_CIUDADES usa filas sin cod_habilitado; el core las interpretará como ciudades habilitadas por lista.')

    zone_dupes = _duplicate_values(zones, 'code')
    tariff_dupes = _duplicate_values(tariffs, 'tariff_id')
    cargo_tariff_dupes = _duplicate_values(cargo_tariffs, 'tarifa_id')
    cargo_driver_dupes = _duplicate_values(cargo_drivers, 'transportista_carga_id')
    if zone_dupes:
        warnings.append(f'ZONAS con códigos duplicados: {", ".join(zone_dupes[:5])}')
    if tariff_dupes:
        warnings.append(f'TARIFAS_ZONAxZONA con tarifa_id duplicados: {", ".join(tariff_dupes[:5])}')
    if cargo_tariff_dupes:
        warnings.append(f'TARIFAS_CARGA_MUDANZA con tarifa_id duplicados: {", ".join(cargo_tariff_dupes[:5])}')
    if cargo_driver_dupes:
        warnings.append(f'TRANSPORTISTAS_CARGA con IDs duplicados: {", ".join(cargo_driver_dupes[:5])}')

    if not _txt(business.get('rnc')):
        warnings.append('CONFIG business.rnc está vacío; la proforma saldrá sin RNC.')
    if not _txt(business.get('address')):
        warnings.append('CONFIG business.address está vacío; la proforma saldrá sin dirección comercial.')
    if not _txt(business.get('phone')) and not _txt(business.get('support_whatsapp')):
        warnings.append('CONFIG business.phone/support_whatsapp está vacío; faltará contacto comercial en proforma.')
    if settings.admin_token == 'changeme':
        warnings.append('ADMIN_TOKEN sigue con valor por defecto; cámbialo antes de producción.')
    if settings.auth_return_dev_otp and settings.env == 'production':
        warnings.append('AUTH_RETURN_DEV_OTP está activo en producción; el OTP de desarrollo no debe exponerse.')
    elif settings.auth_return_dev_otp:
        warnings.append('AUTH_RETURN_DEV_OTP está activo; úsalo solo en desarrollo controlado.')

    return {
        'ok': not missing,
        'missing': missing,
        'missing_optional': missing_optional,
        'warnings': warnings,
        'stats': {
            'zones': len(zones),
            'delivery_tariffs': len(tariffs),
            'cargo_tariffs': len(cargo_tariffs),
            'cod_cities': len([row for row in cod_rows if _txt(row.get('ciudad'))]),
            'cargo_transportistas': len(cargo_drivers),
            'blank_cargo_tariffs': len(blank_cargo),
        },
        'config_checks': {
            'company_name': _txt(business.get('company_name')),
            'has_rnc': bool(_txt(business.get('rnc'))),
            'has_address': bool(_txt(business.get('address'))),
            'has_phone': bool(_txt(business.get('phone')) or _txt(business.get('support_whatsapp'))),
        },
    }
