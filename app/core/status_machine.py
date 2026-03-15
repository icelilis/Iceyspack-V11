from __future__ import annotations

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    'CREATED': {'DISPATCHED', 'ASSIGNED', 'CANCELLED'},
    'DISPATCHED': {'ASSIGNED', 'CANCELLED'},
    'ASSIGNED': {'PICKED_UP', 'CANCELLED'},
    'PICKED_UP': {'IN_TRANSIT', 'DELIVERED', 'CANCELLED'},
    'IN_TRANSIT': {'DELIVERED', 'CANCELLED'},
    'DELIVERED': {'COD_COLLECTED', 'DEPOSIT_REPORTED'},
    'COD_COLLECTED': {'DEPOSIT_REPORTED'},
    'DEPOSIT_REPORTED': set(),
    'CANCELLED': set(),
}


def can_transition(current: str, target: str) -> bool:
    current = (current or 'CREATED').strip().upper()
    target = (target or '').strip().upper()
    if current == target:
        return True
    return target in ALLOWED_TRANSITIONS.get(current, set())
