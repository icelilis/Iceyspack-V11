from fastapi.testclient import TestClient
from app.main import app


def test_health():
    client = TestClient(app)
    r = client.get('/health')
    assert r.status_code == 200
    assert r.json()['ok'] is True


def test_meta_verify_rejects_without_token():
    client = TestClient(app)
    r = client.get('/webhook/meta/whatsapp', params={'hub.mode': 'subscribe', 'hub.verify_token': 'bad', 'hub.challenge': '123'})
    assert r.status_code == 403


def test_legacy_request_works_for_order():
    client = TestClient(app)
    r = client.post('/api/request', json={'Nombre': 'Ana', 'Telefono': '1809', 'Recogida': 'Villa Olga', 'Entrega': 'Pekin', 'COD': 'No'})
    assert r.status_code == 200
    assert r.json()['order_id'].startswith('IP-')


def test_one_shot_message_quote_flow():
    client = TestClient(app)
    client.post('/api/messages/inbound', json={'from_number': '18095550011', 'body': 'hola'})
    r = client.post('/api/messages/inbound', json={'from_number': '18095550011', 'body': 'villa olga a pekin'})
    assert r.status_code == 200
    assert 'Envío estimado' in r.json()['reply']
