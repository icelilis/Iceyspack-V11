from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.settings import get_settings

SETTINGS = get_settings()


def _cleanup_leads() -> None:
    path = SETTINGS.leads_dir / 'leads.jsonl'
    if path.exists():
        path.unlink()


def test_public_intake_catalog_and_business_routing() -> None:
    _cleanup_leads()
    client = TestClient(app)

    catalog = client.get('/api/public/intake/catalog')
    assert catalog.status_code == 200
    payload = catalog.json()
    assert payload['launch_stage'] == 'FASE_1'
    assert payload['mode'] == 'controlled_launch'
    assert any(row['service'] == 'dispatch' for row in payload['campaigns'])

    intake = client.post('/api/public/intake/request', json={
        'kind': 'business',
        'title': 'Lead storage',
        'customer_name': 'Farmacia Demo',
        'customer_phone': '8097001111',
        'city': 'Santiago',
        'desired_service': 'Fulfillment / storage modular',
        'source': 'website',
        'source_page': 'negocios.html',
        'campaign': 'STORAGE_HUBS',
        'channel': 'website',
        'payload': {'Servicio de interes': 'Fulfillment / storage modular', 'pedidos_mes': '120', 'Operacion actual': 'storage + picking'}
    })
    assert intake.status_code == 200
    decision = intake.json()['decision']
    assert decision['desired_service'] == 'fulfillment'
    assert decision['route_to'] == 'commercial_callback'
    assert decision['queue'] == 'sales_ops'
    assert decision['priority'] in {'alta', 'urgente'}


def test_lead_dispatch_routing_uses_transport_request() -> None:
    _cleanup_leads()
    client = TestClient(app)

    lead = client.post('/api/public/leads', json={
        'kind': 'business',
        'title': 'Lead dispatch',
        'source': 'website',
        'source_page': 'negocios.html',
        'campaign': 'DISPATCH_SCL_STI',
        'desired_service': 'Dispatch de carga',
        'channel': 'website',
        'payload': {'Servicio de interes': 'Dispatch de carga', 'Ruta esperada': 'Santiago - Santo Domingo', 'pedidos_mes': '18'}
    })
    assert lead.status_code == 200
    decision = lead.json()['decision']
    assert decision['desired_service'] == 'dispatch'
    assert decision['route_to'] == 'transport_request'
    assert decision['next_endpoint'] == '/api/public/transport/requests'



def test_intake_catalog_exposes_campaign_metadata_and_human_step() -> None:
    client = TestClient(app)
    catalog = client.get('/api/public/intake/catalog')
    assert catalog.status_code == 200
    payload = catalog.json()
    assert payload['default_campaign'] == 'DELIVERY_ULTIMA_MILLA'
    assert any(row.get('target_page') for row in payload['campaigns'])
    assert any(row.get('key') == 'ecommerce' for row in payload['verticals'])

    lead = client.post('/api/public/leads', json={
        'kind': 'business',
        'title': 'Lead dispatch metadata',
        'source': 'website',
        'source_page': 'index.html',
        'campaign': 'DISPATCH_SCL_STI',
        'desired_service': 'Dispatch de carga',
        'channel': 'website',
        'payload': {'Servicio de interes': 'Dispatch de carga', 'Ruta esperada': 'Santiago - Santo Domingo'}
    })
    assert lead.status_code == 200
    decision = lead.json()['decision']
    assert decision['campaign_label']
    assert decision['service_label']
    assert decision['human_next_step']
    assert decision['recommended_page']
