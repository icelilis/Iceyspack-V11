from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_catalog_exposes_qualification_and_slots() -> None:
    client = TestClient(app)
    response = client.get('/api/public/intake/catalog')
    assert response.status_code == 200
    payload = response.json()
    qualification = payload.get('qualification') or {}
    assert 'delivery' in (qualification.get('service_slots') or {})
    assert 'enterprise' in (qualification.get('client_tiers') or {})
    assert 'ecommerce' in (qualification.get('vertical_profiles') or {})


def test_high_volume_ecommerce_gets_prioritized_slot() -> None:
    client = TestClient(app)
    response = client.post('/api/public/intake/request', json={
        'kind': 'business',
        'title': 'Fulfillment ecommerce alto volumen',
        'customer_name': 'Tienda Pro',
        'customer_phone': '8093330001',
        'city': 'Santiago',
        'desired_service': 'Fulfillment ecommerce',
        'source': 'website',
        'source_page': 'negocios.html',
        'campaign': 'FULFILLMENT_ECOM',
        'channel': 'website',
        'payload': {
            'Servicio de interes': 'Fulfillment ecommerce',
            'tipo_negocio': 'ecommerce',
            'pedidos_mes': '260',
            'Operacion actual': 'picking, sku, inventario',
        },
    })
    assert response.status_code == 200
    decision = response.json()['decision']
    assert decision['vertical'] == 'ecommerce'
    assert decision['client_tier'] == 'enterprise'
    assert decision['campaign_code'] == 'FULFILLMENT_ECOM'
    assert decision['priority'] in {'alta', 'urgente'}
    assert decision['slot_code']
    assert decision['slot_label']
    assert decision['priority_score'] >= 60


def test_campaign_rules_can_force_fallback() -> None:
    client = TestClient(app)
    response = client.post('/api/public/intake/request', json={
        'kind': 'business',
        'title': 'Fulfillment bajo volumen no elegible',
        'customer_name': 'Negocio Demo',
        'customer_phone': '8093330002',
        'city': 'Santiago',
        'desired_service': 'Fulfillment ecommerce',
        'source': 'website',
        'source_page': 'negocios.html',
        'campaign': 'FULFILLMENT_ECOM',
        'channel': 'website',
        'payload': {
            'Servicio de interes': 'Fulfillment ecommerce',
            'tipo_negocio': 'retail',
            'pedidos_mes': '5',
        },
    })
    assert response.status_code == 200
    decision = response.json()['decision']
    assert decision['campaign_code'] != 'FULFILLMENT_ECOM'
    assert decision['campaign_fallback_reasons']
    assert decision['vertical'] == 'retail'
    assert decision['client_tier'] == 'prospect'
