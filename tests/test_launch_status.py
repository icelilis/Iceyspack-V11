from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.settings import get_settings
from app.core import launch_intake

SETTINGS = get_settings()


def _cleanup_runtime() -> None:
    for path in [
        SETTINGS.leads_dir / 'leads.jsonl',
        SETTINGS.orders_dir / 'orders.json',
        SETTINGS.transport_requests_path,
    ]:
        if path.exists():
            path.unlink()


def test_public_intake_status_exposes_services_and_queues() -> None:
    _cleanup_runtime()
    client = TestClient(app)

    client.post('/api/public/orders', json={
        'customer_name': 'Cliente Launch',
        'customer_phone': '8091239999',
        'pickup_text': 'Villa Olga',
        'dropoff_text': 'Centro',
        'source': 'website',
        'request_type': 'delivery',
    })
    client.post('/api/public/transport/requests', json={
        'cliente_nombre': 'Carga Launch',
        'telefono': '8098882222',
        'origen_ciudad': 'Santiago',
        'destino_ciudad': 'Santo Domingo',
        'tipo_servicio': 'mudanza',
        'descripcion': 'Ruta de prueba',
    })

    response = client.get('/api/public/intake/status')
    assert response.status_code == 200
    payload = response.json()
    assert payload['ok'] is True
    assert any(row['service'] == 'delivery' for row in payload['services'])
    assert any(row['queue'] == 'ops_dispatch' for row in payload['queues'])


def test_dispatch_goes_to_waitlist_when_soft_cap_reached(monkeypatch) -> None:
    now = launch_intake._utcnow().isoformat()
    monkeypatch.setattr(launch_intake, '_load_transport_requests', lambda: [{'fecha': now, 'estado_solicitud': 'NUEVA'} for _ in range(12)])
    monkeypatch.setattr(launch_intake, '_load_orders', lambda: [])
    monkeypatch.setattr(launch_intake, '_load_leads_rows', lambda: [])

    decision = launch_intake.evaluate_intake('business', 'Dispatch de carga', {'Servicio de interes': 'Dispatch de carga'}, 'website', 'website')
    assert decision['capacity_status'] == 'soft_cap_reached'
    assert decision['queue'] == 'ops_dispatch_waitlist'
    assert decision['accepting_new_requests'] is False
    assert decision['route_to'] == 'waitlist_review'
