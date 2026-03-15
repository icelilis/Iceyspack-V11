from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app



def test_intake_playbooks_endpoint_exposes_defaults() -> None:
    client = TestClient(app)
    response = client.get('/api/public/intake/playbooks')
    assert response.status_code == 200
    payload = response.json()
    assert payload['ok'] is True
    assert 'playbooks' in payload
    assert 'key_account_fast_track' in payload['playbooks']
    assert 'default_owner_by_queue' in payload



def test_lead_board_action_updates_latest_action_and_owner() -> None:
    client = TestClient(app)
    create = client.post('/api/public/intake/request', json={
        'kind': 'business',
        'title': 'Lead dispatch accionable',
        'customer_name': 'Importadora Norte',
        'customer_phone': '8097773000',
        'city': 'Santiago',
        'desired_service': 'Dispatch de carga',
        'source': 'website',
        'source_page': 'negocios.html',
        'campaign': 'DISPATCH_SCL_STI',
        'channel': 'website',
        'payload': {
            'Servicio de interes': 'Dispatch de carga',
            'tipo_negocio': 'importacion',
            'pedidos_mes': '45',
        },
    })
    assert create.status_code == 200
    lead_id = create.json()['lead']['payload']['lead_id']

    action = client.post('/api/public/intake/board/action', json={
        'lead_id': lead_id,
        'action_code': 'claim_owner',
        'assignee': 'ops_dispatch',
        'note': 'Tomado por operaciones.',
        'outcome': 'claimed',
        'next_step': 'Llamar para confirmar corredor.',
    })
    assert action.status_code == 200
    payload = action.json()
    assert payload['ok'] is True

    board = client.get('/api/public/intake/board?limit=10')
    assert board.status_code == 200
    row = next(item for item in board.json()['leads'] if item['lead_id'] == lead_id)
    assert row['owner'] == 'ops_dispatch'
    assert row['latest_action']['action_code'] == 'claim_owner'
    assert row['latest_action']['outcome'] == 'claimed'
    assert row['playbooks']
