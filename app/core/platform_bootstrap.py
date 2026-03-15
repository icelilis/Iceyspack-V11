from __future__ import annotations

from typing import Any

from app.data.loaders import load_config
from app.core.launch_intake import checklist_payload, intake_catalog_payload, intake_status_payload, launch_intake_config, lead_audit_payload, lead_board_payload, playbooks_payload


def _txt(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return _txt(value).lower() in {'1', 'true', 'si', 'sí', 'yes', 'activo'}


def _default_service_catalog(public: dict[str, Any], app_cfg: dict[str, Any], network: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            'key': 'dispatch',
            'label': 'Dispatch de carga',
            'enabled': _bool(network.get('dispatch_enabled'), True),
            'mode': 'private_network',
            'launch_phase': 'FASE_1',
        },
        {
            'key': 'delivery',
            'label': 'Delivery / última milla',
            'enabled': _bool(network.get('delivery_enabled'), True),
            'mode': 'hybrid_network',
            'launch_phase': 'FASE_1',
        },
        {
            'key': 'fulfillment',
            'label': 'Fulfillment',
            'enabled': _bool(public.get('storage_enabled'), True),
            'mode': 'hub_network',
            'launch_phase': 'FASE_1',
        },
        {
            'key': 'storage',
            'label': 'Storage modular',
            'enabled': _bool(public.get('storage_enabled'), True),
            'mode': 'hub_network',
            'launch_phase': 'FASE_1',
        },
        {
            'key': 'ecommerce',
            'label': 'Logística ecommerce',
            'enabled': _bool(network.get('ecommerce_enabled'), True),
            'mode': 'managed_service',
            'launch_phase': 'FASE_2',
        },
        {
            'key': 'app_customer',
            'label': 'Portal cliente',
            'enabled': _bool(app_cfg.get('customer_app_enabled'), True),
            'mode': 'digital_interface',
            'launch_phase': 'FASE_2',
        },
        {
            'key': 'app_driver',
            'label': 'Portal repartidor',
            'enabled': _bool(app_cfg.get('partner_app_enabled'), True),
            'mode': 'digital_interface',
            'launch_phase': 'FASE_2',
        },
    ]


def _default_launch_phases(active_hubs: list[str], primary_corridor: str) -> list[dict[str, Any]]:
    return [
        {
            'code': 'FASE_1',
            'name': 'Red privada inicial',
            'active': True,
            'focus': ['Dispatch', 'Delivery', 'Storage', 'Fulfillment'],
            'coverage': active_hubs,
            'corridor': primary_corridor,
        },
        {
            'code': 'FASE_2',
            'name': 'Expansión ecommerce y portales',
            'active': False,
            'focus': ['Portal cliente', 'Portal repartidor', 'Tracking ampliado'],
            'coverage': active_hubs,
            'corridor': primary_corridor,
        },
        {
            'code': 'FASE_3',
            'name': 'Red ampliada por invitación',
            'active': False,
            'focus': ['Nuevos hubs', 'Nuevos carriers', 'Marketplace semiprivado'],
            'coverage': ['Expansión nacional'],
            'corridor': 'Multicorredor',
        },
    ]


def role_capabilities() -> dict[str, list[str]]:
    return {
        'customer': [
            'quote_delivery',
            'create_order',
            'track_order',
            'view_proforma',
            'manage_addresses',
            'request_support',
        ],
        'driver': [
            'view_assignments',
            'accept_assignment',
            'update_status',
            'share_live_location',
            'report_incident',
            'upload_evidence',
        ],
        'hub_partner': [
            'receive_inventory',
            'place_inventory',
            'pick_items',
            'stage_dispatch',
            'report_hub_incident',
        ],
        'ops_admin': [
            'dispatch_board',
            'transport_quotes',
            'transport_orders',
            'hub_visibility',
            'workbook_sync',
            'runtime_audit',
        ],
    }


def portal_for_role(role: str) -> str:
    role_key = _txt(role).lower()
    return {
        'customer': 'cliente',
        'driver': 'repartidor',
        'hub_partner': 'hub',
        'ops_admin': 'operaciones',
        'admin': 'operaciones',
    }.get(role_key, 'general')


