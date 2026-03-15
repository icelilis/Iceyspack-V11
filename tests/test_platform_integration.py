from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.settings import get_settings
from app.storage.mobile_store import USERS_PATH, AUTH_CHALLENGES_PATH, AUTH_TOKENS_PATH, ADDRESSES_PATH, DRIVER_STATE_PATH, PUSH_DEVICES_PATH

SETTINGS = get_settings()


def _cleanup_runtime() -> None:
    for path in [
        USERS_PATH,
        AUTH_CHALLENGES_PATH,
        AUTH_TOKENS_PATH,
        ADDRESSES_PATH,
        DRIVER_STATE_PATH,
        PUSH_DEVICES_PATH,
        SETTINGS.orders_dir / 'orders.json',
        SETTINGS.events_dir / 'events.jsonl',
        SETTINGS.billing_dir / 'invoices.json',
        SETTINGS.transport_requests_path,
        SETTINGS.cargo_quotes_path,
        SETTINGS.cargo_orders_path,
        SETTINGS.cargo_movements_path,
        SETTINGS.packages_hub_path,
        SETTINGS.hub_movements_path,
    ]:
        if path.exists():
            path.unlink()


def _login(client: TestClient, identifier: str, role: str) -> dict:
    otp = client.post('/api/auth/request-otp', json={'identifier': identifier, 'role': role})
    assert otp.status_code == 200
    code = otp.json()['dev_code']
    verify = client.post('/api/auth/verify-otp', json={'identifier': identifier, 'role': role, 'code': code, 'challenge_id': otp.json()['challenge_id']})
    assert verify.status_code == 200
    return verify.json()


def test_platform_bootstrap_and_private_network_flow() -> None:
    _cleanup_runtime()
    client = TestClient(app)

    public_cfg = client.get('/api/public/config')
    assert public_cfg.status_code == 200
    cfg = public_cfg.json()
    assert cfg['commercial_model'] == 'platform_logistics'
    assert cfg['network_mode'] == 'private'
    assert cfg['launch_stage'] == 'FASE_1'
    assert 'Dispatch de carga' in cfg['service_lines']
    assert any(row['key'] == 'storage' and row['enabled'] for row in cfg['service_catalog'])

    app_cfg = client.get('/api/public/app-config')
    assert app_cfg.status_code == 200
    app_payload = app_cfg.json()
    assert app_payload['dispatch_enabled'] is True
    assert app_payload['storage_enabled'] is True
    assert app_payload['launch_stage'] == 'FASE_1'

    system_map = client.get('/api/public/system-map')
    assert system_map.status_code == 200
    system_payload = system_map.json()
    assert system_payload['network_mode'] == 'private'
    assert 'clasificacion' in system_payload['order_flow']
    assert 'comision_transporte' in system_payload['monetization']

    customer_session = _login(client, '8094440004', 'customer')
    assert 'create_order' in customer_session['capabilities']
    assert customer_session['portal'] == 'cliente'
    customer_headers = {'Authorization': f"Bearer {customer_session['token']}"}

    order_resp = client.post(
        '/api/public/orders',
        json={
            'customer_name': 'Cliente Integrado',
            'customer_phone': '8094440004',
            'pickup_text': 'Villa Olga',
            'dropoff_text': 'Centro',
            'source': 'website',
            'request_type': 'delivery',
        },
    )
    assert order_resp.status_code == 200
    order = order_resp.json()
    order_id = order['order_id']
    assert order['hub_suggested']

    auth_me = client.get('/api/auth/me', headers=customer_headers)
    assert auth_me.status_code == 200
    assert 'track_order' in auth_me.json()['capabilities']

    customer_orders = client.get('/api/customer/orders', headers=customer_headers)
    assert customer_orders.status_code == 200
    assert any(item['order_id'] == order_id for item in customer_orders.json()['items'])

    proforma = client.get(f'/api/public/orders/{order_id}/proforma')
    assert proforma.status_code == 200
    assert proforma.json()['proforma']['order_id'] == order_id

    driver_session = _login(client, 'M-001', 'driver')
    assert 'view_assignments' in driver_session['capabilities']
    assert driver_session['portal'] == 'repartidor'
    driver_headers = {'Authorization': f"Bearer {driver_session['token']}"}

    assignments = client.get('/api/driver/assignments', headers=driver_headers)
    assert assignments.status_code == 200
    assert any(item['order_id'] == order_id for item in assignments.json()['items'])

    accept = client.post(f'/api/driver/assignments/{order_id}/accept', headers=driver_headers)
    assert accept.status_code == 200

    status = client.post(f'/api/driver/assignments/{order_id}/status', headers=driver_headers, json={'status': 'en_ruta'})
    assert status.status_code == 200

    location = client.post(f'/api/driver/assignments/{order_id}/location', headers=driver_headers, json={'latitude': 19.45, 'longitude': -70.69})
    assert location.status_code == 200

    tracking = client.get(f'/api/tracking/{order_id}')
    assert tracking.status_code == 200
    track_payload = tracking.json()
    assert track_payload['recent_locations'][-1]['latitude'] == 19.45

    transport_req = client.post(
        '/api/public/transport/requests',
        json={
            'cliente_nombre': 'Cliente Carga',
            'telefono': '8095554444',
            'origen_ciudad': 'Santiago',
            'origen_sector': 'Reparto Imperial',
            'destino_ciudad': 'Santo Domingo',
            'destino_sector': 'Los Prados',
            'tipo_servicio': 'mudanza',
            'tipo_carga': 'muebles',
            'tipo_camion_sugerido': 'camion_cerrado',
            'ayudantes_requeridos': 1,
            'descripcion': 'Flujo integrado',
        },
    )
    assert transport_req.status_code == 200
    solicitud_id = transport_req.json()['solicitud']['solicitud_id']

    transport_quote = client.post('/api/public/transport/quote', json={'solicitud_id': solicitud_id, 'km_estimados': 150, 'ayudantes': 1})
    assert transport_quote.status_code == 200
    assert transport_quote.json()['quote']['solicitud_id'] == solicitud_id
