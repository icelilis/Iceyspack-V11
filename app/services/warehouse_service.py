from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.data.loaders import load_hub_locations
from app.settings import get_settings
from app.storage.repository import read_json
from app.utils.time import utc_now_iso

SETTINGS = get_settings()


def _clean(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _f(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ''):
            return default
        return float(value)
    except Exception:
        return default


def _read_jsonl(path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    import json
    out: list[dict[str, Any]] = []
    with path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            out.append(json.loads(line))
    return out


def _packages_hub() -> list[dict[str, Any]]:
    return read_json(SETTINGS.packages_hub_path, default=[]) or []


def _storage_inventory() -> list[dict[str, Any]]:
    return read_json(SETTINGS.storage_inventory_path, default=[]) or []


def compute_capacity_rows() -> list[dict[str, Any]]:
    locations = [row for row in load_hub_locations() if _clean(row.get('location_id'))]
    stats: dict[tuple[str, str], dict[str, Any]] = defaultdict(lambda: {
        'hub_id': '', 'zona': '', 'total_ubicaciones': 0, 'capacidad_teorica_m3': 0.0,
        'occupied_locations': set(), 'capacidad_ocupada_m3': 0.0,
    })
    loc_by_id: dict[str, dict[str, Any]] = {}
    for loc in locations:
        location_id = _clean(loc.get('location_id'))
        hub_id = _clean(loc.get('hub_id'))
        zona = _clean(loc.get('zona'))
        key = (hub_id, zona)
        stats[key]['hub_id'] = hub_id
        stats[key]['zona'] = zona
        stats[key]['total_ubicaciones'] += 1
        stats[key]['capacidad_teorica_m3'] += _f(loc.get('capacidad_m3'))
        loc_by_id[location_id] = loc

    inventory_volume_by_location: dict[str, float] = defaultdict(float)
    for row in _storage_inventory():
        location_id = _clean(row.get('location_id'))
        qty = _f(row.get('cantidad_en_stock'))
        if not location_id or qty <= 0:
            continue
        loc = loc_by_id.get(location_id)
        if not loc:
            continue
        key = (_clean(loc.get('hub_id')), _clean(loc.get('zona')))
        stats[key]['occupied_locations'].add(location_id)
        vol = _f(row.get('volumen_total_m3'))
        inventory_volume_by_location[location_id] += vol
        stats[key]['capacidad_ocupada_m3'] += vol

    package_states_excluded = {'ENTREGADO', 'DELIVERED', 'CANCELADO', 'CANCELLED'}
    for row in _packages_hub():
        location_id = _clean(row.get('location_id'))
        if not location_id:
            continue
        if _clean(row.get('estado')).upper() in package_states_excluded:
            continue
        loc = loc_by_id.get(location_id)
        if not loc:
            continue
        key = (_clean(loc.get('hub_id')), _clean(loc.get('zona')))
        stats[key]['occupied_locations'].add(location_id)
        if inventory_volume_by_location.get(location_id, 0.0) <= 0:
            stats[key]['capacidad_ocupada_m3'] += min(_f(loc.get('capacidad_m3')), 0.05 if _f(loc.get('capacidad_m3')) > 0 else 0.0)

    out: list[dict[str, Any]] = []
    for (hub_id, zona), row in sorted(stats.items()):
        total_ubic = int(row['total_ubicaciones'])
        cap_teo = round(float(row['capacidad_teorica_m3']), 6)
        ocupada = round(float(row['capacidad_ocupada_m3']), 6)
        registros_ocupados = len(row['occupied_locations'])
        ubic_disp = max(0, total_ubic - registros_ocupados)
        cap_disp = max(0.0, round(cap_teo - ocupada, 6))
        ocup_pct = round((ocupada / cap_teo) * 100.0, 2) if cap_teo > 0 else 0.0
        out.append({
            'hub_id': hub_id,
            'zona': zona,
            'total_ubicaciones': total_ubic,
            'capacidad_teorica_m3': cap_teo,
            'registros_ocupados': registros_ocupados,
            'capacidad_ocupada_m3': ocupada,
            'ubicaciones_disponibles': ubic_disp,
            'capacidad_disponible_m3': cap_disp,
            'ocupacion_%': ocup_pct,
        })
    return out


def lookup_qr_or_code(value: str) -> dict[str, Any]:
    wanted = _clean(value)
    if not wanted:
        return {'ok': False, 'message': 'value is required'}
    for row in _packages_hub():
        if _clean(row.get('package_id')) == wanted or _clean(row.get('qr_value')) == wanted:
            return {'ok': True, 'kind': 'package', 'row': row}
    for row in load_hub_locations():
        if _clean(row.get('location_id')) == wanted or _clean(row.get('qr_value')) == wanted:
            return {'ok': True, 'kind': 'location', 'row': row}
    return {'ok': False, 'message': 'No encontrado', 'searched_at': utc_now_iso()}
