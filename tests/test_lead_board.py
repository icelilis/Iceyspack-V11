from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_existing_customer_history_promotes_priority_flags() -> None:
    client = TestClient(app)
    order = client.post('/api/public/orders', json={
        'customer_name': 'Cliente Existente',
        'customer_phone': '8097771000',
        'pickup_text': 'Villa Olga',
        'dropoff_text': 'Los Jardines',
        'city': 'Santiago',
        'notes': 'Pedido previo',
        'source': 'website',
    })
    assert order.status_code == 200

    response = client.post('/api/public/intake/request', json={
        'kind': 'business',
        'title': 'Lead delivery existente',
        'customer_name': 'Cliente Existente',
        'customer_phone': '8097771000',
        'city': 'Santiago',
        'desired_service': 'Delivery / última milla',
        'source': 'website',
        'source_page': 'index.html',
        'campaign': 'DELIVERY_ULTIMA_MILLA',
        'channel': 'website',
        'payload': {
            'Servicio de interes': 'Delivery / última milla',
            'tipo_negocio': 'retail',
            'pedidos_mes': '6',
            'prioridad': 'same day',
        },
    })
    assert response.status_code == 200
    decision = response.json()['decision']
    assert decision['customer_history']['is_existing_customer'] is True
    assert decision['client_tier'] in {'pyme', 'cuenta_clave', 'enterprise'}
    assert any('cliente_existente' in reason for reason in decision['priority_reasons'])
    assert any(action['code'] == 'escalate_existing' for action in decision['suggested_actions'])


def test_lead_board_exposes_recurrent_lead_actions() -> None:
    client = TestClient(app)
    payload = {
        'kind': 'business',
        'title': 'Lead fulfillment recurrente',
        'customer_name': 'Tienda Repite',
        'customer_phone': '8097772000',
        'city': 'Santiago',
        'desired_service': 'Fulfillment ecommerce',
        'source': 'website',
        'source_page': 'negocios.html',
        'campaign': 'FULFILLMENT_ECOM',
        'channel': 'website',
        'payload': {
            'Servicio de interes': 'Fulfillment ecommerce',
            'tipo_negocio': 'ecommerce',
            'pedidos_mes': '55',
            'Operacion actual': 'sku, inventario, picking',
        },
    }
    for _ in range(3):
        response = client.post('/api/public/intake/request', json=payload)
        assert response.status_code == 200

    decision = response.json()['decision']
    assert decision['customer_history']['is_recurrent'] is True
    assert any('cliente_recurrente' in reason or 'recurrente' in reason for reason in decision['priority_reasons'])

    board = client.get('/api/public/intake/board?limit=10')
    assert board.status_code == 200
    payload = board.json()
    assert payload['summary']['recurrentes'] >= 1
    recurrent = next(row for row in payload['leads'] if row['customer_phone'] == '8097772000')
    assert recurrent['history']['is_recurrent'] is True
    assert recurrent['action_summary']
    assert any(action['code'] in {'escalate_existing', 'prepare_diagnostic', 'assign_key_account'} for action in recurrent['suggested_actions'])
