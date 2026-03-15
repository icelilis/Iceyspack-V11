from __future__ import annotations

from typing import Any

STATUS_PUBLIC_LABELS: dict[str, str] = {
    'CREATED': 'Pedido creado',
    'QUOTED': 'Cotizado',
    'DISPATCHED': 'Buscando repartidor',
    'ASSIGNED': 'Asignado',
    'PICKED_UP': 'Recogido',
    'IN_TRANSIT': 'En camino',
    'DELIVERED': 'Entregado',
    'CANCELLED': 'Cancelado',
    'COD_COLLECTED': 'Cobrado al cliente',
    'DEPOSIT_REPORTED': 'Depósito reportado',
}

STATUS_PUBLIC_SHORT: dict[str, str] = {
    'CREATED': 'CREADO',
    'QUOTED': 'COTIZADO',
    'DISPATCHED': 'BUSCANDO_REPARTIDOR',
    'ASSIGNED': 'ASIGNADO',
    'PICKED_UP': 'RECOGIDO',
    'IN_TRANSIT': 'EN_RUTA',
    'DELIVERED': 'ENTREGADO',
    'CANCELLED': 'CANCELADO',
    'COD_COLLECTED': 'COBRADO',
    'DEPOSIT_REPORTED': 'DEPOSITO_REPORTADO',
}

STATUS_PROGRESS: dict[str, int] = {
    'CREATED': 10,
    'QUOTED': 15,
    'DISPATCHED': 25,
    'ASSIGNED': 40,
    'PICKED_UP': 60,
    'IN_TRANSIT': 80,
    'DELIVERED': 100,
    'COD_COLLECTED': 100,
    'DEPOSIT_REPORTED': 100,
    'CANCELLED': 0,
}

DELIVERED_LIKE = {'DELIVERED', 'COD_COLLECTED', 'DEPOSIT_REPORTED'}
ACTIVE_DELIVERY_STATES = {'ASSIGNED', 'PICKED_UP', 'IN_TRANSIT', 'DELIVERED', 'COD_COLLECTED', 'DEPOSIT_REPORTED'}


def normalize_status(value: Any) -> str:
    return str(value or 'CREATED').strip().upper()


def public_status_label(value: Any) -> str:
    status = normalize_status(value)
    return STATUS_PUBLIC_LABELS.get(status, status.replace('_', ' ').title())


def public_status_short(value: Any) -> str:
    status = normalize_status(value)
    return STATUS_PUBLIC_SHORT.get(status, status)


def status_progress(value: Any) -> int:
    return STATUS_PROGRESS.get(normalize_status(value), 0)


def is_delivered_like(value: Any) -> bool:
    return normalize_status(value) in DELIVERED_LIKE
