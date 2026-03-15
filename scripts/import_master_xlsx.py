from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / 'data_live'

SHEET_MAP = {
    'ALIASES': 'aliases.csv',
    'ZONAS_OPERATIVAS_TEMPLATE': 'zones.csv',
    'TARIFAS_ZONAxZONA': 'tariffs.csv',
    'MENSAJEROS': 'couriers.csv',
    'COD_CIUDADES': 'cod_cities.csv',
    'TENANTS': 'tenants.csv',
    'PUNTOS_ALIADOS': 'ally_points.csv',
    'HUBS': 'hubs.csv',
    'TRANSPORTISTAS': 'transportistas.csv',
    'ROUTING_RULES': 'routing_rules.csv',
    'DIRECCIONES_VALIDAS': 'direcciones_validas.csv',
    'UBICACIONES_HUB': 'hub_locations.csv',
    'TARIFAS_STORAGE': 'storage_tariffs.csv',
    'CLIENTES_STORAGE': 'storage_clients.csv',
    'PRODUCTOS_STORAGE': 'storage_products.csv',
    'TRANSPORTISTAS_CARGA': 'transportistas_carga.csv',
    'CAMIONES_CARGA': 'camiones_carga.csv',
    'TARIFAS_CARGA_MUDANZA': 'tarifas_carga_mudanza.csv',
}

LEGACY_ROUTE_DEFAULTS = [
    ['rule_id', 'ciudad_origen', 'zona_origen', 'ciudad_destino', 'zona_destino', 'transportista_id', 'prioridad', 'servicio', 'activo', 'observaciones'],
    ['RR-001', 'SANTIAGO', '*', 'SANTIAGO', '*', 'T-OWN-001', '1', 'LOCAL', 'SI', 'Regla por defecto para entregas locales dentro de Santiago.'],
]

LEGACY_TRANSPORT_DEFAULTS = [
    ['transportista_id', 'nombre', 'tipo', 'whatsapp', 'ciudad_base', 'cobertura', 'prioridad', 'activo', 'notas'],
    ['T-OWN-001', 'IceysPack Propio', 'PROPIO', '', 'SANTIAGO', 'LOCAL SANTIAGO', '1', 'SI', 'Ruta propia prioritaria para el piloto.'],
    ['T-ALLY-001', 'Aliado Externo (template)', 'ALIADO', '', 'SANTIAGO', 'APOYO / SOBRECARGA', '9', 'NO', 'Activar cuando haga falta respaldo o sobrecapacidad.'],
]


def export_sheet(ws, out_path: Path) -> list[list[str]]:
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(c) if c is not None else '' for c in rows[0]]
    with out_path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows[1:]:
            writer.writerow(list(row))
    return rows


def _safe_text(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _parse_bool(value: Any) -> Any:
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {'true', '1', 'yes', 'si', 'sí', 'on'}:
            return True
        if lowered in {'false', '0', 'no', 'off'}:
            return False
    return value


def _config_from_workbook(wb) -> dict[str, Any]:
    config: dict[str, Any] = {
        'business': {
            'company_name': 'IceysPack',
            'agent_name': 'IceysPack',
            'contact_email': 'operaciones@iceyspack.com',
            'support_whatsapp': '+18090000000',
        },
        'defaults': {
            'city': 'SANTIAGO',
            'fallback_price': 250,
        },
        'pricing': {
            'fee_plataforma_pct': 20,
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
        'app': {
            'app_mvp_enabled': False,
            'customer_app_enabled': False,
            'partner_app_enabled': False,
            'push_fcm_enabled': False,
            'public_tracking_enabled': False,
        },
        'operations': {
            'workbook_name': 'IceysPack_Operaciones_Santiago_PRO.xlsx',
        },
    }

    if 'CONFIG' in wb.sheetnames:
        ws = wb['CONFIG']
        for row in ws.iter_rows(min_row=2, values_only=True):
            key = _safe_text(row[0]).lower()
            value = row[1]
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
            elif key in {'support_whatsapp', 'whatsapp_soporte', 'company_phone', 'factura_telefono'} and value:
                phone = _safe_text(value)
                config['business']['support_whatsapp'] = phone
                config['business']['phone'] = phone
            elif key in {'company_address', 'factura_direccion'} and value:
                config['business']['address'] = _safe_text(value)
            elif key in {'company_rnc', 'factura_rnc'} and value:
                config['business']['rnc'] = _safe_text(value)

    if 'PUBLIC_CONFIG' in wb.sheetnames:
        ws = wb['PUBLIC_CONFIG']
        for row in ws.iter_rows(min_row=2, values_only=True):
            key = _safe_text(row[0])
            value = row[1]
            if not key:
                continue
            config['public'][key] = _parse_bool(value)

    if 'APP_CONFIG' in wb.sheetnames:
        ws = wb['APP_CONFIG']
        for row in ws.iter_rows(min_row=4, values_only=True):
            key = _safe_text(row[0]).lower()
            value = row[1]
            if not key:
                continue
            parsed = _parse_bool(value)
            config['app'][key] = parsed
            if key in {'customer_app_enabled', 'partner_app_enabled'}:
                config['public'][key] = parsed
            elif key == 'public_tracking_enabled':
                config['public']['mobile_tracking_enabled'] = parsed

    if 'CONTROL' in wb.sheetnames:
        ws = wb['CONTROL']
        for row in ws.iter_rows(min_row=2, values_only=True):
            key = _safe_text(row[0]).lower()
            value = row[1]
            if key == 'ordenes_vivas' and value:
                config['operations']['workbook_name'] = _safe_text(value)

    return config


def _write_csv(path: Path, rows: list[list[Any]]) -> None:
    with path.open('w', encoding='utf-8', newline='') as f:
        csv.writer(f).writerows(rows)


def _write_default_transportistas() -> None:
    _write_csv(DATA_DIR / 'transportistas.csv', LEGACY_TRANSPORT_DEFAULTS)


def _write_default_routing_rules() -> None:
    _write_csv(DATA_DIR / 'routing_rules.csv', LEGACY_ROUTE_DEFAULTS)


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python scripts/import_master_xlsx.py <path_to_master.xlsx>')
    xlsx_path = Path(sys.argv[1])
    if not xlsx_path.exists():
        raise SystemExit(f'File not found: {xlsx_path}')

    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    for sheet_name, filename in SHEET_MAP.items():
        if sheet_name not in wb.sheetnames:
            print(f'Skipping missing sheet: {sheet_name}')
            continue
        export_sheet(wb[sheet_name], DATA_DIR / filename)
        print(f'Exported {sheet_name} -> {filename}')

    config = _config_from_workbook(wb)
    (DATA_DIR / 'config.json').write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Wrote data_live/config.json')

    if not (DATA_DIR / 'transportistas.csv').exists():
        _write_default_transportistas()
        print('Wrote default data_live/transportistas.csv')
    if not (DATA_DIR / 'routing_rules.csv').exists():
        _write_default_routing_rules()
        print('Wrote default data_live/routing_rules.csv')


if __name__ == '__main__':
    main()
