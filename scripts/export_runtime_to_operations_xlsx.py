from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

BASE_DIR = Path(__file__).resolve().parent.parent
RUNTIME_DIR = BASE_DIR / 'runtime'


def _read_json(path: Path, default: Any):
    if not path.exists():
        return default
    with path.open('r', encoding='utf-8') as f:
        return json.load(f)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open('r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _sheet_headers(ws) -> dict[str, int]:
    return {str(cell.value).strip(): idx for idx, cell in enumerate(ws[1], start=1) if cell.value}


def _clear_body(ws) -> None:
    if ws.max_row > 1:
        ws.delete_rows(2, ws.max_row - 1)


def _write_rows(ws, rows: list[dict[str, Any]], mapping: dict[str, str]) -> int:
    headers = _sheet_headers(ws)
    current_row = 2
    for row in rows:
        for field, header in mapping.items():
            col = headers.get(header)
            if not col:
                continue
            ws.cell(row=current_row, column=col).value = row.get(field)
        current_row += 1
    return max(0, current_row - 2)


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit('Usage: python scripts/export_runtime_to_operations_xlsx.py <template.xlsx> <output.xlsx>')

    template = Path(sys.argv[1])
    output = Path(sys.argv[2])
    if not template.exists():
        raise SystemExit(f'Template not found: {template}')

    wb = load_workbook(template)

    orders = _read_json(RUNTIME_DIR / 'orders' / 'orders.json', [])
    events = _read_jsonl(RUNTIME_DIR / 'events' / 'events.jsonl')
    leads = _read_jsonl(RUNTIME_DIR / 'leads' / 'leads.jsonl')
    sessions = []
    sessions_dir = RUNTIME_DIR / 'sessions'
    if sessions_dir.exists():
        for path in sorted(sessions_dir.glob('*.json')):
            session = _read_json(path, {})
            session['session_id'] = path.stem
            sessions.append(session)

    if 'ORDENES' in wb.sheetnames:
        ws = wb['ORDENES']
        _clear_body(ws)
        _write_rows(ws, orders, {
            'order_id': 'pedido_id',
            'created_at': 'fecha_hora',
            'tenant_id': 'tenant_id',
            'customer_name': 'cliente_nombre',
            'customer_phone': 'cliente_whatsapp',
            'pickup_text': 'recogida',
            'dropoff_text': 'entrega',
            'pickup_zone': 'zona_origen',
            'dropoff_zone': 'zona_destino',
            'price': 'precio_total_RD$',
            'fee_platform_pct': 'porcentaje_comision',
            'payout_courier': 'monto_repartidor_RD$',
            'cod_total': 'cod_total_RD$',
            'transportista_id': 'transportista_id',
            'status': 'estado',
            'tracking_url': 'tracking_id',
            'notes': 'observaciones',
            'channel': 'v2__source_channel',
            'route_type': 'v2__route_type',
        })

    if 'EVENTOS' in wb.sheetnames:
        ws = wb['EVENTOS']
        _clear_body(ws)
        _write_rows(ws, events, {
            'timestamp': 'timestamp',
            'order_id': 'pedido_id',
            'event': 'event',
            'actor_role': 'actor_role',
            'actor_phone': 'actor_id',
            'order_id': 'v2__order_id',
            'timestamp': 'v2__timestamp',
            'event': 'v2__event_type',
        })

    if 'LEADS' in wb.sheetnames:
        ws = wb['LEADS']
        _clear_body(ws)
        _write_rows(ws, leads, {
            'timestamp': 'timestamp',
            'kind': 'kind',
        })

    if 'SESSIONS' in wb.sheetnames:
        ws = wb['SESSIONS']
        _clear_body(ws)
        _write_rows(ws, sessions, {
            'session_id': 'session_id',
            'stage': 'status',
            'profile_name': 'nombre',
            'pickup_text': 'pick_text',
            'dropoff_text': 'drop_text',
            'pickup_zone': 'pick_zone',
            'dropoff_zone': 'drop_zone',
            'price': 'price',
            'cod_total': 'cod_total',
            'tenant_id': 'tenant_id',
        })

    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)
    print(f'Exported runtime snapshot -> {output}')


if __name__ == '__main__':
    main()
