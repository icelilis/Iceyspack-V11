from __future__ import annotations

import csv
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.settings import get_settings
from app.integrations.google_sheets import GoogleSheetsUnavailable, clear_caches as clear_google_sheets_caches, worksheet_records
from app.utils.runtime_logging import log_runtime_error

SETTINGS = get_settings()

MASTER_WORKSHEET_MAP = {
    'aliases.csv': 'ALIASES',
    'zones.csv': 'ZONAS_OPERATIVAS_TEMPLATE',
    'tariffs.csv': 'TARIFAS_ZONAxZONA',
    'couriers.csv': 'MENSAJEROS',
    'transportistas.csv': 'TRANSPORTISTAS',
    'routing_rules.csv': 'ROUTING_RULES',
    'cod_cities.csv': 'COD_CIUDADES',
    'tenants.csv': 'TENANTS',
    'ally_points.csv': 'PUNTOS_ALIADOS',
    'hubs.csv': 'HUBS',
    'direcciones_validas.csv': 'DIRECCIONES_VALIDAS',
    'hub_locations.csv': 'UBICACIONES_HUB',
    'storage_tariffs.csv': 'TARIFAS_STORAGE',
    'storage_clients.csv': 'CLIENTES_STORAGE',
    'storage_products.csv': 'PRODUCTOS_STORAGE',
    'transportistas_carga.csv': 'TRANSPORTISTAS_CARGA',
    'camiones_carga.csv': 'CAMIONES_CARGA',
    'tarifas_carga_mudanza.csv': 'TARIFAS_CARGA_MUDANZA',
}


