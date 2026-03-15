from __future__ import annotations

from collections import Counter
from typing import Any

from app.storage.orders_store import list_orders


def build_daily_summary() -> dict[str, Any]:
    orders = list_orders()
    total_orders = len(orders)
    total_revenue = sum(float(o.get('price') or 0) for o in orders)
    total_cod = sum(float(o.get('cod_total') or 0) for o in orders)
    cod_pending = sum(float(o.get('cod_total') or 0) for o in orders if str(o.get('payment_status') or '').upper() not in {'DEPOSIT_REPORTED', 'UNPAID'})
    by_status = Counter(str(o.get('status') or 'UNKNOWN') for o in orders)
    by_route = Counter(str(o.get('route_type') or 'UNKNOWN') for o in orders)
    by_city = Counter(str(o.get('city') or 'UNKNOWN') for o in orders)
    by_transportista = Counter(str(o.get('transportista_name') or o.get('transportista_id') or 'UNKNOWN') for o in orders)
    by_tenant = Counter(str(o.get('tenant_id') or 'PARTICULAR') for o in orders)
    return {
        'total_orders': total_orders,
        'total_revenue': total_revenue,
        'total_cod': total_cod,
        'cod_pending': cod_pending,
        'by_status': dict(by_status),
        'by_route': dict(by_route),
        'by_city': dict(by_city),
        'by_transportista': dict(by_transportista),
        'by_tenant': dict(by_tenant),
    }
