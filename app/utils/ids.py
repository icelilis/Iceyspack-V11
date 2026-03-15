from __future__ import annotations
import secrets
from app.settings import get_settings
from app.utils.time import utc_now_compact_date


def new_order_id() -> str:
    s = get_settings()
    return f"{s.order_id_prefix}-{utc_now_compact_date()}-{secrets.randbelow(9000)+1000}"


def new_package_id(order_id: str | None = None) -> str:
    s = get_settings()
    if order_id:
        safe = str(order_id).strip().upper().replace(f'{s.order_id_prefix}-', '')
        return f'{s.package_id_prefix}-{safe}'
    return f"{s.package_id_prefix}-{utc_now_compact_date()}-{secrets.randbelow(900000)+100000}"


def new_movement_id(prefix: str | None = None) -> str:
    s = get_settings()
    pre = (prefix or s.movement_id_prefix or 'MOV').strip().upper()
    return f"{pre}-{utc_now_compact_date()}-{secrets.randbelow(900000)+100000}"


def new_invoice_id() -> str:
    return new_movement_id('FAC')
