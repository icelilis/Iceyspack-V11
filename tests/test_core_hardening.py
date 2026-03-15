from __future__ import annotations

from pathlib import Path
from shutil import copyfile

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.core.quote_engine import cod_allowed_for_city
from app.main import app
from app.services import operations_sync
from app.settings import get_settings
from app.storage.repository import ensure_runtime_dirs

SETTINGS = get_settings()


def _reset_runtime() -> None:
    for rel in [
        'orders/orders.json',
        'events/events.jsonl',
        'billing/invoices.json',
        'transport/requests_transport.json',
        'transport/quotes_cargo.json',
        'transport/orders_cargo.json',
        'transport/movements_cargo.jsonl',
    ]:
        path = Path(__file__).resolve().parent.parent / 'runtime' / rel
        if path.exists():
            path.unlink()


def test_cod_city_list_defaults_to_enabled() -> None:
    assert cod_allowed_for_city('Santiago') is True
    assert cod_allowed_for_city('Moca') is True


def test_order_creation_generates_proforma_and_syncs_facturas(tmp_path) -> None:
    ensure_runtime_dirs()
    _reset_runtime()
    template = Path(__file__).resolve().parent.parent / 'workbooks' / 'IceysPack_Operaciones_Santiago_PRO.xlsx'
    target = tmp_path / 'ops_invoice.xlsx'
    copyfile(template, target)
    original_resolver = operations_sync.resolve_operations_workbook_path
    operations_sync.resolve_operations_workbook_path = lambda: target
    try:
        client = TestClient(app)
        resp = client.post(
            '/api/public/orders',
            json={
                'customer_name': 'Ana Factura',
                'customer_phone': '18095550099',
                'pickup_text': 'Villa Olga',
                'dropoff_text': 'Pekin',
                'city': 'Santiago',
                'source': 'website',
            },
        )
        assert resp.status_code == 200
        order = resp.json()
        assert order['proforma']['invoice_id'].startswith('FAC-')
        assert order['proforma']['order_id'] == order['order_id']

        proforma_resp = client.get(f"/api/public/orders/{order['order_id']}/proforma")
        assert proforma_resp.status_code == 200
        assert proforma_resp.json()['proforma']['invoice_id'] == order['proforma']['invoice_id']

        operations_sync.sync_operations_workbook(reason='test_invoice_sync')
        wb = load_workbook(target, read_only=True)
        ws = wb['FACTURAS']
        rows = list(ws.iter_rows(min_row=2, max_row=50, values_only=True))
        assert any((row[0] == order['proforma']['invoice_id'] and row[1] == order['order_id']) for row in rows if row)
    finally:
        operations_sync.resolve_operations_workbook_path = original_resolver


def test_transport_quote_uses_defaults_when_master_tariff_is_blank() -> None:
    ensure_runtime_dirs()
    _reset_runtime()
    client = TestClient(app)
    headers = {'x-admin-token': SETTINGS.admin_token}
    req_resp = client.post(
        '/api/public/transport/requests',
        json={
            'cliente_nombre': 'Cliente Carga',
            'telefono': '8095554444',
            'origen_ciudad': 'Santiago',
            'destino_ciudad': 'Santiago',
            'tipo_servicio': 'mudanza',
            'tipo_camion_sugerido': 'camion_cerrado',
            'ayudantes_requeridos': 2,
        },
    )
    solicitud_id = req_resp.json()['solicitud']['solicitud_id']
    quote_resp = client.post(
        '/api/admin/transport/quotes',
        headers=headers,
        json={
            'solicitud_id': solicitud_id,
            'km_estimados': 8,
            'ayudantes': 2,
            'piso_origen': 1,
            'piso_destino': 2,
            'horas_espera': 1,
        },
    )
    assert quote_resp.status_code == 200
    quote = quote_resp.json()['quote']
    assert quote['total_estimado_RD$'] > 0
    assert quote['pricing_source'] == 'fallback_defaults'
    assert quote['needs_review'] is True



def test_health_reports_dev_otp_warning_when_enabled(monkeypatch) -> None:
    monkeypatch.setenv('APP_ENV', 'development')
    monkeypatch.setenv('AUTH_RETURN_DEV_OTP', 'true')
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        resp = client.get('/health/ready')
        assert resp.status_code == 200
        warnings = resp.json()['warnings']
        assert any('AUTH_RETURN_DEV_OTP' in item for item in warnings)
    finally:
        monkeypatch.delenv('AUTH_RETURN_DEV_OTP', raising=False)
        monkeypatch.delenv('APP_ENV', raising=False)
        get_settings.cache_clear()
