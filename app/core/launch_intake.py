from __future__ import annotations

from typing import Any
from datetime import datetime, timezone
import json
import csv
from copy import deepcopy

from app.data.loaders import load_config
from app.settings import get_settings


def _txt(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _lower(value: Any) -> str:
    return _txt(value).lower()


def _int(value: Any, default: int) -> int:
    try:
        return int(float(value))
    except Exception:
        return default


def _service_aliases() -> dict[str, str]:
    return {
        'dispatch': 'dispatch',
        'carga': 'dispatch',
        'carga pesada': 'dispatch',
        'mudanza': 'dispatch',
        'delivery': 'delivery',
        'ultima milla': 'delivery',
        'última milla': 'delivery',
        'reparto': 'delivery',
        'fulfillment': 'fulfillment',
        'storage': 'storage',
        'storage modular': 'storage',
        'almacenamiento': 'storage',
        'fulfillment / storage modular': 'fulfillment',
        'logística ecommerce': 'ecommerce',
        'logistica ecommerce': 'ecommerce',
        'ecommerce': 'ecommerce',
        'hub': 'hub_network',
        'red de hubs / apoyo operativo': 'hub_network',
        'operación híbrida': 'hybrid_ops',
        'operacion hibrida': 'hybrid_ops',
        'contacto': 'contact',
        'soporte': 'support',
    }


def normalize_service(value: Any) -> str:
    raw = _lower(value)
    if not raw:
        return 'generic'
    aliases = _service_aliases()
    if raw in aliases:
        return aliases[raw]
    for key, normalized in aliases.items():
        if key in raw:
            return normalized
    return raw.replace(' ', '_')


def _default_capacity() -> dict[str, Any]:
    return {
        'delivery_daily_soft_cap': 50,
        'dispatch_daily_soft_cap': 12,
        'storage_new_clients_weekly_cap': 5,
        'fulfillment_new_clients_weekly_cap': 4,
        'commercial_callbacks_daily_cap': 10,
    }


def _default_funnel() -> dict[str, Any]:
    return {
        'enabled': True,
        'mode': 'controlled_launch',
        'default_campaign': 'DELIVERY_ULTIMA_MILLA',
        'campaigns': [
            {
                'code': 'DISPATCH_SCL_STI',
                'label': 'Dispatch Santiago ↔ Santo Domingo',
                'service': 'dispatch',
                'entrypoint': 'transport_request',
                'active': True,
                'cta': 'Solicitar cotización de carga',
                'target_page': 'negocios.html#cotizar-transporte',
                'audience': 'negocios, importadores, suplidores, carga comercial',
                'hero_title': 'Carga comercial y rutas especiales por red privada',
                'hero_subtitle': 'Ideal para traslados entre Santiago y Santo Domingo con validación, clasificación y seguimiento controlado.',
                'problem': 'Necesitas mover mercancía entre ciudades sin depender de una coordinación manual improvisada.',
                'features': ['camiones filtrados', 'cotización controlada', 'seguimiento del caso'],
                'allowed_stages': ['FASE_1', 'FASE_2'],
                'activation_rules': {
                    'allowed_verticals': ['importacion', 'retail', 'generic'],
                    'allowed_client_tiers': ['pyme', 'cuenta_clave', 'enterprise'],
                    'allowed_channels': ['website', 'whatsapp', 'app'],
                    'preferred_cities': ['Santiago', 'Santo Domingo'],
                    'min_monthly_volume': 8,
                },
            },
            {
                'code': 'DELIVERY_ULTIMA_MILLA',
                'label': 'Delivery / última milla',
                'service': 'delivery',
                'entrypoint': 'order_quote',
                'active': True,
                'cta': 'Cotizar y crear solicitud',
                'target_page': 'solicitar.html',
                'audience': 'clientes, tiendas y negocios con entregas urbanas',
                'hero_title': 'Entrega urbana conectada al mismo core operativo',
                'hero_subtitle': 'Solicitud rápida, tracking y soporte desde el primer contacto.',
                'problem': 'Necesitas salir a repartir sin perder control de estado, COD y seguimiento.',
                'features': ['tarifa estimada', 'tracking', 'flujo rápido'],
                'allowed_stages': ['FASE_1', 'FASE_2'],
                'activation_rules': {
                    'allowed_verticals': ['ecommerce', 'retail', 'generic'],
                    'allowed_client_tiers': ['prospect', 'pyme', 'cuenta_clave', 'enterprise'],
                    'allowed_channels': ['website', 'whatsapp', 'app'],
                },
            },
            {
                'code': 'STORAGE_HUBS',
                'label': 'Storage modular / hubs',
                'service': 'storage',
                'entrypoint': 'commercial_callback',
                'active': True,
                'cta': 'Solicitar diagnóstico operativo',
                'target_page': 'negocios.html#propuesta-operativa',
                'audience': 'negocios con inventario pequeño o mediano',
                'hero_title': 'Set, estación, rack y hub: storage que sí se entiende',
                'hero_subtitle': 'Inventario ordenado, visibilidad y salida rápida sin alquilar un almacén tradicional.',
                'problem': 'Tienes inventario desordenado o sin sistema de preparación y despacho.',
                'features': ['set/estación/rack', 'movimientos', 'hubs aliados'],
                'allowed_stages': ['FASE_1', 'FASE_2', 'FASE_3'],
                'activation_rules': {
                    'allowed_verticals': ['ecommerce', 'retail', 'importacion', 'generic'],
                    'allowed_client_tiers': ['pyme', 'cuenta_clave', 'enterprise'],
                    'allowed_channels': ['website', 'whatsapp', 'app'],
                    'min_monthly_volume': 10,
                },
            },
            {
                'code': 'FULFILLMENT_ECOM',
                'label': 'Fulfillment ecommerce',
                'service': 'fulfillment',
                'entrypoint': 'commercial_callback',
                'active': True,
                'cta': 'Solicitar propuesta',
                'target_page': 'negocios.html#propuesta-operativa',
                'audience': 'ecommerce, importadores y negocios con pedidos recurrentes',
                'hero_title': 'Fulfillment y preparación de pedidos por fases',
                'hero_subtitle': 'Recibimos, organizamos, preparamos y despachamos sobre la misma plataforma logística.',
                'problem': 'Tus pedidos crecen y el negocio ya no puede sostener la operación manual.',
                'features': ['picking', 'despacho', 'última milla'],
                'allowed_stages': ['FASE_1', 'FASE_2', 'FASE_3'],
                'activation_rules': {
                    'allowed_verticals': ['ecommerce'],
                    'allowed_client_tiers': ['pyme', 'cuenta_clave', 'enterprise'],
                    'allowed_channels': ['website', 'whatsapp', 'app'],
                    'min_monthly_volume': 40,
                },
            },
        ],
        'verticals': [
            {
                'key': 'ecommerce',
                'label': 'Ecommerce',
                'headline': 'Pedidos, picking y despacho en la misma base',
                'services': ['fulfillment', 'delivery', 'storage'],
                'recommended_campaign': 'FULFILLMENT_ECOM',
            },
            {
                'key': 'retail',
                'label': 'Retail / tienda',
                'headline': 'Inventario ordenado y entregas urbanas sin estructura pesada',
                'services': ['storage', 'delivery'],
                'recommended_campaign': 'DELIVERY_ULTIMA_MILLA',
            },
            {
                'key': 'importacion',
                'label': 'Importación / suplidos',
                'headline': 'Carga, staging y hub para mover mercancía entre ciudades',
                'services': ['dispatch', 'storage', 'hub_network'],
                'recommended_campaign': 'DISPATCH_SCL_STI',
            },
            {
                'key': 'generic',
                'label': 'General / exploratorio',
                'headline': 'Diagnóstico inicial para enrutar el caso correcto',
                'services': ['delivery', 'dispatch', 'storage'],
                'recommended_campaign': 'DELIVERY_ULTIMA_MILLA',
            },
        ],
    }


def _default_controls() -> dict[str, Any]:
    return {
        'active_shift': 'standard',
        'shifts': {
            'standard': {
                'label': 'Turno estándar',
                'service_multipliers': {'delivery': 1.0, 'dispatch': 1.0, 'storage': 1.0, 'fulfillment': 1.0, 'callbacks': 1.0, 'network_onboarding': 1.0},
            },
            'peak': {
                'label': 'Turno reforzado',
                'service_multipliers': {'delivery': 1.3, 'dispatch': 1.25, 'storage': 1.1, 'fulfillment': 1.15, 'callbacks': 1.0, 'network_onboarding': 1.0},
            },
            'conservative': {
                'label': 'Turno conservador',
                'service_multipliers': {'delivery': 0.7, 'dispatch': 0.75, 'storage': 0.8, 'fulfillment': 0.8, 'callbacks': 0.7, 'network_onboarding': 1.0},
            },
        },
        'service_overrides': {},
        'campaign_overrides': {},
    }


def _merge_controls(raw: dict[str, Any] | None) -> dict[str, Any]:
    base = _default_controls()
    raw = raw or {}
    merged = {**base, **raw}
    merged_shifts = dict(base.get('shifts') or {})
    for code, row in (raw.get('shifts') or {}).items():
        prev = merged_shifts.get(code) or {}
        multipliers = {**(prev.get('service_multipliers') or {}), **(row.get('service_multipliers') or {})}
        merged_shifts[code] = {**prev, **row, 'service_multipliers': multipliers}
    merged['shifts'] = merged_shifts
    merged['service_overrides'] = raw.get('service_overrides') or base.get('service_overrides') or {}
    merged['campaign_overrides'] = raw.get('campaign_overrides') or base.get('campaign_overrides') or {}
    active_shift = _txt(raw.get('active_shift')) or _txt(base.get('active_shift')) or 'standard'
    if active_shift not in merged_shifts:
        active_shift = 'standard'
    merged['active_shift'] = active_shift
    return merged


def _merge_funnel(funnel: dict[str, Any] | None) -> dict[str, Any]:
    base = _default_funnel()
    raw = funnel or {}
    merged = {**base, **raw}

    base_campaigns = {row.get('code') or row.get('service'): row for row in base.get('campaigns', [])}
    merged_campaigns: list[dict[str, Any]] = []
    for row in raw.get('campaigns') or base.get('campaigns', []):
        key = row.get('code') or row.get('service')
        merged_campaigns.append({**base_campaigns.get(key, {}), **row})
    if not merged_campaigns:
        merged_campaigns = base.get('campaigns', [])
    merged['campaigns'] = merged_campaigns
    merged['verticals'] = raw.get('verticals') or base.get('verticals') or []
    merged['default_campaign'] = _txt(raw.get('default_campaign')) or _txt(base.get('default_campaign'))
    return merged


def _load_hubs_rows() -> list[dict[str, Any]]:
    try:
        settings = get_settings()
        if not settings.hubs_csv.exists():
            return []
        with settings.hubs_csv.open('r', encoding='utf-8') as fh:
            return [row for row in csv.DictReader(fh) if any(_txt(v) for v in row.values())]
    except Exception:
        return []


def _corridor_defaults(config: dict[str, Any]) -> list[dict[str, Any]]:
    network = config.get('network') or {}
    primary = _txt(network.get('primary_corridor')) or 'Santiago ↔ Santo Domingo'
    active_hubs = network.get('active_hubs') or ['Santiago', 'Santo Domingo']
    if not isinstance(active_hubs, list):
        active_hubs = ['Santiago', 'Santo Domingo']
    cities = [str(v) for v in active_hubs]
    defaults = [{
        'code': 'PRIMARY',
        'label': primary,
        'cities': cities[:2] if len(cities) >= 2 else cities,
        'active': True,
        'services': ['dispatch', 'delivery'],
    }]
    for city in cities[:2]:
        defaults.append({
            'code': f'LOCAL_{city.upper().replace(" ", "_")}',
            'label': f'{city} urbano',
            'cities': [city],
            'active': True,
            'services': ['delivery', 'storage', 'fulfillment'],
        })
    return defaults


def _hub_defaults(config: dict[str, Any]) -> list[dict[str, Any]]:
    rows = _load_hubs_rows()
    if rows:
        return [
            {
                'code': _txt(row.get('hub_id')),
                'label': _txt(row.get('nombre')) or _txt(row.get('hub_id')),
                'city': (_txt(row.get('ciudad')) or '').title(),
                'active': _lower(row.get('activo')) in {'si', 'sí', '1', 'true', 'activo'},
            }
            for row in rows if _txt(row.get('hub_id'))
        ]
    active_hubs = (config.get('network') or {}).get('active_hubs') or ['Santiago', 'Santo Domingo']
    return [
        {'code': f'HUB-{str(city).upper()[:3]}-01', 'label': f'Hub {city}', 'city': str(city), 'active': True}
        for city in active_hubs
    ]




def _default_playbooks() -> dict[str, Any]:
    return {
        'default_owner_by_queue': {
            'ops_delivery': 'ops_delivery',
            'ops_dispatch': 'ops_dispatch',
            'sales_ops': 'sales_ops',
            'network_onboarding': 'network_ops',
            'support': 'support',
        },
        'playbooks': {
            'delivery_standard': {
                'label': 'Delivery estándar',
                'when': {'services': ['delivery']},
                'steps': ['Validar dirección y ventana.', 'Confirmar tarifa/COD.', 'Mover a salida del día o próxima ventana.'],
            },
            'dispatch_priority': {
                'label': 'Dispatch prioritario',
                'when': {'services': ['dispatch'], 'priorities': ['alta', 'urgente']},
                'steps': ['Confirmar corredor y tipo de unidad.', 'Cotizar con red privada.', 'Asignar seguimiento hasta cierre de ruta.'],
            },
            'storage_diagnostic': {
                'label': 'Diagnóstico storage',
                'when': {'services': ['storage', 'fulfillment']},
                'steps': ['Levantar SKUs/volumen.', 'Definir set/estación/rack/hub.', 'Preparar propuesta operativa y SLA.'],
            },
            'key_account_fast_track': {
                'label': 'Fast-track cuenta clave',
                'when': {'tiers': ['cuenta_clave', 'enterprise']},
                'steps': ['Asignar dueño comercial.', 'Responder el mismo día.', 'Escalar excepción operativa si hace falta.'],
            },
            'recurrent_followup': {
                'label': 'Seguimiento recurrente',
                'when': {'recurrent': True},
                'steps': ['Revisar historial reciente.', 'Proponer siguiente paso corto.', 'Buscar repetición/upsell inmediato.'],
            },
            'waitlist_recovery': {
                'label': 'Recuperación waitlist',
                'when': {'capacity_statuses': ['soft_cap_reached']},
                'steps': ['Mover a waitlist priorizada.', 'Prometer SLA visible.', 'Reabrir cuando baje la cola o cambie el turno.'],
            },
        },
    }


def _default_launch_checklist() -> dict[str, Any]:
    return {
        'sections': [
            {
                'code': 'legal',
                'label': 'Base legal y fiscal',
                'items': [
                    {'code': 'onapi', 'label': 'Marca/nombre comercial alineado', 'owner': 'legal_admin', 'required': True, 'status': 'pending'},
                    {'code': 'dgii', 'label': 'RNC / actividad económica actualizado', 'owner': 'legal_admin', 'required': True, 'status': 'pending'},
                    {'code': 'efact', 'label': 'Ruta de facturación clara', 'owner': 'finance_ops', 'required': True, 'status': 'pending'},
                ],
            },
            {
                'code': 'operations',
                'label': 'Operación mínima',
                'items': [
                    {'code': 'network_private', 'label': 'Red privada validada', 'owner': 'ops_admin', 'required': True, 'status': 'ready'},
                    {'code': 'hubs_base', 'label': 'Hubs base definidos', 'owner': 'hub_ops', 'required': True, 'status': 'ready'},
                    {'code': 'playbooks', 'label': 'Playbooks y tablero activos', 'owner': 'sales_ops', 'required': True, 'status': 'ready'},
                ],
            },
            {
                'code': 'commercial',
                'label': 'Salida controlada',
                'items': [
                    {'code': 'campaigns', 'label': 'Campañas revisadas por etapa', 'owner': 'growth_ops', 'required': True, 'status': 'ready'},
                    {'code': 'capacity', 'label': 'Cupos y SLA visibles', 'owner': 'ops_admin', 'required': True, 'status': 'ready'},
                    {'code': 'callbacks', 'label': 'Canal de callback activo', 'owner': 'sales_ops', 'required': True, 'status': 'pending'},
                ],
            },
            {
                'code': 'tech',
                'label': 'Core y trazabilidad',
                'items': [
                    {'code': 'smoke_flow', 'label': 'Smoke flow del core OK', 'owner': 'tech_ops', 'required': True, 'status': 'ready'},
                    {'code': 'audit', 'label': 'Auditoría simple de leads disponible', 'owner': 'tech_ops', 'required': True, 'status': 'ready'},
                    {'code': 'mobile_build', 'label': 'Build móvil nativo pendiente fuera del contenedor', 'owner': 'tech_ops', 'required': False, 'status': 'blocked'},
                ],
            },
        ]
    }

def _default_qualification() -> dict[str, Any]:
    return {
        'priority_thresholds': {'baja': 0, 'media': 30, 'alta': 60, 'urgente': 90},
        'vertical_profiles': {
            'generic': {'label': 'General', 'weight': 0, 'priority_boost_services': {}},
            'retail': {'label': 'Retail / tienda', 'weight': 12, 'priority_boost_services': {'delivery': 6, 'storage': 6}},
            'ecommerce': {'label': 'Ecommerce', 'weight': 22, 'priority_boost_services': {'fulfillment': 14, 'delivery': 10, 'storage': 6}},
            'importacion': {'label': 'Importación / suplidos', 'weight': 18, 'priority_boost_services': {'dispatch': 12, 'storage': 8}},
        },
        'client_tiers': {
            'prospect': {'label': 'Prospecto', 'weight': 0, 'min_monthly_volume': 0},
            'pyme': {'label': 'PYME operativa', 'weight': 10, 'min_monthly_volume': 20},
            'cuenta_clave': {'label': 'Cuenta clave', 'weight': 22, 'min_monthly_volume': 80},
            'enterprise': {'label': 'Enterprise', 'weight': 34, 'min_monthly_volume': 200},
        },
        'account_rules': {
            'recurrent_leads_threshold': 2,
            'existing_orders_threshold': 1,
            'key_account_orders_threshold': 4,
            'enterprise_orders_threshold': 12,
            'repeat_contact_priority_boost': 8,
            'existing_customer_priority_boost': 10,
            'recurrent_customer_priority_boost': 14,
            'cuenta_clave_priority_boost': 18,
            'enterprise_priority_boost': 26,
        },
        'service_slots': {
            'delivery': [
                {'code': 'delivery_express', 'label': 'Express hoy', 'priority_levels': ['urgente'], 'sla_hours': 1, 'window_label': 'Hoy · express'},
                {'code': 'delivery_same_day', 'label': 'Mismo día', 'priority_levels': ['alta', 'urgente'], 'sla_hours': 2, 'window_label': 'Hoy'},
                {'code': 'delivery_next_window', 'label': 'Próxima ventana', 'priority_levels': ['media', 'alta', 'urgente'], 'sla_hours': 6, 'window_label': 'Próxima ventana'},
                {'code': 'delivery_backlog', 'label': 'Lista de espera', 'priority_levels': ['baja', 'media', 'alta', 'urgente'], 'sla_hours': 12, 'window_label': 'Lista de espera'},
            ],
            'dispatch': [
                {'code': 'dispatch_priority', 'label': 'Ruta prioritaria', 'priority_levels': ['alta', 'urgente'], 'sla_hours': 4, 'window_label': 'Hoy / prioritaria'},
                {'code': 'dispatch_review', 'label': 'Revisión operativa', 'priority_levels': ['media', 'alta', 'urgente'], 'sla_hours': 8, 'window_label': 'Revisión de hoy'},
                {'code': 'dispatch_waitlist', 'label': 'Lista de espera', 'priority_levels': ['baja', 'media', 'alta', 'urgente'], 'sla_hours': 24, 'window_label': 'Lista de espera'},
            ],
            'storage': [
                {'code': 'storage_diagnostic', 'label': 'Diagnóstico operativo', 'priority_levels': ['media', 'alta', 'urgente'], 'sla_hours': 6, 'window_label': 'Diagnóstico hoy'},
                {'code': 'storage_followup', 'label': 'Seguimiento comercial', 'priority_levels': ['baja', 'media', 'alta', 'urgente'], 'sla_hours': 24, 'window_label': 'Seguimiento'},
            ],
            'fulfillment': [
                {'code': 'fulfillment_priority', 'label': 'Arquitectura prioritaria', 'priority_levels': ['alta', 'urgente'], 'sla_hours': 6, 'window_label': 'Diagnóstico prioritario'},
                {'code': 'fulfillment_diagnostic', 'label': 'Diagnóstico operativo', 'priority_levels': ['media', 'alta', 'urgente'], 'sla_hours': 12, 'window_label': 'Diagnóstico hoy'},
                {'code': 'fulfillment_followup', 'label': 'Seguimiento comercial', 'priority_levels': ['baja', 'media', 'alta', 'urgente'], 'sla_hours': 24, 'window_label': 'Seguimiento'},
            ],
            'callbacks': [
                {'code': 'callback_standard', 'label': 'Callback comercial', 'priority_levels': ['baja', 'media', 'alta', 'urgente'], 'sla_hours': 8, 'window_label': 'Hoy'},
            ],
            'network_onboarding': [
                {'code': 'network_validation', 'label': 'Validación de red', 'priority_levels': ['baja', 'media', 'alta', 'urgente'], 'sla_hours': 24, 'window_label': 'En validación'},
            ],
        },
    }


def _merge_qualification(raw: dict[str, Any] | None) -> dict[str, Any]:
    base = _default_qualification()
    raw = raw or {}
    merged = {**base, **raw}
    merged['priority_thresholds'] = {**(base.get('priority_thresholds') or {}), **(raw.get('priority_thresholds') or {})}
    merged_verticals = dict(base.get('vertical_profiles') or {})
    for key, row in (raw.get('vertical_profiles') or {}).items():
        prev = merged_verticals.get(key) or {}
        merged_verticals[key] = {**prev, **row, 'priority_boost_services': {**(prev.get('priority_boost_services') or {}), **(row.get('priority_boost_services') or {})}}
    merged['vertical_profiles'] = merged_verticals
    merged_tiers = dict(base.get('client_tiers') or {})
    for key, row in (raw.get('client_tiers') or {}).items():
        prev = merged_tiers.get(key) or {}
        merged_tiers[key] = {**prev, **row}
    merged['client_tiers'] = merged_tiers
    merged['account_rules'] = {**(base.get('account_rules') or {}), **(raw.get('account_rules') or {})}
    merged_slots = dict(base.get('service_slots') or {})
    for key, rows in (raw.get('service_slots') or {}).items():
        merged_slots[key] = rows or merged_slots.get(key) or []
    merged['service_slots'] = merged_slots
    return merged


def launch_intake_config() -> dict[str, Any]:
    config = load_config() or {}
    network = config.get('network') or {}
    launch = config.get('launch') or {}
    intake = launch.get('intake') or network.get('intake') or {}
    funnel = _merge_funnel(intake.get('funnel'))
    capacity = intake.get('capacity') or _default_capacity()
    controls = _merge_controls(intake.get('controls'))
    controls['corridors'] = intake.get('corridors') or _corridor_defaults(config)
    controls['hubs'] = intake.get('hubs') or _hub_defaults(config)
    return {
        'launch_stage': _txt((config.get('launch') or {}).get('stage')) or 'FASE_1',
        'funnel': funnel,
        'capacity': capacity,
        'controls': controls,
        'qualification': _merge_qualification(intake.get('qualification')),
        'playbooks': {**_default_playbooks(), **(intake.get('playbooks') or {})},
        'checklist': intake.get('checklist') or (config.get('launch') or {}).get('checklist') or _default_launch_checklist(),
    }


def intake_catalog_payload() -> dict[str, Any]:
    data = launch_intake_config()
    funnel = data['funnel']
    controls = data.get('controls') or {}
    qualification = data.get('qualification') or {}
    launch_stage = data.get('launch_stage') or 'FASE_1'
    overrides = controls.get('campaign_overrides') or {}
    all_campaigns: list[dict[str, Any]] = []
    active_campaigns: list[dict[str, Any]] = []
    for row in (funnel.get('campaigns') or []):
        code = _txt(row.get('code')) or _txt(row.get('service'))
        override = overrides.get(code) or {}
        allowed_stages = override.get('allowed_stages') or row.get('allowed_stages') or []
        base_active = override.get('active') if 'active' in override else row.get('active', True)
        effective_active = bool(base_active and (not allowed_stages or launch_stage in allowed_stages))
        merged = {
            **row,
            **override,
            'code': code,
            'allowed_stages': allowed_stages,
            'effective_active': effective_active,
            'active_reason': _txt(override.get('reason')) or ('Etapa actual fuera del alcance de la campaña.' if base_active and allowed_stages and launch_stage not in allowed_stages else ''),
        }
        all_campaigns.append(merged)
        if effective_active:
            active_campaigns.append(merged)
    service_entrypoints = {row.get('service'): row.get('entrypoint') for row in active_campaigns if row.get('service')}
    default_campaign = _txt(funnel.get('default_campaign')) or (active_campaigns[0].get('code') if active_campaigns else '')
    if default_campaign and not any(row.get('code') == default_campaign and row.get('effective_active') for row in all_campaigns):
        default_campaign = active_campaigns[0].get('code') if active_campaigns else default_campaign
    verticals = funnel.get('verticals') or []
    active_shift = _txt(controls.get('active_shift')) or 'standard'
    shift_cfg = (controls.get('shifts') or {}).get(active_shift) or {}
    service_slots = qualification.get('service_slots') or {}
    return {
        'ok': True,
        'launch_stage': launch_stage,
        'mode': funnel.get('mode') or 'controlled_launch',
        'default_campaign': default_campaign,
        'campaigns': active_campaigns,
        'campaigns_all': all_campaigns,
        'verticals': verticals,
        'service_entrypoints': service_entrypoints,
        'capacity': data.get('capacity') or {},
        'qualification': {
            'vertical_profiles': qualification.get('vertical_profiles') or {},
            'client_tiers': qualification.get('client_tiers') or {},
            'priority_thresholds': qualification.get('priority_thresholds') or {},
            'service_slots': service_slots,
        },
        'controls': {
            'active_shift': active_shift,
            'active_shift_label': _txt(shift_cfg.get('label')) or active_shift,
            'campaign_overrides': overrides,
            'service_overrides': controls.get('service_overrides') or {},
        },
        'status_url': '/api/public/intake/status',
        'launch_note': 'Captación controlada por campañas, prioridad comercial y ruta operativa antes de abrir la red más de la cuenta.',
    }


def _capacity_limit_for(service: str, base_limit: int, controls: dict[str, Any]) -> int:
    active_shift = _txt(controls.get('active_shift')) or 'standard'
    shift_cfg = (controls.get('shifts') or {}).get(active_shift) or {}
    multipliers = shift_cfg.get('service_multipliers') or {}
    multiplier = float(multipliers.get(service, 1.0) or 1.0)
    override = (controls.get('service_overrides') or {}).get(service) or {}
    raw_limit = override.get('soft_cap_override', base_limit)
    try:
        limit = int(round(float(raw_limit) * multiplier))
    except Exception:
        limit = int(base_limit or 0)
    return max(limit, 0)


def _route_backlog_status(backlog: int, backlog_watch: int = 3, backlog_critical: int = 8) -> str:
    if backlog >= backlog_critical:
        return 'critical'
    if backlog >= backlog_watch:
        return 'watch'
    return 'stable'


def _transport_corridor_key(row: dict[str, Any]) -> str:
    origin = (_txt(row.get('origen_ciudad')) or '').title()
    dest = (_txt(row.get('destino_ciudad')) or '').title()
    return ' ↔ '.join(sorted([v for v in [origin, dest] if v]))


def _order_city(row: dict[str, Any]) -> str:
    return (_txt(row.get('city')) or _txt(row.get('dropoff_city')) or _txt(row.get('pickup_city'))).title()


def _hub_city(row: dict[str, Any]) -> str:
    return (_txt(row.get('ciudad')) or '').title()


def _extract_volume(payload: dict[str, Any]) -> int:
    keys = ['monthly_orders', 'pedidos_mes', 'pedidos al mes', 'pedidos_semanales', 'weekly_orders']
    for key in keys:
        if key in payload:
            return _int(payload.get(key), 0)
    text = ' '.join(_txt(v) for v in payload.values())
    for token in text.replace('/', ' ').replace('-', ' ').split():
        if token.isdigit():
            return int(token)
    return 0


def _extract_vertical_hint(payload: dict[str, Any]) -> str:
    for key in ['vertical', 'vertical_key', 'tipo_negocio', 'tipo de negocio', 'industry', 'business_type', 'rubro']:
        raw = _lower(payload.get(key))
        if raw:
            if 'ecom' in raw or 'tienda online' in raw:
                return 'ecommerce'
            if 'retail' in raw or 'tienda' in raw or 'farmacia' in raw or 'colmado' in raw:
                return 'retail'
            if 'import' in raw or 'suplid' in raw or 'aduana' in raw or 'carga' in raw:
                return 'importacion'
            return raw.replace(' ', '_')
    return ''


def _extract_client_tier_hint(payload: dict[str, Any]) -> str:
    for key in ['client_tier', 'tier', 'tipo_cliente', 'tipo de cliente', 'customer_tier']:
        raw = _lower(payload.get(key))
        if raw:
            aliases = {
                'prospecto': 'prospect', 'prospect': 'prospect',
                'pyme': 'pyme', 'small_business': 'pyme',
                'cuenta_clave': 'cuenta_clave', 'cuenta clave': 'cuenta_clave', 'key_account': 'cuenta_clave',
                'enterprise': 'enterprise', 'corporativo': 'enterprise',
            }
            return aliases.get(raw, raw.replace(' ', '_'))
    return ''


def _extract_city_candidates(payload: dict[str, Any]) -> list[str]:
    cities = []
    for key in ['city', 'ciudad', 'pickup_city', 'dropoff_city', 'origen_ciudad', 'destino_ciudad']:
        raw = (_txt(payload.get(key)) or '').title()
        if raw and raw not in cities:
            cities.append(raw)
    return cities


def _extract_contact_identity(payload: dict[str, Any]) -> dict[str, str]:
    phone = ''
    for key in ['customer_phone', 'telefono', 'phone', 'whatsapp', 'celular']:
        raw = ''.join(ch for ch in _txt(payload.get(key)) if ch.isdigit())
        if raw:
            phone = raw
            break
    email = ''
    for key in ['customer_email', 'email', 'correo', 'correo_electronico']:
        raw = _lower(payload.get(key))
        if raw:
            email = raw
            break
    name = ''
    for key in ['customer_name', 'cliente_nombre', 'name', 'nombre']:
        raw = _txt(payload.get(key))
        if raw:
            name = raw
            break
    company = ''
    for key in ['company', 'empresa', 'negocio', 'store_name', 'nombre_negocio']:
        raw = _txt(payload.get(key))
        if raw:
            company = raw
            break
    return {'phone': phone, 'email': email, 'name': name, 'company': company}


def _customer_history(payload: dict[str, Any], qualification: dict[str, Any]) -> dict[str, Any]:
    identity = _extract_contact_identity(payload)
    phone = identity.get('phone') or ''
    email = identity.get('email') or ''
    name = _lower(identity.get('name'))
    company = _lower(identity.get('company'))
    leads = _load_leads_rows()
    orders = _load_orders()
    transport = _load_transport_requests()
    lead_hits = 0
    order_hits = 0
    dispatch_hits = 0
    lead_ts: list[datetime] = []
    order_ts: list[datetime] = []
    dispatch_ts: list[datetime] = []

    def match_row(row: dict[str, Any]) -> bool:
        base = row.get('payload') if isinstance(row.get('payload'), dict) else row
        base = base or {}
        row_phone = ''.join(ch for ch in _txt(base.get('customer_phone') or base.get('telefono') or base.get('phone')) if ch.isdigit())
        row_email = _lower(base.get('customer_email') or base.get('email') or base.get('correo'))
        row_name = _lower(base.get('customer_name') or base.get('cliente_nombre') or base.get('name') or base.get('nombre'))
        row_company = _lower(base.get('company') or base.get('empresa') or base.get('negocio') or base.get('store_name') or base.get('nombre_negocio'))
        return bool((phone and row_phone and phone == row_phone) or (email and row_email and email == row_email) or (name and row_name and name == row_name) or (company and row_company and company == row_company))

    for row in leads:
        if match_row(row):
            lead_hits += 1
            ts = _parse_dt(row.get('timestamp'))
            if ts:
                lead_ts.append(ts)
    for row in orders:
        if match_row(row):
            order_hits += 1
            ts = _parse_dt(row.get('created_at') or row.get('updated_at'))
            if ts:
                order_ts.append(ts)
    for row in transport:
        if match_row(row):
            dispatch_hits += 1
            ts = _parse_dt(row.get('fecha'))
            if ts:
                dispatch_ts.append(ts)

    rules = qualification.get('account_rules') or {}
    recurrent_threshold = _int(rules.get('recurrent_leads_threshold'), 2)
    existing_orders_threshold = _int(rules.get('existing_orders_threshold'), 1)
    key_orders_threshold = _int(rules.get('key_account_orders_threshold'), 4)
    enterprise_orders_threshold = _int(rules.get('enterprise_orders_threshold'), 12)
    total_ops = order_hits + dispatch_hits
    is_existing = total_ops >= existing_orders_threshold
    is_recurrent = (lead_hits >= recurrent_threshold) or total_ops >= max(existing_orders_threshold + 1, 2)
    inferred_account_tier = ''
    if total_ops >= enterprise_orders_threshold:
        inferred_account_tier = 'enterprise'
    elif total_ops >= key_orders_threshold:
        inferred_account_tier = 'cuenta_clave'
    elif total_ops >= existing_orders_threshold:
        inferred_account_tier = 'pyme'
    all_ts = [*lead_ts, *order_ts, *dispatch_ts]
    first_seen = min(all_ts).isoformat() if all_ts else ''
    last_seen = max(all_ts).isoformat() if all_ts else ''
    return {
        'identity': identity,
        'lead_hits': lead_hits,
        'order_hits': order_hits,
        'dispatch_hits': dispatch_hits,
        'total_ops': total_ops,
        'is_existing_customer': is_existing,
        'is_recurrent': is_recurrent,
        'inferred_account_tier': inferred_account_tier,
        'first_seen_at': first_seen,
        'last_seen_at': last_seen,
    }


def _promote_tier(current: str, candidate: str, qualification: dict[str, Any]) -> str:
    tiers = qualification.get('client_tiers') or {}
    ordered = sorted(((key, _int((tiers.get(key) or {}).get('min_monthly_volume'), 0)) for key in tiers.keys()), key=lambda item: item[1])
    rank = {key: index for index, (key, _) in enumerate(ordered)}
    if not candidate:
        return current
    if rank.get(candidate, -1) > rank.get(current, -1):
        return candidate
    return current


def _infer_vertical(desired: str, payload: dict[str, Any], qualification: dict[str, Any]) -> str:
    explicit = _extract_vertical_hint(payload)
    if explicit and explicit in (qualification.get('vertical_profiles') or {}):
        return explicit
    text = ' '.join(_lower(v) for v in payload.values())
    if desired in {'fulfillment', 'ecommerce'} or 'ecommerce' in text or 'tienda online' in text or 'marketplace' in text:
        return 'ecommerce'
    if desired == 'dispatch' or 'import' in text or 'suplid' in text or 'aduana' in text:
        return 'importacion'
    if desired in {'delivery', 'storage'} or 'farmacia' in text or 'retail' in text or 'tienda' in text:
        return 'retail'
    return 'generic'


def _infer_client_tier(volume: int, payload: dict[str, Any], qualification: dict[str, Any], customer_history: dict[str, Any] | None = None) -> str:
    explicit = _extract_client_tier_hint(payload)
    tiers = qualification.get('client_tiers') or {}
    if explicit and explicit in tiers:
        selected = explicit
    else:
        selected = 'prospect'
        best_threshold = -1
        for key, row in tiers.items():
            threshold = _int(row.get('min_monthly_volume'), 0)
            if volume >= threshold and threshold >= best_threshold:
                selected = key
                best_threshold = threshold
    history = customer_history or {}
    selected = _promote_tier(selected, _txt(history.get('inferred_account_tier')), qualification)
    if history.get('is_existing_customer'):
        selected = _promote_tier(selected, 'pyme', qualification)
    if history.get('is_recurrent') and selected == 'prospect':
        selected = _promote_tier(selected, 'pyme', qualification)
    return selected


def _priority_rank(level: str) -> int:
    return {'baja': 0, 'media': 1, 'alta': 2, 'urgente': 3}.get(_lower(level), 1)


def _priority_from_score(score: int, thresholds: dict[str, Any]) -> str:
    ordered = sorted(((name, _int(value, 0)) for name, value in (thresholds or {}).items()), key=lambda item: item[1])
    selected = 'media'
    for name, minimum in ordered:
        if score >= minimum:
            selected = name
    return selected


def _score_priority(desired: str, vertical: str, client_tier: str, volume: int, payload: dict[str, Any], qualification: dict[str, Any], customer_history: dict[str, Any] | None = None) -> tuple[int, list[str]]:
    reasons: list[str] = []
    score = 0
    vertical_row = (qualification.get('vertical_profiles') or {}).get(vertical) or {}
    vertical_weight = _int(vertical_row.get('weight'), 0)
    score += vertical_weight
    if vertical_weight:
        reasons.append(f"vertical:{vertical} +{vertical_weight}")
    service_boost = _int((vertical_row.get('priority_boost_services') or {}).get(desired), 0)
    score += service_boost
    if service_boost:
        reasons.append(f"vertical_servicio:{desired} +{service_boost}")
    tier_row = (qualification.get('client_tiers') or {}).get(client_tier) or {}
    tier_weight = _int(tier_row.get('weight'), 0)
    score += tier_weight
    if tier_weight:
        reasons.append(f"tier:{client_tier} +{tier_weight}")
    volume_boost = 0
    if volume >= 200:
        volume_boost = 28
    elif volume >= 80:
        volume_boost = 18
    elif volume >= 30:
        volume_boost = 8
    score += volume_boost
    if volume_boost:
        reasons.append(f"volumen:{volume} +{volume_boost}")
    text_blob = ' '.join(_lower(v) for v in payload.values())
    if desired == 'dispatch' and ('urgente' in text_blob or 'hoy' in text_blob):
        score += 12
        reasons.append('dispatch_urgente +12')
    if desired == 'delivery' and ('cod' in text_blob or 'same day' in text_blob or 'express' in text_blob):
        score += 10
        reasons.append('delivery_rapido +10')
    if desired in {'storage', 'fulfillment'} and ('picking' in text_blob or 'sku' in text_blob or 'inventario' in text_blob):
        score += 10
        reasons.append('operacion_detallada +10')
    history = customer_history or {}
    account_rules = qualification.get('account_rules') or {}
    if history.get('lead_hits', 0) >= _int(account_rules.get('recurrent_leads_threshold'), 2):
        bonus = _int(account_rules.get('repeat_contact_priority_boost'), 8)
        score += bonus
        reasons.append(f'recurrente +{bonus}')
    if history.get('is_existing_customer'):
        bonus = _int(account_rules.get('existing_customer_priority_boost'), 10)
        score += bonus
        reasons.append(f'cliente_existente +{bonus}')
    if history.get('is_recurrent'):
        bonus = _int(account_rules.get('recurrent_customer_priority_boost'), 14)
        score += bonus
        reasons.append(f'cliente_recurrente +{bonus}')
    if client_tier == 'cuenta_clave':
        bonus = _int(account_rules.get('cuenta_clave_priority_boost'), 18)
        score += bonus
        reasons.append(f'cuenta_clave +{bonus}')
    elif client_tier == 'enterprise':
        bonus = _int(account_rules.get('enterprise_priority_boost'), 26)
        score += bonus
        reasons.append(f'enterprise +{bonus}')
    return score, reasons


def _pick_service_slot(service_line: str, priority: str, capacity_status: str, qualification: dict[str, Any]) -> dict[str, Any]:
    slots = (qualification.get('service_slots') or {}).get(service_line) or (qualification.get('service_slots') or {}).get('callbacks') or []
    if capacity_status == 'soft_cap_reached':
        for row in slots:
            if 'wait' in _lower(row.get('code')) or 'espera' in _lower(row.get('label')):
                return row
    target_rank = _priority_rank(priority)
    for row in slots:
        levels = row.get('priority_levels') or ['baja', 'media', 'alta', 'urgente']
        if target_rank in {_priority_rank(level) for level in levels}:
            return row
    return slots[-1] if slots else {'code': f'{service_line}_default', 'label': 'Ventana estándar', 'sla_hours': 8, 'window_label': 'Por coordinar'}


def _build_lead_actions(desired: str, route_to: str, priority: str, client_tier: str, capacity_status: str, slot: dict[str, Any], customer_history: dict[str, Any]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []

    def add(code: str, label: str, owner: str, urgency: str, note: str) -> None:
        actions.append({'code': code, 'label': label, 'owner': owner, 'urgency': urgency, 'note': note})

    if route_to == 'transport_request':
        add('request_quote', 'Solicitar cotización y validar ruta', 'ops_dispatch', priority, 'Abrir cotización controlada y verificar camión/corredor.')
    elif route_to == 'order_quote':
        add('create_fast_quote', 'Crear cotización rápida', 'ops_delivery', priority, 'Llevar el lead al flujo rápido de delivery.')
    elif route_to == 'commercial_callback':
        add('schedule_callback', 'Programar callback comercial', 'sales_ops', priority, 'Agendar llamada o WhatsApp de diagnóstico.')
    elif route_to == 'network_onboarding':
        add('network_screening', 'Validar operador/hub', 'network_ops', priority, 'Recolectar datos y aprobar ingreso a red privada.')

    if capacity_status == 'soft_cap_reached':
        add('waitlist_priority', 'Mover a waitlist priorizada', 'sales_ops', 'alta', 'Mantener seguimiento hasta que abra cupo.')
    if customer_history.get('is_existing_customer') or customer_history.get('is_recurrent'):
        add('escalate_existing', 'Escalar por cliente existente', 'sales_ops', 'alta', 'Dar atención preferente por historial ya conocido.')
    if client_tier in {'cuenta_clave', 'enterprise'}:
        add('assign_key_account', 'Asignar dueño comercial', 'key_accounts', 'urgente', 'Mover el caso a seguimiento por cuenta clave.')
    if desired in {'storage', 'fulfillment'}:
        add('prepare_diagnostic', 'Preparar diagnóstico operativo', 'hub_ops', priority, 'Levantar SKUs, espacio y flujo de salida.')
    if desired == 'dispatch':
        add('corridor_check', 'Validar corredor y disponibilidad', 'ops_dispatch', priority, 'Confirmar si la ruta está abierta y con cupo.')
    if desired == 'delivery':
        add('dispatch_window', 'Reservar ventana de salida', 'ops_delivery', priority, f"Intentar slot {slot.get('label') or slot.get('code')}.")
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for row in actions:
        if row['code'] in seen:
            continue
        seen.add(row['code'])
        result.append(row)
    return result


def _action_summary(actions: list[dict[str, Any]]) -> str:
    return ' · '.join(action.get('label') or action.get('code') for action in actions[:3])


def _campaign_matches_rules(campaign: dict[str, Any], launch_stage: str, vertical: str, client_tier: str, cities: list[str], channel: str, volume: int) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if not campaign.get('effective_active', campaign.get('active', True)):
        reasons.append('campaña inactiva')
        return False, reasons
    allowed_stages = campaign.get('allowed_stages') or []
    if allowed_stages and launch_stage not in allowed_stages:
        reasons.append('fuera de etapa')
    rules = campaign.get('activation_rules') or {}
    allowed_verticals = rules.get('allowed_verticals') or []
    if allowed_verticals and vertical not in allowed_verticals:
        reasons.append('vertical no elegible')
    allowed_tiers = rules.get('allowed_client_tiers') or []
    if allowed_tiers and client_tier not in allowed_tiers:
        reasons.append('tier no elegible')
    allowed_channels = rules.get('allowed_channels') or []
    if allowed_channels and _txt(channel) not in allowed_channels:
        reasons.append('canal no elegible')
    min_volume = _int(rules.get('min_monthly_volume'), 0)
    if volume < min_volume:
        reasons.append('volumen insuficiente')
    preferred_cities = [str(v).title() for v in (rules.get('preferred_cities') or [])]
    if preferred_cities and cities and not any(city in preferred_cities for city in cities):
        reasons.append('ciudad fuera de foco')
    return (len(reasons) == 0), reasons


def _resolve_campaign(campaigns: list[dict[str, Any]], requested_code: str, desired: str, vertical: str, client_tier: str, cities: list[str], channel: str, volume: int, launch_stage: str) -> tuple[dict[str, Any] | None, list[str]]:
    requested_code = _txt(requested_code)
    candidates = campaigns or []
    selected = next((row for row in candidates if _txt(row.get('code')) == requested_code), None) if requested_code else None
    reasons: list[str] = []
    if selected:
        ok, failures = _campaign_matches_rules(selected, launch_stage, vertical, client_tier, cities, channel, volume)
        if ok:
            return selected, reasons
        reasons.extend([f'requested:{reason}' for reason in failures])
    for row in candidates:
        if row.get('service') != desired:
            continue
        ok, failures = _campaign_matches_rules(row, launch_stage, vertical, client_tier, cities, channel, volume)
        if ok:
            if requested_code and _txt(row.get('code')) != requested_code:
                reasons.append(f'fallback:{_txt(row.get("code"))}')
            return row, reasons
    for row in candidates:
        ok, failures = _campaign_matches_rules(row, launch_stage, vertical, client_tier, cities, channel, volume)
        if ok:
            reasons.append(f'service_fallback:{_txt(row.get("code"))}')
            return row, reasons
    return selected, reasons


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_dt(value: Any) -> datetime | None:
    raw = _txt(value)
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace('Z', '+00:00')).astimezone(timezone.utc)
    except Exception:
        return None


def _same_day(dt: datetime | None, ref: datetime) -> bool:
    return bool(dt and dt.date() == ref.date())


def _same_iso_week(dt: datetime | None, ref: datetime) -> bool:
    return bool(dt and dt.isocalendar()[:2] == ref.isocalendar()[:2])


def _load_orders() -> list[dict[str, Any]]:
    try:
        from app.storage.orders_store import list_orders
        return list_orders()
    except Exception:
        return []


def _load_transport_requests() -> list[dict[str, Any]]:
    try:
        from app.storage.transport_ops_store import list_transport_requests
        return list_transport_requests()
    except Exception:
        return []


def _load_leads_rows() -> list[dict[str, Any]]:
    try:
        from app.settings import get_settings
        settings = get_settings()
        leads_path = settings.leads_dir / 'leads.jsonl'
        if not leads_path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with leads_path.open('r', encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except Exception:
                    continue
        return rows
    except Exception:
        return []


def _lead_row_id(row: dict[str, Any], index: int = 0) -> str:
    payload = row.get('payload') if isinstance(row.get('payload'), dict) else {}
    return _txt(payload.get('lead_id')) or f"LEAD-{index:05d}"


def _load_lead_actions_rows() -> list[dict[str, Any]]:
    try:
        from app.storage.lead_actions_store import list_lead_actions
        return list_lead_actions()
    except Exception:
        return []


def _latest_lead_actions_map() -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for row in _load_lead_actions_rows():
        lead_id = _txt(row.get('lead_id'))
        if not lead_id:
            continue
        prev = latest.get(lead_id) or {}
        prev_ts = _parse_dt(prev.get('timestamp'))
        cur_ts = _parse_dt(row.get('timestamp'))
        if not prev or (cur_ts and (not prev_ts or cur_ts >= prev_ts)):
            latest[lead_id] = row
    return latest


def _playbook_matches(playbook: dict[str, Any], *, service: str, client_tier: str, priority: str, capacity_status: str, history: dict[str, Any]) -> bool:
    rules = playbook.get('when') or {}
    if (rules.get('services') or []) and service not in (rules.get('services') or []):
        return False
    if (rules.get('tiers') or []) and client_tier not in (rules.get('tiers') or []):
        return False
    if (rules.get('priorities') or []) and priority not in (rules.get('priorities') or []):
        return False
    if (rules.get('capacity_statuses') or []) and capacity_status not in (rules.get('capacity_statuses') or []):
        return False
    if rules.get('recurrent') and not history.get('is_recurrent'):
        return False
    return True


def _resolve_playbooks(service: str, client_tier: str, priority: str, capacity_status: str, history: dict[str, Any], config: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    playbooks = ((config.get('playbooks') or {}).get('playbooks') or {})
    for code, item in playbooks.items():
        if _playbook_matches(item or {}, service=service, client_tier=client_tier, priority=priority, capacity_status=capacity_status, history=history):
            rows.append({
                'code': code,
                'label': item.get('label') or code.replace('_', ' '),
                'steps': item.get('steps') or [],
            })
    return rows


def playbooks_payload() -> dict[str, Any]:
    cfg = launch_intake_config()
    playbooks = cfg.get('playbooks') or _default_playbooks()
    return {
        'ok': True,
        'default_owner_by_queue': playbooks.get('default_owner_by_queue') or {},
        'playbooks': playbooks.get('playbooks') or {},
    }


def _normalize_lead_status(value: Any) -> str:
    raw = _lower(value)
    aliases = {
        'nuevo': 'new',
        'new': 'new',
        'triage': 'triaged',
        'triaged': 'triaged',
        'callback': 'callback_pending',
        'callback_pending': 'callback_pending',
        'cotizado': 'quoted',
        'quoted': 'quoted',
        'waitlist': 'waitlist',
        'asignado': 'assigned',
        'assigned': 'assigned',
        'ganado': 'won',
        'won': 'won',
        'perdido': 'lost',
        'lost': 'lost',
        'cerrado': 'closed',
        'closed': 'closed',
    }
    return aliases.get(raw, raw or 'new')


def _lead_status_label(value: Any) -> str:
    code = _normalize_lead_status(value)
    return {
        'new': 'Nuevo',
        'triaged': 'Triage',
        'callback_pending': 'Callback',
        'quoted': 'Cotizado',
        'waitlist': 'Waitlist',
        'assigned': 'Asignado',
        'won': 'Ganado',
        'lost': 'Perdido',
        'closed': 'Cerrado',
    }.get(code, code or 'Nuevo')


def _lead_status_from_action(row: dict[str, Any]) -> str:
    explicit = _normalize_lead_status(row.get('lead_status'))
    if explicit and explicit != 'new':
        return explicit
    outcome = _lower(row.get('outcome'))
    action = _lower(row.get('action_code'))
    if outcome in {'won'} or action in {'close_won'}:
        return 'won'
    if outcome in {'lost', 'closed_lost'} or action in {'close_lost'}:
        return 'lost'
    if outcome in {'closed'} or action in {'close_closed'}:
        return 'closed'
    if outcome in {'waitlist'} or 'waitlist' in action:
        return 'waitlist'
    if outcome in {'callback_scheduled'} or 'callback' in action:
        return 'callback_pending'
    if outcome in {'claimed', 'in_progress'} or 'claim' in action:
        return 'assigned'
    return 'triaged' if action else 'new'


def _latest_lead_actions_map() -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for row in _load_lead_actions_rows():
        lead_id = _txt(row.get('lead_id'))
        if not lead_id:
            continue
        prev = latest.get(lead_id) or {}
        prev_ts = _parse_dt(prev.get('timestamp'))
        cur_ts = _parse_dt(row.get('timestamp'))
        if not prev or (cur_ts and (not prev_ts or cur_ts >= prev_ts)):
            enriched = dict(row)
            enriched['lead_status'] = _lead_status_from_action(row)
            latest[lead_id] = enriched
    return latest


def _lead_actions_history_map() -> dict[str, list[dict[str, Any]]]:
    history: dict[str, list[dict[str, Any]]] = {}
    for row in _load_lead_actions_rows():
        lead_id = _txt(row.get('lead_id'))
        if not lead_id:
            continue
        entry = dict(row)
        entry['lead_status'] = _lead_status_from_action(row)
        history.setdefault(lead_id, []).append(entry)
    for lead_id, rows in history.items():
        rows.sort(key=lambda item: _parse_dt(item.get('timestamp')) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return history


def apply_lead_board_action(lead_id: str, action_code: str, assignee: str = '', note: str = '', outcome: str = 'in_progress', next_step: str = '', lead_status: str = '') -> dict[str, Any]:
    from app.storage.lead_actions_store import save_lead_action
    normalized_status = _normalize_lead_status(lead_status or '')
    action = save_lead_action(lead_id, {
        'action_code': action_code,
        'assignee': assignee,
        'note': note,
        'outcome': outcome or 'in_progress',
        'next_step': next_step,
        'lead_status': normalized_status,
    })
    action['lead_status'] = _lead_status_from_action(action)
    return {
        'ok': True,
        'action': action,
        'board': lead_board_payload(limit=12),
    }


def _lead_sort_key(row: dict[str, Any]) -> tuple[int, float]:
    decision = row.get('decision') or {}
    score = _int(decision.get('priority_score'), 0)
    ts = _parse_dt(row.get('timestamp'))
    return score, ts.timestamp() if ts else 0.0


def lead_board_payload(limit: int = 20, queue: str = '', owner: str = '', lead_status: str = '', priority: str = '', service: str = '') -> dict[str, Any]:
    cfg = launch_intake_config()
    qualification = cfg.get('qualification') or {}
    playbooks_cfg = cfg.get('playbooks') or _default_playbooks()
    owner_defaults = playbooks_cfg.get('default_owner_by_queue') or {}
    rows = _load_leads_rows()
    latest_actions = _latest_lead_actions_map()
    action_history = _lead_actions_history_map()
    board_rows: list[dict[str, Any]] = []
    counts = {'total_recent': 0, 'prioridad_alta': 0, 'cuentas_clave': 0, 'recurrentes': 0, 'waitlist': 0, 'tomados': 0, 'seguimiento': 0, 'cerrados': 0}
    status_counts: dict[str, int] = {}
    queue_filter = _txt(queue)
    owner_filter = _txt(owner)
    status_filter = _normalize_lead_status(lead_status or '') if lead_status else ''
    priority_filter = _txt(priority)
    service_filter = normalize_service(service) if service else ''
    for idx, row in enumerate(rows[-max(limit * 5, 60):], start=1):
        payload = row.get('payload') if isinstance(row.get('payload'), dict) else {}
        decision = deepcopy(payload.get('decision') or {})
        svc = normalize_service(payload.get('desired_service') or decision.get('desired_service'))
        if not svc:
            continue
        lead_id = _lead_row_id(row, idx)
        history = _customer_history(payload, qualification)
        vertical = _txt(decision.get('vertical')) or _infer_vertical(svc, payload, qualification)
        volume = _int(decision.get('estimated_monthly_volume'), _extract_volume(payload))
        client_tier = _txt(decision.get('client_tier')) or _infer_client_tier(volume, payload, qualification, history)
        priority_score = max(_int(decision.get('priority_score'), 0), _score_priority(svc, vertical, client_tier, volume, payload, qualification, history)[0])
        prio = _priority_from_score(priority_score, qualification.get('priority_thresholds') or {})
        slot = {'code': decision.get('slot_code'), 'label': decision.get('slot_label'), 'window_label': decision.get('slot_window')}
        actions = decision.get('suggested_actions') or _build_lead_actions(svc, _txt(decision.get('route_to')), prio, client_tier, _txt(decision.get('capacity_status')), slot, history)
        identity = history.get('identity') or _extract_contact_identity(payload)
        latest_action = latest_actions.get(lead_id) or {}
        queue_code = decision.get('queue') or ''
        owner_value = _txt(latest_action.get('assignee')) or owner_defaults.get(queue_code) or ''
        outcome = _txt(latest_action.get('outcome')) or 'pending'
        lead_status_value = _lead_status_from_action(latest_action)
        playbooks = _resolve_playbooks(svc, client_tier, prio, _txt(decision.get('capacity_status')), history, cfg)
        latest_list = action_history.get(lead_id) or []
        item = {
            'lead_id': lead_id,
            'timestamp': row.get('timestamp'),
            'title': payload.get('title') or row.get('kind') or 'Lead',
            'service': svc,
            'service_label': decision.get('service_label') or svc.replace('_', ' '),
            'queue': queue_code,
            'route_to': decision.get('route_to') or '',
            'priority': prio,
            'priority_score': priority_score,
            'vertical': vertical,
            'vertical_label': decision.get('vertical_label') or vertical.replace('_', ' '),
            'client_tier': client_tier,
            'client_tier_label': decision.get('client_tier_label') or ((qualification.get('client_tiers') or {}).get(client_tier) or {}).get('label') or client_tier,
            'campaign_code': decision.get('campaign_code') or payload.get('campaign') or '',
            'campaign_label': decision.get('campaign_label') or payload.get('campaign') or '',
            'slot_code': decision.get('slot_code') or '',
            'slot_label': decision.get('slot_label') or '',
            'capacity_status': decision.get('capacity_status') or '',
            'customer_name': payload.get('customer_name') or identity.get('name') or '',
            'customer_phone': identity.get('phone') or '',
            'city': payload.get('city') or '',
            'history': {
                'lead_hits': history.get('lead_hits', 0),
                'order_hits': history.get('order_hits', 0),
                'dispatch_hits': history.get('dispatch_hits', 0),
                'is_existing_customer': bool(history.get('is_existing_customer')),
                'is_recurrent': bool(history.get('is_recurrent')),
                'first_seen_at': history.get('first_seen_at') or '',
                'last_seen_at': history.get('last_seen_at') or '',
            },
            'suggested_actions': actions,
            'action_summary': _action_summary(actions),
            'human_next_step': decision.get('human_next_step') or '',
            'owner': owner_value,
            'lead_status': lead_status_value,
            'lead_status_label': _lead_status_label(lead_status_value),
            'latest_action': {
                'action_code': _txt(latest_action.get('action_code')),
                'outcome': outcome,
                'assignee': _txt(latest_action.get('assignee')),
                'note': _txt(latest_action.get('note')),
                'next_step': _txt(latest_action.get('next_step')),
                'timestamp': latest_action.get('timestamp') or '',
                'lead_status': lead_status_value,
            },
            'playbooks': playbooks,
            'playbook_summary': ' · '.join(pb.get('label') or pb.get('code') for pb in playbooks[:2]),
            'action_count': len(latest_list),
        }
        if queue_filter and queue_filter != queue_code:
            continue
        if owner_filter and owner_filter != owner_value:
            continue
        if status_filter and status_filter != lead_status_value:
            continue
        if priority_filter and priority_filter != prio:
            continue
        if service_filter and service_filter != svc:
            continue
        board_rows.append(item)
        counts['total_recent'] += 1
        status_counts[lead_status_value] = status_counts.get(lead_status_value, 0) + 1
        if _priority_rank(prio) >= _priority_rank('alta'):
            counts['prioridad_alta'] += 1
        if client_tier in {'cuenta_clave', 'enterprise'}:
            counts['cuentas_clave'] += 1
        if history.get('is_recurrent'):
            counts['recurrentes'] += 1
        if _txt(decision.get('capacity_status')) == 'soft_cap_reached' or lead_status_value == 'waitlist':
            counts['waitlist'] += 1
        if outcome in {'claimed', 'in_progress', 'callback_scheduled'}:
            counts['tomados'] += 1
        if outcome in {'in_progress', 'callback_scheduled', 'waitlist'}:
            counts['seguimiento'] += 1
        if outcome in {'won', 'lost', 'closed'} or lead_status_value in {'won', 'lost', 'closed'}:
            counts['cerrados'] += 1
    board_rows = sorted(board_rows, key=_lead_sort_key, reverse=True)[:limit]
    return {
        'ok': True,
        'summary': counts,
        'status_summary': status_counts,
        'filters': {
            'queue': queue_filter,
            'owner': owner_filter,
            'lead_status': status_filter,
            'priority': priority_filter,
            'service': service_filter,
        },
        'available_filters': {
            'queues': sorted({row.get('queue') for row in board_rows if row.get('queue')}),
            'owners': sorted({row.get('owner') for row in board_rows if row.get('owner')}),
            'lead_statuses': sorted({row.get('lead_status') for row in board_rows if row.get('lead_status')}),
            'priorities': sorted({row.get('priority') for row in board_rows if row.get('priority')}),
            'services': sorted({row.get('service') for row in board_rows if row.get('service')}),
        },
        'leads': board_rows,
    }


def lead_audit_payload(lead_id: str = '', limit: int = 50) -> dict[str, Any]:
    rows = _load_lead_actions_rows()
    lead_id = _txt(lead_id)
    if lead_id:
        rows = [row for row in rows if _txt(row.get('lead_id')) == lead_id]
    rows = sorted(rows, key=lambda item: _parse_dt(item.get('timestamp')) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)[:limit]
    audit_rows = []
    by_outcome: dict[str, int] = {}
    by_owner: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for row in rows:
        status_value = _lead_status_from_action(row)
        outcome = _txt(row.get('outcome')) or 'pending'
        assignee = _txt(row.get('assignee')) or 'unassigned'
        by_outcome[outcome] = by_outcome.get(outcome, 0) + 1
        by_owner[assignee] = by_owner.get(assignee, 0) + 1
        by_status[status_value] = by_status.get(status_value, 0) + 1
        audit_rows.append({
            'lead_id': _txt(row.get('lead_id')),
            'timestamp': row.get('timestamp') or '',
            'action_code': _txt(row.get('action_code')),
            'assignee': assignee,
            'outcome': outcome,
            'lead_status': status_value,
            'lead_status_label': _lead_status_label(status_value),
            'note': _txt(row.get('note')),
            'next_step': _txt(row.get('next_step')),
        })
    return {
        'ok': True,
        'lead_id': lead_id,
        'summary': {
            'total_actions': len(audit_rows),
            'by_outcome': by_outcome,
            'by_owner': by_owner,
            'by_status': by_status,
        },
        'actions': audit_rows,
    }


def checklist_payload() -> dict[str, Any]:
    cfg = launch_intake_config()
    raw = cfg.get('checklist') or _default_launch_checklist()
    sections = []
    totals = {'total': 0, 'ready': 0, 'pending': 0, 'blocked': 0, 'required_pending': 0}
    for section in raw.get('sections') or []:
        items = []
        for item in section.get('items') or []:
            status_value = _lower(item.get('status')) or 'pending'
            if status_value not in {'ready', 'pending', 'blocked'}:
                status_value = 'pending'
            totals['total'] += 1
            totals[status_value] = totals.get(status_value, 0) + 1
            if item.get('required') and status_value != 'ready':
                totals['required_pending'] += 1
            items.append({
                'code': item.get('code'),
                'label': item.get('label'),
                'owner': item.get('owner') or '',
                'required': bool(item.get('required', True)),
                'status': status_value,
                'status_label': {'ready': 'Listo', 'pending': 'Pendiente', 'blocked': 'Bloqueado'}.get(status_value, status_value),
            })
        sections.append({'code': section.get('code'), 'label': section.get('label'), 'items': items})
    readiness_pct = int(round((totals['ready'] / totals['total']) * 100)) if totals['total'] else 0
    launch_ok = totals['required_pending'] == 0
    return {
        'ok': True,
        'summary': {**totals, 'readiness_pct': readiness_pct, 'launch_ok': launch_ok},
        'sections': sections,
    }

def _service_status(used: int, limit: int) -> tuple[str, bool, int, int]:
    cap = max(int(limit or 0), 0)
    if cap <= 0:
        return 'open', True, 0, 0
    remaining = max(cap - int(used or 0), 0)
    utilization_pct = int(round((min(used, cap) / cap) * 100)) if cap else 0
    if used >= cap:
        return 'soft_cap_reached', False, remaining, utilization_pct
    if used >= max(cap - 1, int(cap * 0.8)):
        return 'watch', True, remaining, utilization_pct
    return 'open', True, remaining, utilization_pct


def _queue_status(backlog: int, sla_hours: int) -> str:
    if backlog >= max(8, sla_hours * 2):
        return 'critical'
    if backlog >= max(3, sla_hours):
        return 'watch'
    return 'stable'


def intake_status_payload() -> dict[str, Any]:
    cfg = launch_intake_config()
    cap = cfg.get('capacity') or {}
    controls = cfg.get('controls') or {}
    qualification = cfg.get('qualification') or {}
    now = _utcnow()
    orders = _load_orders()
    transport = _load_transport_requests()
    leads = _load_leads_rows()
    hubs_rows = _load_hubs_rows()

    delivery_today = sum(1 for row in orders if _same_day(_parse_dt(row.get('created_at') or row.get('updated_at')), now) and normalize_service(row.get('request_type') or 'delivery') == 'delivery')
    delivery_open = sum(1 for row in orders if normalize_service(row.get('request_type') or 'delivery') == 'delivery' and _lower(row.get('status')) not in {'delivered', 'cancelled', 'cancelado', 'entregado'})
    dispatch_today = sum(1 for row in transport if _same_day(_parse_dt(row.get('fecha')), now))
    dispatch_open = sum(1 for row in transport if _lower(row.get('estado_solicitud')) not in {'completada', 'cerrada', 'cancelada', 'cancelado'})

    storage_week = 0
    fulfillment_week = 0
    callbacks_today = 0
    onboarding_today = 0
    sales_backlog = 0
    onboarding_backlog = 0
    for row in leads:
        ts = _parse_dt(row.get('timestamp'))
        payload = row.get('payload') or {}
        decision = payload.get('decision') or {}
        desired = normalize_service(payload.get('desired_service') or payload.get('Servicio de interes') or decision.get('desired_service'))
        route_to = _txt(decision.get('route_to'))
        if route_to == 'commercial_callback':
            sales_backlog += 1
            if _same_day(ts, now):
                callbacks_today += 1
        if route_to == 'network_onboarding':
            onboarding_backlog += 1
            if _same_day(ts, now):
                onboarding_today += 1
        if _same_iso_week(ts, now):
            if desired == 'storage':
                storage_week += 1
            if desired in {'fulfillment', 'ecommerce', 'hybrid_ops', 'hub_network'}:
                fulfillment_week += 1

    rows = [
        ('delivery', 'Delivery / última milla', delivery_today, _int(cap.get('delivery_daily_soft_cap'), 50), 'hoy', 'ops_delivery', delivery_open, 2),
        ('dispatch', 'Dispatch de carga', dispatch_today, _int(cap.get('dispatch_daily_soft_cap'), 12), 'hoy', 'ops_dispatch', dispatch_open, 4),
        ('storage', 'Storage modular', storage_week, _int(cap.get('storage_new_clients_weekly_cap'), 5), 'semana', 'sales_ops', sales_backlog, 6),
        ('fulfillment', 'Fulfillment / ecommerce', fulfillment_week, _int(cap.get('fulfillment_new_clients_weekly_cap'), 4), 'semana', 'sales_ops', sales_backlog, 6),
        ('callbacks', 'Diagnóstico / callback comercial', callbacks_today, _int(cap.get('commercial_callbacks_daily_cap'), 10), 'hoy', 'sales_ops', sales_backlog, 8),
        ('network_onboarding', 'Onboarding de red', onboarding_today, 0, 'hoy', 'network_onboarding', onboarding_backlog, 24),
    ]
    services = []
    for key, label, used, base_limit, period, queue, backlog, sla in rows:
        effective_limit = _capacity_limit_for(key, base_limit, controls)
        status, accepting, remaining, utilization_pct = _service_status(used, effective_limit)
        override = (controls.get('service_overrides') or {}).get(key) or {}
        services.append({
            'service': key,
            'label': label,
            'period': period,
            'used': used,
            'limit': effective_limit,
            'base_limit': base_limit,
            'remaining': remaining,
            'utilization_pct': utilization_pct,
            'capacity_status': status,
            'accepting_new_requests': accepting and override.get('enabled', True) is not False,
            'queue': queue,
            'backlog': backlog,
            'sla_hours': sla,
            'status_label': {'open': 'Disponible', 'watch': 'Cupos limitados', 'soft_cap_reached': 'Lista de espera'}.get(status, 'Disponible'),
            'override_enabled': override.get('enabled', True),
            'slot_preview': [slot.get('label') for slot in ((qualification.get('service_slots') or {}).get(key) or [])[:2]],
        })

    queues = []
    seen = set()
    for row in services:
        queue = row['queue']
        if queue in seen:
            continue
        seen.add(queue)
        candidates = [item for item in services if item['queue'] == queue]
        backlog = max((item['backlog'] for item in candidates), default=0)
        sla = min((item['sla_hours'] for item in candidates), default=8)
        queues.append({
            'queue': queue,
            'label': {'ops_delivery': 'Operación delivery', 'ops_dispatch': 'Operación dispatch', 'sales_ops': 'Diagnóstico / ventas operativas', 'network_onboarding': 'Onboarding de red'}.get(queue, queue),
            'backlog': backlog,
            'sla_hours': sla,
            'status': _queue_status(backlog, sla),
        })

    campaign_cards = []
    for item in intake_catalog_payload().get('campaigns_all') or []:
        service_status = next((row for row in services if row.get('service') == _service_line_for_desired(item.get('service') or '')), None)
        campaign_cards.append({
            'code': item.get('code'),
            'label': item.get('label') or item.get('code'),
            'service': item.get('service'),
            'effective_active': bool(item.get('effective_active')),
            'active_reason': item.get('active_reason') or '',
            'target_page': item.get('target_page') or '',
            'capacity_status': service_status.get('capacity_status') if service_status else 'open',
            'capacity_label': service_status.get('status_label') if service_status else 'Disponible',
        })

    corridors = []
    for row in controls.get('corridors') or []:
        cities = [str(v).title() for v in (row.get('cities') or [])]
        if len(cities) >= 2:
            local_dispatch_today = sum(1 for item in transport if _same_day(_parse_dt(item.get('fecha')), now) and all(city in _transport_corridor_key(item) for city in cities[:2]))
        else:
            local_dispatch_today = 0
        local_delivery_open = sum(1 for item in orders if _order_city(item) in cities and _lower(item.get('status')) not in {'delivered', 'cancelled', 'cancelado', 'entregado'})
        backlog = local_dispatch_today + local_delivery_open
        status = 'inactive' if not row.get('active', True) else _route_backlog_status(backlog, backlog_watch=3, backlog_critical=8)
        corridors.append({
            'code': row.get('code'),
            'label': row.get('label'),
            'cities': cities,
            'active': row.get('active', True),
            'services': row.get('services') or [],
            'dispatch_today': local_dispatch_today,
            'delivery_open': local_delivery_open,
            'backlog': backlog,
            'status': status,
            'status_label': {'stable': 'Estable', 'watch': 'Vigilancia', 'critical': 'Cargado', 'inactive': 'Inactivo'}.get(status, 'Estable'),
        })

    hubs = []
    for row in hubs_rows or []:
        hub_id = _txt(row.get('hub_id'))
        city = _hub_city(row)
        try:
            cap_m3 = float(_txt(row.get('capacidad_m3')) or 0)
        except Exception:
            cap_m3 = 0.0
        try:
            occ_m3 = float(_txt(row.get('ocupacion_actual_m3')) or 0)
        except Exception:
            occ_m3 = 0.0
        occ_pct = int(round((occ_m3 / cap_m3) * 100)) if cap_m3 > 0 else 0
        open_orders = sum(1 for item in orders if _order_city(item) == city and _lower(item.get('status')) not in {'delivered', 'cancelled', 'cancelado', 'entregado'})
        transport_hits = sum(1 for item in transport if city and city in _transport_corridor_key(item))
        signal = 'critical' if occ_pct >= 90 or open_orders >= 15 else 'watch' if occ_pct >= 70 or open_orders >= 6 or transport_hits >= 4 else 'stable'
        if _lower(row.get('activo')) not in {'si', 'sí', '1', 'true', 'activo'}:
            signal = 'inactive'
        hubs.append({
            'hub_id': hub_id,
            'label': _txt(row.get('nombre')) or hub_id,
            'city': city,
            'type': _txt(row.get('tipo_hub')) or '',
            'capacity_m3': cap_m3,
            'occupied_m3': occ_m3,
            'occupancy_pct': occ_pct,
            'open_orders': open_orders,
            'transport_hits_today': transport_hits,
            'status': signal,
            'status_label': {'stable': 'Estable', 'watch': 'Vigilancia', 'critical': 'Cargado', 'inactive': 'Inactivo'}.get(signal, 'Estable'),
        })

    alerts = []
    for item in services:
        if item['capacity_status'] == 'soft_cap_reached':
            alerts.append(f"{item['label']}: cupo blando alcanzado")
        elif item['capacity_status'] == 'watch':
            alerts.append(f"{item['label']}: entrando en zona de cupo limitado")
    for item in corridors:
        if item['status'] == 'critical':
            alerts.append(f"{item['label']}: corredor cargado")
    for item in hubs:
        if item['status'] == 'critical':
            alerts.append(f"{item['label']}: hub cargado")

    recommendations = []
    if any(item['service'] == 'delivery' and item['capacity_status'] == 'soft_cap_reached' for item in services):
        recommendations.append('Mover nuevas solicitudes de delivery a cola de espera o programarlas por ventana.')
    if any(item['service'] == 'dispatch' and item['capacity_status'] != 'open' for item in services):
        recommendations.append('Priorizar cargas confirmadas y rutas del corredor principal antes de abrir más campañas.')
    if any(item['status'] == 'critical' for item in corridors):
        recommendations.append('Bajar campañas del corredor cargado o cambiar turno/cupo desde la configuración viva.')
    if not recommendations:
        recommendations.append('Lanzamiento bajo control. Mantener campañas activas y revisar backlog cada día.')

    active_shift = _txt(controls.get('active_shift')) or 'standard'
    shift_cfg = (controls.get('shifts') or {}).get(active_shift) or {}
    board = lead_board_payload(limit=12)
    audit = lead_audit_payload(limit=30)
    checklist = checklist_payload()
    return {
        'ok': True,
        'launch_stage': cfg.get('launch_stage') or 'FASE_1',
        'mode': (cfg.get('funnel') or {}).get('mode') or 'controlled_launch',
        'generated_at': now.isoformat(),
        'controls': {
            'active_shift': active_shift,
            'active_shift_label': _txt(shift_cfg.get('label')) or active_shift,
            'service_overrides': controls.get('service_overrides') or {},
            'campaign_overrides': controls.get('campaign_overrides') or {},
        },
        'services': services,
        'queues': queues,
        'campaigns': campaign_cards,
        'corridors': corridors,
        'hubs': hubs,
        'alerts': alerts,
        'recommendations': recommendations,
        'summary': {
            'services_in_watch': sum(1 for item in services if item['capacity_status'] == 'watch'),
            'services_at_cap': sum(1 for item in services if item['capacity_status'] == 'soft_cap_reached'),
            'max_backlog': max((row['backlog'] for row in queues), default=0),
            'active_campaigns': sum(1 for item in campaign_cards if item['effective_active']),
            'paused_campaigns': sum(1 for item in campaign_cards if not item['effective_active']),
            'critical_corridors': sum(1 for item in corridors if item['status'] == 'critical'),
            'critical_hubs': sum(1 for item in hubs if item['status'] == 'critical'),
        },
    }


def _service_line_for_desired(desired: str) -> str:
    if desired == 'delivery':
        return 'delivery'
    if desired == 'dispatch':
        return 'dispatch'
    if desired == 'storage':
        return 'storage'
    if desired in {'fulfillment', 'ecommerce', 'hybrid_ops', 'hub_network'}:
        return 'fulfillment'
    return 'callbacks'


def evaluate_intake(kind: str, desired_service: str, payload: dict[str, Any], source: str = 'website', channel: str = 'website') -> dict[str, Any]:
    desired = normalize_service(desired_service or payload.get('Servicio de interes') or payload.get('service'))
    config = launch_intake_config()
    capacity = config.get('capacity') or {}
    qualification = config.get('qualification') or {}
    catalog = intake_catalog_payload()
    campaigns = catalog.get('campaigns_all') or catalog.get('campaigns') or []
    launch_stage = config.get('launch_stage') or 'FASE_1'
    volume = _extract_volume(payload)
    cities = _extract_city_candidates(payload)
    vertical = _infer_vertical(desired, payload, qualification)
    customer_history = _customer_history(payload, qualification)
    client_tier = _infer_client_tier(volume, payload, qualification, customer_history)
    priority_score, priority_reasons = _score_priority(desired, vertical, client_tier, volume, payload, qualification, customer_history)
    priority = _priority_from_score(priority_score, qualification.get('priority_thresholds') or {})

    requested_campaign = _txt(payload.get('campaign') or payload.get('campaign_code'))
    selected_campaign, campaign_reasons = _resolve_campaign(campaigns, requested_campaign, desired, vertical, client_tier, cities, channel, volume, launch_stage)
    if requested_campaign and (not selected_campaign or _txt(selected_campaign.get('code')) != requested_campaign):
        recommended_code = next((row.get('recommended_campaign') for row in (catalog.get('verticals') or []) if row.get('key') == vertical), '')
        if recommended_code:
            recommended = next((row for row in campaigns if _txt(row.get('code')) == _txt(recommended_code)), None)
            if recommended:
                ok, failures = _campaign_matches_rules(recommended, launch_stage, vertical, client_tier, cities, channel, volume)
                if ok:
                    selected_campaign = recommended
                    campaign_reasons.append(f'vertical_recommendation:{recommended_code}')
                elif failures:
                    campaign_reasons.extend([f'vertical_rule:{reason}' for reason in failures])
    if selected_campaign and selected_campaign.get('service'):
        selected_service = normalize_service(selected_campaign.get('service'))
        same_family = {desired, selected_service} <= {'storage', 'fulfillment'}
        if not same_family:
            desired = selected_service

    entrypoint = (selected_campaign or {}).get('entrypoint') or next((row.get('entrypoint') for row in campaigns if row.get('service') == desired), 'commercial_callback')
    text_blob = ' '.join(_lower(v) for v in payload.values())

    route_to = 'commercial_callback'
    next_endpoint = '/api/public/leads'
    queue = 'sales'
    sla_hours = 8
    capacity_status = 'open'
    auto_reply = 'Solicitud recibida. Te contactaremos pronto.'

    if desired == 'delivery':
        route_to = 'order_quote'
        next_endpoint = '/api/public/orders'
        queue = 'ops_delivery'
        sla_hours = 2
        auto_reply = 'Podemos cotizar y crear la solicitud por el flujo rápido de delivery.'
        if capacity.get('delivery_daily_soft_cap', 50) <= 25:
            capacity_status = 'watch'
    elif desired == 'dispatch':
        route_to = 'transport_request'
        next_endpoint = '/api/public/transport/requests'
        queue = 'ops_dispatch'
        sla_hours = 4
        auto_reply = 'Tu caso entra al tablero privado de carga para cotización y asignación controlada.'
    elif desired in {'storage', 'fulfillment', 'ecommerce', 'hub_network', 'hybrid_ops'}:
        route_to = 'commercial_callback'
        next_endpoint = '/api/public/intake/request'
        queue = 'sales_ops'
        sla_hours = 6 if desired == 'storage' else 12
        auto_reply = 'Tu caso pasa a diagnóstico operativo para definir hubs, fulfillment y despliegue por fases.'
        if desired == 'storage' and capacity.get('storage_new_clients_weekly_cap', 5) <= 2:
            capacity_status = 'watch'
    elif kind == 'courier':
        route_to = 'network_onboarding'
        next_endpoint = '/iceys.html'
        queue = 'network_onboarding'
        sla_hours = 24
        auto_reply = 'Recibimos tu postulación para la red Iceys. Queda en validación.'
    elif kind == 'contact':
        route_to = 'support_or_callback'
        next_endpoint = '/api/public/leads'
        queue = 'support'
        sla_hours = 12
        auto_reply = 'Recibimos tu mensaje. Te responderemos por el canal indicado.'

    status_payload = intake_status_payload()
    service_line = _service_line_for_desired(desired)
    service_status = next((row for row in (status_payload.get('services') or []) if row.get('service') == service_line), {})
    if service_status:
        capacity_status = service_status.get('capacity_status') or capacity_status
        if service_status.get('capacity_status') == 'watch':
            auto_reply = f"{auto_reply} Cupos limitados por lanzamiento controlado."
        if service_status.get('capacity_status') == 'soft_cap_reached':
            route_to = 'waitlist_review' if desired in {'delivery', 'dispatch'} else route_to
            next_endpoint = '/api/public/intake/request' if desired in {'delivery', 'dispatch'} else next_endpoint
            queue = f"{queue}_waitlist"
            sla_hours = max(sla_hours, 12 if desired == 'delivery' else 24 if desired == 'dispatch' else sla_hours)
            auto_reply = 'Recibimos tu caso, pero este servicio está corriendo con cupo controlado. Entra a lista de espera priorizada.'

    slot = _pick_service_slot(service_line, priority, capacity_status, qualification)
    suggested_actions = _build_lead_actions(desired, route_to, priority, client_tier, capacity_status, slot, customer_history)
    if slot.get('sla_hours'):
        sla_hours = max(sla_hours, _int(slot.get('sla_hours'), sla_hours)) if capacity_status == 'soft_cap_reached' else _int(slot.get('sla_hours'), sla_hours)

    if desired == 'dispatch' and ('mudanza' in text_blob or volume >= 20):
        priority_reasons.append('dispatch_operacion_relevante')
    if desired == 'delivery' and ('cod' in text_blob or 'same day' in text_blob or 'express' in text_blob):
        priority_reasons.append('delivery_rapido')
    if desired in {'storage', 'fulfillment'} and ('picking' in text_blob or 'sku' in text_blob or 'inventario' in text_blob):
        priority_reasons.append('operacion_detallada')

    vertical_profiles = qualification.get('vertical_profiles') or {}
    client_tiers = qualification.get('client_tiers') or {}
    vertical_label = (vertical_profiles.get(vertical) or {}).get('label') or vertical.replace('_', ' ').title()
    client_tier_label = (client_tiers.get(client_tier) or {}).get('label') or client_tier.replace('_', ' ').title()

    service_label = (selected_campaign or {}).get('label') or next((row.get('label') for row in campaigns if row.get('service') == desired), desired.replace('_', ' '))
    campaign_label = (selected_campaign or {}).get('label') or ''
    recommended_page = (selected_campaign or {}).get('target_page') or next((row.get('target_page') for row in campaigns if row.get('service') == desired), '')
    human_next_step = {
        'order_quote': 'Cotizar y registrar la solicitud por el flujo rápido.',
        'transport_request': 'Pasar a cotización de carga y revisión controlada.',
        'commercial_callback': 'Escalar a diagnóstico operativo y propuesta comercial.',
        'network_onboarding': 'Validar postulación y dar respuesta de red.',
        'support_or_callback': 'Responder por soporte o llamada comercial.',
        'waitlist_review': 'Registrar el caso en lista de espera y dar respuesta priorizada.',
    }.get(route_to, 'Revisión comercial.')

    if campaign_reasons:
        human_next_step = f"{human_next_step} Ajuste de campaña: {'; '.join(campaign_reasons)}."

    return {
        'desired_service': desired,
        'service_label': service_label,
        'campaign_code': (selected_campaign or {}).get('code') or requested_campaign,
        'campaign_label': campaign_label,
        'campaign_fallback_reasons': campaign_reasons,
        'entrypoint': entrypoint,
        'route_to': route_to,
        'next_endpoint': next_endpoint,
        'queue': queue,
        'priority': priority,
        'priority_score': priority_score,
        'priority_reasons': priority_reasons,
        'vertical': vertical,
        'vertical_label': vertical_label,
        'client_tier': client_tier,
        'client_tier_label': client_tier_label,
        'customer_history': {
            'lead_hits': customer_history.get('lead_hits', 0),
            'order_hits': customer_history.get('order_hits', 0),
            'dispatch_hits': customer_history.get('dispatch_hits', 0),
            'is_existing_customer': bool(customer_history.get('is_existing_customer')),
            'is_recurrent': bool(customer_history.get('is_recurrent')),
            'inferred_account_tier': customer_history.get('inferred_account_tier') or '',
            'first_seen_at': customer_history.get('first_seen_at') or '',
            'last_seen_at': customer_history.get('last_seen_at') or '',
        },
        'slot_code': slot.get('code'),
        'slot_label': slot.get('label'),
        'slot_window': slot.get('window_label'),
        'sla_hours': sla_hours,
        'capacity_status': capacity_status,
        'source': source or 'website',
        'channel': channel or source or 'website',
        'auto_reply': auto_reply,
        'human_next_step': human_next_step,
        'recommended_page': recommended_page,
        'estimated_monthly_volume': volume,
        'suggested_actions': suggested_actions,
        'action_summary': _action_summary(suggested_actions),
        'accepting_new_requests': bool(service_status.get('accepting_new_requests', True)) if service_status else True,
        'active_shift': (status_payload.get('controls') or {}).get('active_shift'),
        'capacity_limit': service_status.get('limit') if service_status else None,
        'capacity_used': service_status.get('used') if service_status else None,
        'capacity_remaining': service_status.get('remaining') if service_status else None,
        'capacity_utilization_pct': service_status.get('utilization_pct') if service_status else None,
    }

