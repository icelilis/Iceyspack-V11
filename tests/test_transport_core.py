from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.settings import get_settings
from app.storage.repository import ensure_runtime_dirs

SETTINGS = get_settings()


def _cleanup_transport() -> None:
    for path in [
        SETTINGS.transport_requests_path,
        SETTINGS.cargo_quotes_path,
        SETTINGS.cargo_orders_path,
        SETTINGS.cargo_movements_path,
    ]:
        if path.exists():
            path.unlink()


def test_transport_request_quote_order_and_movement_flow() -> None:
    ensure_runtime_dirs()
    _cleanup_transport()
    client = TestClient(app)
    headers = {'x-admin-token': SETTINGS.admin_token}

    req_resp = client.post(
        '/api/public/transport/requests',
        json={
            'cliente_nombre': 'Cliente Carga',
            'telefono': '8095554444',
            'origen_ciudad': 'Santiago',
            'origen_sector': 'Reparto Imperial',
            'destino_ciudad': 'Santiago',
            'destino_sector': 'Centro',
            'tipo_servicio': 'mudanza',
            'tipo_carga': 'muebles',
            'tipo_camion_sugerido': 'camion_cerrado',
            'ayudantes_requeridos': 2,
            'descripcion': 'Mudanza de prueba',
        },
    )
    assert req_resp.status_code == 200
    solicitud = req_resp.json()['solicitud']
    assert solicitud['solicitud_id'].startswith('SOL-')

    quote_resp = client.post(
        '/api/admin/transport/quotes',
        headers=headers,
        json={
            'solicitud_id': solicitud['solicitud_id'],
            'km_estimados': 8,
            'ayudantes': 2,
            'piso_origen': 1,
            'piso_destino': 2,
            'horas_espera': 1,
        },
    )
    assert quote_resp.status_code == 200
    quote = quote_resp.json()['quote']
    assert quote['cotizacion_id'].startswith('COT-')

    order_resp = client.post(
        '/api/admin/transport/orders',
        headers=headers,
        json={
            'cotizacion_id': quote['cotizacion_id'],
            'fecha_programada': '2026-03-09',
            'transportista_carga_id': 'TRC-DEMO-001',
            'camion_id': 'CAM-DEMO-001',
            'direccion_origen': 'Calle 1',
            'direccion_destino': 'Calle 2',
            'observacion': 'Programar temprano',
        },
    )
    assert order_resp.status_code == 200
    cargo_order = order_resp.json()['orden_carga']
    assert cargo_order['orden_carga_id'].startswith('OCG-')

    mov_resp = client.post(
        '/api/admin/transport/movements',
        headers=headers,
        json={
            'orden_carga_id': cargo_order['orden_carga_id'],
            'estado_nuevo': 'ASIGNADA',
            'transportista_carga_id': 'TRC-DEMO-001',
            'camion_id': 'CAM-DEMO-001',
            'usuario': 'tester',
            'observacion': 'Asignada al aliado demo',
        },
    )
    assert mov_resp.status_code == 200
    assert mov_resp.json()['orden_carga']['estado_orden_carga'] == 'ASIGNADA'

    list_resp = client.get('/api/admin/transport/requests', headers=headers)
    assert list_resp.status_code == 200
    assert any(row['solicitud_id'] == solicitud['solicitud_id'] for row in list_resp.json())
