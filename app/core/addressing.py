from __future__ import annotations

from functools import lru_cache
from typing import Any

from app.core.territory_matcher import MatchResult, match_location, normalize_text
from app.data.loaders import load_direcciones_validas
from app.settings import get_settings

SETTINGS = get_settings()


def _clean(value: Any) -> str:
    return '' if value is None else str(value).strip()


@lru_cache(maxsize=1)
def _direction_indexes() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    exact: dict[str, dict[str, Any]] = {}
    sector_only: dict[str, dict[str, Any]] = {}
    for row in load_direcciones_validas():
        city = _clean(row.get('ciudad')).upper() or SETTINGS.default_city
        sector = _clean(row.get('sector'))
        subsector = _clean(row.get('subsector'))
        if not sector:
            continue
        full_key = f"{normalize_text(city)}|{normalize_text(sector)}|{normalize_text(subsector)}"
        sector_key = f"{normalize_text(city)}|{normalize_text(sector)}|"
        payload = {
            'city': city,
            'sector': sector,
            'subsector': subsector,
            'code': _clean(row.get('codigo_con_region') or row.get('codigo')),
            'zone': _clean(row.get('zona_operativa')).upper(),
            'hub_sugerido': _clean(row.get('hub_sugerido')) or SETTINGS.default_hub_id,
            'official_name': _clean(row.get('nombre_oficial') or row.get('nombre_oficial_ONE') or sector),
            'tipo': _clean(row.get('tipo')),
            'clave_direccion': _clean(row.get('clave_direccion')),
        }
        if full_key not in exact:
            exact[full_key] = payload
        if sector_key not in sector_only:
            sector_only[sector_key] = payload
    return exact, sector_only


def validate_structured_address(city: str | None, sector: str | None, subsector: str | None = None, reference: str | None = None, free_text: str | None = None) -> dict[str, Any]:
    city_clean = (city or SETTINGS.default_city).strip().upper()
    sector_clean = _clean(sector)
    subsector_clean = _clean(subsector)
    reference_clean = _clean(reference)

    if not sector_clean:
        return {
            'ok': False,
            'validation_status': 'REVISAR',
            'risk_level': 'ALTO',
            'message': 'Falta sector para validar la dirección.',
            'city': city_clean,
            'sector': sector_clean,
            'subsector': subsector_clean,
            'reference': reference_clean,
        }

    exact, sector_only = _direction_indexes()
    full_key = f"{normalize_text(city_clean)}|{normalize_text(sector_clean)}|{normalize_text(subsector_clean)}"
    sector_key = f"{normalize_text(city_clean)}|{normalize_text(sector_clean)}|"
    row = exact.get(full_key) or sector_only.get(sector_key)
    if row:
        validation_status = 'OK'
        risk_level = 'BAJO' if row.get('zone') not in {'PERIFERIA', 'RIESGO'} else 'MEDIO'
        message = 'Dirección estructurada validada.'
        return {
            'ok': True,
            'validation_status': validation_status,
            'risk_level': risk_level,
            'message': message,
            'city': row['city'],
            'sector': sector_clean,
            'subsector': subsector_clean,
            'reference': reference_clean,
            'code': row.get('code', ''),
            'zone': row.get('zone', ''),
            'hub_sugerido': row.get('hub_sugerido', SETTINGS.default_hub_id),
            'official_name': row.get('official_name') or sector_clean,
            'tipo': row.get('tipo', ''),
            'clave_direccion': row.get('clave_direccion', ''),
        }

    fallback_text = free_text or ' '.join(part for part in [sector_clean, subsector_clean, reference_clean] if part)
    fuzzy = match_location(fallback_text, city=city_clean)
    if fuzzy.ok:
        return {
            'ok': False,
            'validation_status': 'REVISAR',
            'risk_level': 'MEDIO',
            'message': 'Dirección no validada exactamente; se encontró coincidencia aproximada.',
            'city': city_clean,
            'sector': sector_clean,
            'subsector': subsector_clean,
            'reference': reference_clean,
            'code': fuzzy.code,
            'zone': fuzzy.zone,
            'hub_sugerido': SETTINGS.default_hub_id,
            'official_name': fuzzy.official_name or sector_clean,
            'tipo': 'FUZZY',
            'clave_direccion': sector_key,
            'fallback_match': fuzzy,
        }

    return {
        'ok': False,
        'validation_status': 'REVISAR',
        'risk_level': 'ALTO',
        'message': 'Dirección no encontrada en la tabla validada.',
        'city': city_clean,
        'sector': sector_clean,
        'subsector': subsector_clean,
        'reference': reference_clean,
    }


def match_result_from_address(result: dict[str, Any]) -> MatchResult:
    return MatchResult(
        ok=bool(result.get('code') or result.get('zone')),
        code=str(result.get('code') or ''),
        official_name=str(result.get('official_name') or result.get('sector') or ''),
        zone=str(result.get('zone') or '').upper(),
        city=str(result.get('city') or SETTINGS.default_city).upper(),
        score=1.0 if result.get('ok') else 0.7,
        reason='structured' if result.get('ok') else 'structured_review',
    )


def format_address_text(city: str | None, sector: str | None, subsector: str | None = None, reference: str | None = None) -> str:
    parts = [p for p in [city, sector, subsector] if _clean(p)]
    base = ', '.join(_clean(p) for p in parts if _clean(p))
    ref = _clean(reference)
    return f'{base} - {ref}' if ref and base else (base or ref)


def address_catalog(city: str | None = None, sector: str | None = None) -> dict[str, Any]:
    rows = load_direcciones_validas()
    cities = sorted({(_clean(row.get('ciudad')) or SETTINGS.default_city).upper() for row in rows if _clean(row.get('sector'))})
    out: dict[str, Any] = {'cities': cities, 'sectors': [], 'subsectors': []}
    city_clean = _clean(city).upper()
    if city_clean:
        sectors = sorted({
            _clean(row.get('sector')) for row in rows
            if (_clean(row.get('ciudad')) or SETTINGS.default_city).upper() == city_clean and _clean(row.get('sector'))
        })
        out['sectors'] = sectors
    sector_clean = _clean(sector)
    if city_clean and sector_clean:
        subsectors = sorted({
            _clean(row.get('subsector')) for row in rows
            if (_clean(row.get('ciudad')) or SETTINGS.default_city).upper() == city_clean and normalize_text(_clean(row.get('sector'))) == normalize_text(sector_clean) and _clean(row.get('subsector'))
        })
        out['subsectors'] = subsectors
    return out