def bootstrap_payload() -> dict[str, Any]:
    config = load_config() or {}
    business = config.get('business') or {}
    public = config.get('public') or {}
    app_cfg = config.get('app') or {}
    network = config.get('network') or {}
    launch = config.get('launch') or {}

    company_name = _txt(business.get('company_name')) or 'IceysPack'
    legal_company_name = _txt(business.get('legal_company_name')) or 'IBL EIRL'
    support_phone = _txt(business.get('phone') or business.get('support_whatsapp'))
    support_email = _txt(business.get('contact_email'))
    contact_address = _txt(business.get('address'))
    network_mode = _txt(network.get('mode')) or 'private'
    commercial_model = _txt(network.get('commercial_model')) or 'platform_logistics'
    primary_corridor = _txt(network.get('primary_corridor')) or 'Santiago ↔ Santo Domingo'
    active_hubs = network.get('active_hubs') or ['Santiago', 'Santo Domingo']
    if not isinstance(active_hubs, list):
        active_hubs = ['Santiago', 'Santo Domingo']

    service_catalog = network.get('service_catalog') or _default_service_catalog(public, app_cfg, network)
    service_lines = [row.get('label') for row in service_catalog if row.get('enabled')]
    launch_stage = _txt(launch.get('stage')) or 'FASE_1'
    launch_phases = launch.get('phases') or _default_launch_phases(active_hubs, primary_corridor)
    available_channels = network.get('available_channels') or ['website', 'whatsapp', 'app']
    intake = intake_catalog_payload()
    intake_status = intake_status_payload()
    lead_board = lead_board_payload(limit=8)
    playbooks = playbooks_payload()
    checklist = checklist_payload()
    lead_audit = lead_audit_payload(limit=20)

    return {
        'company_name': company_name,
        'legal_company_name': legal_company_name,
        'support_phone': support_phone,
        'support_email': support_email,
        'contact_address': contact_address,
        'commercial_model': commercial_model,
        'network_mode': network_mode,
        'primary_corridor': primary_corridor,
        'active_hubs': active_hubs,
        'service_lines': service_lines,
        'service_catalog': service_catalog,
        'launch_stage': launch_stage,
        'launch_phases': launch_phases,
        'available_channels': available_channels,
        'role_capabilities': role_capabilities(),
        'intake': intake,
        'intake_status': intake_status,
        'lead_board': lead_board,
        'playbooks': playbooks,
        'checklist': checklist,
        'lead_audit': lead_audit,
        'public': public,
        'app': app_cfg,
        'business': business,
    }


def system_map_payload() -> dict[str, Any]:
    bootstrap = bootstrap_payload()
    return {
        'ok': True,
        'platform_name': bootstrap.get('company_name') or 'IceysPack',
        'legal_company_name': bootstrap.get('legal_company_name') or 'IBL EIRL',
        'launch_stage': bootstrap.get('launch_stage') or 'FASE_1',
        'network_mode': bootstrap.get('network_mode') or 'private',
        'commercial_model': bootstrap.get('commercial_model') or 'platform_logistics',
        'actors': [
            {'key': 'customer', 'label': 'Cliente / shipper'},
            {'key': 'iceyspack', 'label': 'IceysPack plataforma'},
            {'key': 'carrier', 'label': 'Transportista / red privada'},
            {'key': 'hub', 'label': 'Hub / aliado'},
            {'key': 'driver', 'label': 'Repartidor última milla'},
        ],
        'active_hubs': bootstrap.get('active_hubs') or [],
        'primary_corridor': bootstrap.get('primary_corridor') or '',
        'service_catalog': bootstrap.get('service_catalog') or [],
        'available_channels': bootstrap.get('available_channels') or [],
        'intake_status': bootstrap.get('intake_status') or {},
        'lead_board': bootstrap.get('lead_board') or {},
        'playbooks': bootstrap.get('playbooks') or {},
        'checklist': bootstrap.get('checklist') or {},
        'lead_audit': bootstrap.get('lead_audit') or {},
        'launch_phases': bootstrap.get('launch_phases') or [],
        'intake': bootstrap.get('intake') or launch_intake_config(),
        'order_flow': [
            'captacion',
            'clasificacion',
            'cotizacion',
            'asignacion',
            'ejecucion',
            'tracking',
            'cierre',
        ],
        'monetization': [
            'comision_transporte',
            'storage_fulfillment',
            'logistica_ecommerce',
            'membresias_red',
        ],
        'role_capabilities': bootstrap.get('role_capabilities') or {},
    }
