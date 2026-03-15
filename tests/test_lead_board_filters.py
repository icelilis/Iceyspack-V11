from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def _create_dispatch_lead(client: TestClient, phone: str) -> str:
    response = client.post('/api/public/intake/request', json={
        'kind': 'business',
        'title': 'Lead dispatch filtrable',
        'customer_name': 'Cliente Dispatch',
        'customer_phone': phone,
        'city': 'Santiago',
        'desired_service': 'Dispatch de carga',
        'source': 'website',
        'source_page': 'negocios.html',
        'campaign': 'DISPATCH_SCL_STI',
        'channel': 'website',
        'payload': {
            'Servicio de interes': 'Dispatch de carga',
            'tipo_negocio': 'importacion',
            'pedidos_mes': '30',
        },
    })
    assert response.status_code == 200
    return response.json()['lead']['payload']['lead_id']


def test_board_filters_by_owner_and_status() -> None:
    client = TestClient(app)
    lead_id = _create_dispatch_lead(client, '8098884000')

    action = client.post('/api/public/intake/board/action', json={
        'lead_id': lead_id,
        'action_code': 'claim_owner',
        'assignee': 'ops_dispatch',
        'outcome': 'claimed',
        'next_step': 'Confirmar corredor',
        'lead_status': 'assigned',
    })
    assert action.status_code == 200

    board = client.get('/api/public/intake/board?owner=ops_dispatch&lead_status=assigned&service=dispatch')
    assert board.status_code == 200
    payload = board.json()
    assert payload['filters']['owner'] == 'ops_dispatch'
    assert payload['filters']['lead_status'] == 'assigned'
    assert any(item['lead_id'] == lead_id for item in payload['leads'])


def test_audit_and_checklist_endpoints_expose_operational_views() -> None:
    client = TestClient(app)
    lead_id = _create_dispatch_lead(client, '8098884001')
    client.post('/api/public/intake/board/action', json={
        'lead_id': lead_id,
        'action_code': 'schedule_callback',
        'assignee': 'sales_ops',
        'outcome': 'callback_scheduled',
        'next_step': 'Llamar hoy',
        'lead_status': 'callback_pending',
    })

    audit = client.get(f'/api/public/intake/audit?lead_id={lead_id}')
    assert audit.status_code == 200
    audit_payload = audit.json()
    assert audit_payload['lead_id'] == lead_id
    assert audit_payload['summary']['total_actions'] >= 1
    assert audit_payload['actions'][0]['lead_status'] == 'callback_pending'

    checklist = client.get('/api/public/intake/checklist')
    assert checklist.status_code == 200
    checklist_payload = checklist.json()
    assert checklist_payload['ok'] is True
    assert checklist_payload['summary']['total'] >= 1
    assert checklist_payload['sections']