def _read_csv(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def _master_records(filename: str) -> list[dict[str, Any]]:
    use_sheets = SETTINGS.google_sheets_enabled and SETTINGS.google_sheets_master_id
    if use_sheets:
        worksheet_name = MASTER_WORKSHEET_MAP.get(filename)
        if worksheet_name:
            try:
                return worksheet_records(SETTINGS.google_sheets_master_id, worksheet_name)
            except GoogleSheetsUnavailable as exc:
                log_runtime_error('google_sheets_master_unavailable', exc, {'worksheet': worksheet_name, 'filename': filename}, channel='data_loader')
            except Exception as exc:
                log_runtime_error('google_sheets_master_read_failed', exc, {'worksheet': worksheet_name, 'filename': filename}, channel='data_loader')
    path_map = {
        'aliases.csv': SETTINGS.aliases_csv,
        'zones.csv': SETTINGS.zones_csv,
        'tariffs.csv': SETTINGS.tariffs_csv,
        'couriers.csv': SETTINGS.couriers_csv,
        'transportistas.csv': SETTINGS.transportistas_csv,
        'routing_rules.csv': SETTINGS.routing_rules_csv,
        'cod_cities.csv': SETTINGS.cod_cities_csv,
        'tenants.csv': SETTINGS.tenants_csv,
        'ally_points.csv': SETTINGS.ally_points_csv,
        'hubs.csv': SETTINGS.hubs_csv,
        'direcciones_validas.csv': SETTINGS.direcciones_validas_csv,
        'hub_locations.csv': SETTINGS.hub_locations_csv,
        'storage_tariffs.csv': SETTINGS.storage_tariffs_csv,
        'storage_clients.csv': SETTINGS.storage_clients_csv,
        'storage_products.csv': SETTINGS.storage_products_csv,
        'transportistas_carga.csv': SETTINGS.transportistas_carga_csv,
        'camiones_carga.csv': SETTINGS.camiones_carga_csv,
        'tarifas_carga_mudanza.csv': SETTINGS.tarifas_carga_mudanza_csv,
    }
    return _read_csv(path_map[filename])


@lru_cache(maxsize=1)
def load_aliases() -> list[dict[str, Any]]:
    return _master_records('aliases.csv')


@lru_cache(maxsize=1)
def load_zones() -> list[dict[str, Any]]:
    return _master_records('zones.csv')


@lru_cache(maxsize=1)
def load_tariffs() -> list[dict[str, Any]]:
    return _master_records('tariffs.csv')


@lru_cache(maxsize=1)
def load_couriers() -> list[dict[str, Any]]:
    return _master_records('couriers.csv')


@lru_cache(maxsize=1)
def load_transportistas() -> list[dict[str, Any]]:
    return _master_records('transportistas.csv')


@lru_cache(maxsize=1)
def load_routing_rules() -> list[dict[str, Any]]:
    return _master_records('routing_rules.csv')


@lru_cache(maxsize=1)
def load_cod_cities() -> list[dict[str, Any]]:
    return _master_records('cod_cities.csv')


@lru_cache(maxsize=1)
def load_tenants() -> list[dict[str, Any]]:
    return _master_records('tenants.csv')


@lru_cache(maxsize=1)
def load_ally_points() -> list[dict[str, Any]]:
    return _master_records('ally_points.csv')


@lru_cache(maxsize=1)
def load_hubs() -> list[dict[str, Any]]:
    return _master_records('hubs.csv')


@lru_cache(maxsize=1)
def load_direcciones_validas() -> list[dict[str, Any]]:
    return _master_records('direcciones_validas.csv')


@lru_cache(maxsize=1)
def load_hub_locations() -> list[dict[str, Any]]:
    return _master_records('hub_locations.csv')


@lru_cache(maxsize=1)
def load_storage_tariffs() -> list[dict[str, Any]]:
    return _master_records('storage_tariffs.csv')


@lru_cache(maxsize=1)
def load_storage_clients() -> list[dict[str, Any]]:
    return _master_records('storage_clients.csv')


@lru_cache(maxsize=1)
def load_storage_products() -> list[dict[str, Any]]:
    return _master_records('storage_products.csv')


@lru_cache(maxsize=1)
def load_transportistas_carga() -> list[dict[str, Any]]:
    return _master_records('transportistas_carga.csv')


@lru_cache(maxsize=1)
def load_camiones_carga() -> list[dict[str, Any]]:
    return _master_records('camiones_carga.csv')


@lru_cache(maxsize=1)
def load_tarifas_carga_mudanza() -> list[dict[str, Any]]:
    return _master_records('tarifas_carga_mudanza.csv')


def _safe_text(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _load_config_from_google_sheets() -> dict[str, Any]:
    config: dict[str, Any] = {
        'business': {
            'company_name': 'IceysPack',
            'agent_name': 'IceysPack',
            'contact_email': 'operaciones@iceyspack.com',
            'support_whatsapp': '+18090000000',
            'phone': '+18090000000',
            'address': '',
            'rnc': '',
        },
        'defaults': {
            'city': 'SANTIAGO',
            'fallback_price': 250,
        },
        'pricing': {
            'fee_plataforma_pct': 20,
            'invoice_itbis_pct': 0,
        },
        'channels': {
            'website_enabled': True,
            'whatsapp_meta_enabled': True,
            'instagram_enabled': False,
        },
        'public': {
            'tracking_enabled': True,
            'coverage_api_enabled': True,
            'public_quote_enabled': False,
            'website_source_name': 'website',
        },
        'operations': {
            'workbook_name': 'IceysPack_Operaciones_Santiago_PRO.xlsx',
        },
    }
    sid = SETTINGS.google_sheets_master_id
    config_rows = worksheet_records(sid, 'CONFIG') if sid else []
    for row in config_rows:
        key = _safe_text(row.get('key') or row.get('clave')).lower()
        value = row.get('value') if row.get('value') not in (None, '') else row.get('valor')
        if not key:
            continue
        if key in {'ciudad_activa', 'default_city'} and value:
            config['defaults']['city'] = _safe_text(value).upper()
        elif key in {'precio_minimo', 'price_fallback', 'fallback_price'} and value is not None:
            try:
                config['defaults']['fallback_price'] = int(float(value))
            except Exception:
                pass
        elif key in {'comision_base', 'fee_plataforma_pct'} and value is not None:
            try:
                raw = float(value)
                config['pricing']['fee_plataforma_pct'] = raw * 100 if raw <= 1 else raw
            except Exception:
                pass
        elif key in {'company_name', 'factura_emisor_nombre'} and value:
            config['business']['company_name'] = _safe_text(value)
        elif key in {'contact_email', 'factura_email'} and value:
            config['business']['contact_email'] = _safe_text(value)
        elif key in {'support_whatsapp', 'whatsapp_soporte'} and value:
            config['business']['support_whatsapp'] = _safe_text(value)
            config['business']['phone'] = _safe_text(value)
        elif key in {'factura_telefono', 'company_phone', 'phone'} and value:
            config['business']['phone'] = _safe_text(value)
        elif key in {'factura_direccion', 'company_address', 'address'} and value:
            config['business']['address'] = _safe_text(value)
        elif key in {'factura_rnc', 'company_rnc', 'rnc', 'tax_id'} and value:
            config['business']['rnc'] = _safe_text(value)
        elif key in {'invoice_itbis_pct', 'itbis_pct'} and value is not None:
            try:
                raw = float(value)
                config['pricing']['invoice_itbis_pct'] = raw if raw <= 1 else raw / 100.0
            except Exception:
                pass

    for row in (worksheet_records(sid, 'PUBLIC_CONFIG') if sid else []):
        key = _safe_text(row.get('key') or row.get('clave'))
        value = row.get('value') if row.get('value') not in (None, '') else row.get('valor')
        if not key:
            continue
        if isinstance(value, str) and value.strip().lower() in {'true', 'false'}:
            parsed: Any = value.strip().lower() == 'true'
        else:
            parsed = value
        config['public'][key] = parsed

    for row in (worksheet_records(sid, 'CONTROL') if sid else []):
        key = _safe_text(row.get('key') or row.get('clave')).lower()
        value = row.get('value') if row.get('value') not in (None, '') else row.get('valor')
        if key == 'ordenes_vivas' and value:
            config['operations']['workbook_name'] = _safe_text(value)

    return config


@lru_cache(maxsize=1)
def load_config() -> dict[str, Any]:
    if SETTINGS.google_sheets_enabled and SETTINGS.google_sheets_master_id:
        try:
            return _load_config_from_google_sheets()
        except GoogleSheetsUnavailable as exc:
            log_runtime_error('google_sheets_config_unavailable', exc, channel='data_loader')
        except Exception as exc:
            log_runtime_error('google_sheets_config_failed', exc, channel='data_loader')
    if not SETTINGS.config_json.exists():
        return {}
    with SETTINGS.config_json.open('r', encoding='utf-8') as f:
        config = json.load(f)
    business = config.setdefault('business', {})
    business.setdefault('phone', business.get('support_whatsapp', ''))
    business.setdefault('address', '')
    business.setdefault('rnc', '')
    pricing = config.setdefault('pricing', {})
    pricing.setdefault('invoice_itbis_pct', 0)
    return config


def load_tenant(tenant_id: str | None) -> dict[str, Any] | None:
    wanted = (tenant_id or '').strip().upper()
    if not wanted:
        return None
    for row in load_tenants():
        if str(row.get('tenant_id') or '').strip().upper() == wanted:
            return row
    return None


def fallback_price() -> int:
    config = load_config()
    value = config.get('defaults', {}).get('fallback_price') or config.get('pricing', {}).get('fallback_price') or 250
    try:
        return int(float(value))
    except Exception:
        return 250


def default_fee_pct() -> float:
    config = load_config()
    raw = config.get('pricing', {}).get('fee_plataforma_pct') or config.get('defaults', {}).get('fee_plataforma_pct') or 20
    try:
        return float(raw)
    except Exception:
        return 20.0


def reset_caches() -> None:
    for fn in [
        load_aliases,
        load_zones,
        load_tariffs,
        load_couriers,
        load_transportistas,
        load_routing_rules,
        load_cod_cities,
        load_tenants,
        load_ally_points,
        load_hubs,
        load_direcciones_validas,
        load_hub_locations,
        load_storage_tariffs,
        load_storage_clients,
        load_storage_products,
        load_transportistas_carga,
        load_camiones_carga,
        load_tarifas_carga_mudanza,
        load_config,
    ]:
        try:
            fn.cache_clear()
        except Exception as exc:
            log_runtime_error('reset_cache_failed', exc, {'function': getattr(fn, '__name__', 'unknown')}, channel='data_loader')
    try:
        clear_google_sheets_caches()
    except Exception as exc:
        log_runtime_error('reset_google_sheets_cache_failed', exc, channel='data_loader')
