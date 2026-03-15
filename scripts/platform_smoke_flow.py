from __future__ import annotations

from pathlib import Path
from pprint import pprint
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from app.main import app


def _login(client: TestClient, identifier: str, role: str) -> dict:
    otp = client.post('/api/auth/request-otp', json={'identifier': identifier, 'role': role})
    otp.raise_for_status()
    payload = otp.json()
    verify = client.post('/api/auth/verify-otp', json={
        'identifier': identifier,
        'role': role,
        'code': payload['dev_code'],
        'challenge_id': payload['challenge_id'],
    })
    verify.raise_for_status()
    return verify.json()


def main() -> None:
    client = TestClient(app)

    public_cfg = client.get('/api/public/config').json()
    app_cfg = client.get('/api/public/app-config').json()
    system_map = client.get('/api/public/system-map').json()
    intake_status = client.get('/api/public/intake/status').json()
    release_audit = client.get('/api/public/release/audit').json()

    customer = _login(client, '8097770007', 'customer')
    driver = _login(client, 'M-001', 'driver')

    order = client.post('/api/public/orders', json={
        'customer_name': 'Smoke Cliente',
        'customer_phone': '8097770007',
        'pickup_text': 'Villa Olga',
        'dropoff_text': 'Centro',
        'source': 'app',
        'request_type': 'delivery',
    }).json()

    driver_headers = {'Authorization': f"Bearer {driver['token']}"}
    client.post(f"/api/driver/assignments/{order['order_id']}/accept", headers=driver_headers)
    client.post(f"/api/driver/assignments/{order['order_id']}/status", headers=driver_headers, json={'status': 'en_ruta'})
    client.post(f"/api/driver/assignments/{order['order_id']}/location", headers=driver_headers, json={'latitude': 19.45, 'longitude': -70.69})

    tracking = client.get(f"/api/tracking/{order['order_id']}").json()
    proforma = client.get(f"/api/public/orders/{order['order_id']}/proforma").json()

    intake = client.post('/api/public/intake/request', json={
        'kind': 'business',
        'title': 'Smoke intake',
        'customer_name': 'Cliente Smoke',
        'customer_phone': '8095550000',
        'city': 'Santiago',
        'desired_service': 'Fulfillment / storage modular',
        'source': 'website',
        'source_page': 'negocios.html',
        'campaign': 'FULFILLMENT_ECOM',
        'channel': 'website',
        'payload': {'Servicio de interes': 'Fulfillment / storage modular', 'pedidos_mes': '80'}
    })
    intake.raise_for_status()

    summary = {
        'launch_stage': public_cfg.get('launch_stage'),
        'network_mode': public_cfg.get('network_mode'),
        'primary_corridor': public_cfg.get('primary_corridor'),
        'services': public_cfg.get('service_lines'),
        'customer_portal': customer.get('portal'),
        'driver_portal': driver.get('portal'),
        'order_id': order.get('order_id'),
        'tracking_status': tracking.get('public_status'),
        'recent_points': len(tracking.get('recent_locations') or []),
        'invoice_id': (proforma.get('proforma') or {}).get('invoice_id'),
        'monetization': system_map.get('monetization'),
        'dispatch_enabled': app_cfg.get('dispatch_enabled'),
        'storage_enabled': app_cfg.get('storage_enabled'),
        'intake_route': intake.json().get('decision', {}).get('route_to'),
        'intake_queue': intake.json().get('decision', {}).get('queue'),
        'intake_priority': intake.json().get('decision', {}).get('priority'),
        'intake_slot': intake.json().get('decision', {}).get('slot_label'),
        'launch_alerts': intake_status.get('alerts'),
        'delivery_capacity_status': next((row.get('capacity_status') for row in intake_status.get('services', []) if row.get('service') == 'delivery'), None),
        'active_shift': (intake_status.get('controls') or {}).get('active_shift_label') or (intake_status.get('controls') or {}).get('active_shift'),
        'critical_corridors': intake_status.get('summary', {}).get('critical_corridors'),
        'critical_hubs': intake_status.get('summary', {}).get('critical_hubs'),
        'campaign_cards': len(intake_status.get('campaigns') or []),
        'release_state': (release_audit.get('version_closure') or {}).get('state'),
        'release_required_pending': release_audit.get('summary', {}).get('required_pending'),
        'release_routes': release_audit.get('summary', {}).get('total_routes'),
    }
    pprint(summary)


if __name__ == '__main__':
    main()
