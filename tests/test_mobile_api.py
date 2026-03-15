from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.settings import get_settings
from app.storage.mobile_store import USERS_PATH, AUTH_CHALLENGES_PATH, AUTH_TOKENS_PATH, ADDRESSES_PATH, DRIVER_STATE_PATH, PUSH_DEVICES_PATH
from app.storage.orders_store import list_orders

SETTINGS = get_settings()


def _cleanup_mobile_runtime() -> None:
    for path in [USERS_PATH, AUTH_CHALLENGES_PATH, AUTH_TOKENS_PATH, ADDRESSES_PATH, DRIVER_STATE_PATH, PUSH_DEVICES_PATH]:
        if path.exists():
            path.unlink()


def _login(client: TestClient, identifier: str, role: str) -> dict:
    otp = client.post('/api/auth/request-otp', json={'identifier': identifier, 'role': role})
    assert otp.status_code == 200
    code = otp.json()['dev_code']
    verify = client.post('/api/auth/verify-otp', json={'identifier': identifier, 'role': role, 'code': code, 'challenge_id': otp.json()['challenge_id']})
    assert verify.status_code == 200
    return verify.json()


def test_customer_auth_addresses_and_orders_flow() -> None:
    _cleanup_mobile_runtime()
    client = TestClient(app)

    session = _login(client, '8091110001', 'customer')
    headers = {'Authorization': f"Bearer {session['token']}"}

    create = client.post(
        '/api/public/orders',
        json={
            'customer_name': 'Cliente App',
            'customer_phone': '8091110001',
            'pickup_text': 'Villa Olga',
            'dropoff_text': 'Pekín',
            'source': 'app',
        },
    )
    assert create.status_code == 200
    order = create.json()
    assert order['order_id']

    me = client.get('/api/auth/me', headers=headers)
    assert me.status_code == 200
    assert me.json()['role'] == 'customer'

    save_addr = client.post('/api/customer/addresses', headers=headers, json={'label': 'Casa', 'address': 'Villa Olga', 'city': 'Santiago'})
    assert save_addr.status_code == 200
    assert save_addr.json()['label'] == 'Casa'

    orders = client.get('/api/customer/orders', headers=headers)
    assert orders.status_code == 200
    items = orders.json()['items']
    assert any(item['order_id'] == order['order_id'] for item in items)


def test_driver_accepts_updates_location_and_incident() -> None:
    _cleanup_mobile_runtime()
    client = TestClient(app)

    create = client.post(
        '/api/public/orders',
        json={
            'customer_name': 'Cliente Driver',
            'customer_phone': '8092220002',
            'pickup_text': 'Villa Olga',
            'dropoff_text': 'Pekín',
            'source': 'app',
        },
    )
    assert create.status_code == 200
    order_id = create.json()['order_id']

    session = _login(client, 'M-001', 'driver')
    headers = {'Authorization': f"Bearer {session['token']}"}

    assignments = client.get('/api/driver/assignments', headers=headers)
    assert assignments.status_code == 200
    assert any(item['order_id'] == order_id for item in assignments.json()['items'])

    accept = client.post(f'/api/driver/assignments/{order_id}/accept', headers=headers)
    assert accept.status_code == 200

    status = client.post(f'/api/driver/assignments/{order_id}/status', headers=headers, json={'status': 'en_ruta'})
    assert status.status_code == 200
    assert status.json()['assignment']['status'] == 'IN_TRANSIT'

    location = client.post(f'/api/driver/assignments/{order_id}/location', headers=headers, json={'latitude': 19.45, 'longitude': -70.69})
    assert location.status_code == 200
    assert location.json()['last_location']['latitude'] == 19.45

    incident = client.post(f'/api/driver/assignments/{order_id}/incident', headers=headers, json={'note': 'Tapón fuerte'})
    assert incident.status_code == 200

    tracking = client.get(f'/api/tracking/{order_id}')
    assert tracking.status_code == 200
    assert tracking.json()['last_location']['longitude'] == -70.69
    assert tracking.json()['recent_locations'][-1]['longitude'] == -70.69

    detail = client.get(f'/api/driver/assignments/{order_id}', headers=headers)
    assert detail.status_code == 200
    assert detail.json()['recent_locations'][-1]['latitude'] == 19.45



def test_request_otp_hides_dev_code_when_disabled(monkeypatch) -> None:
    _cleanup_mobile_runtime()
    from app.settings import get_settings
    get_settings.cache_clear()
    monkeypatch.setenv('APP_ENV', 'production')
    monkeypatch.setenv('AUTH_RETURN_DEV_OTP', 'false')
    try:
        client = TestClient(app)
        resp = client.post('/api/auth/request-otp', json={'identifier': '8093330003', 'role': 'customer'})
        assert resp.status_code == 200
        payload = resp.json()
        assert 'challenge_id' in payload
        assert 'dev_code' not in payload
    finally:
        monkeypatch.delenv('AUTH_RETURN_DEV_OTP', raising=False)
        monkeypatch.delenv('APP_ENV', raising=False)
        get_settings.cache_clear()
