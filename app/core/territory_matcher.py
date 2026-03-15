from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import re
import unicodedata
from typing import Any

from rapidfuzz import fuzz, process

from app.data.loaders import load_aliases, load_zones
from app.settings import get_settings

SETTINGS = get_settings()


@dataclass
class MatchResult:
    ok: bool
    code: str = ''
    official_name: str = ''
    zone: str = ''
    city: str = ''
    score: float = 0.0
    reason: str = ''


def normalize_text(text: str) -> str:
    text = (text or '').strip().lower()
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


@lru_cache(maxsize=1)
def _zones_by_code() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in load_zones():
        code = str(row.get('codigo_con_region') or row.get('codigo') or '').strip()
        if not code:
            continue
        out[code] = {
            'zone': str(row.get('zona_operativa') or '').strip().upper(),
            'city': str(row.get('ciudad') or SETTINGS.default_city).strip().upper(),
            'official_name': str(row.get('barrio') or row.get('nombre_oficial_ONE') or code).strip(),
        }
    return out


@lru_cache(maxsize=1)
def _alias_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for row in load_aliases():
        alias = str(row.get('alias') or row.get('alias_raw') or '').strip()
        code = str(row.get('codigo_con_region') or row.get('codigo') or '').strip()
        official_name = str(row.get('nombre_oficial_ONE') or row.get('nombre_oficial') or row.get('nombre') or alias).strip()
        alias_norm = normalize_text(alias)
        if not alias_norm or not code:
            continue
        key = (alias_norm, code)
        if key in seen:
            continue
        rows.append({'alias_norm': alias_norm, 'alias': alias, 'code': code, 'official_name': official_name})
        seen.add(key)

    for row in load_zones():
        code = str(row.get('codigo_con_region') or row.get('codigo') or '').strip()
        official_name = str(row.get('barrio') or row.get('nombre_oficial_ONE') or '').strip()
        if not code or not official_name:
            continue
        candidates = [official_name]
        alias_comunes = str(row.get('alias_comunes') or '').strip()
        if alias_comunes:
            candidates.extend([part.strip() for part in re.split(r'[|,;/]+', alias_comunes) if part.strip()])
        for alias in candidates:
            alias_norm = normalize_text(alias)
            if not alias_norm:
                continue
            key = (alias_norm, code)
            if key in seen:
                continue
            rows.append({'alias_norm': alias_norm, 'alias': alias, 'code': code, 'official_name': official_name})
            seen.add(key)
    return rows


def _build_match(code: str, official_name: str, score: float, reason: str, city: str) -> MatchResult:
    zone_row = _zones_by_code().get(code, {})
    return MatchResult(
        ok=True,
        code=code,
        official_name=official_name or str(zone_row.get('official_name') or ''),
        zone=str(zone_row.get('zone') or '').upper(),
        city=str(zone_row.get('city') or city or SETTINGS.default_city).upper(),
        score=score,
        reason=reason,
    )


def match_location(text: str, city: str | None = None) -> MatchResult:
    city = (city or SETTINGS.default_city).strip().upper()
    norm = normalize_text(text)
    if not norm:
        return MatchResult(ok=False, reason='empty_text')

    aliases = _alias_rows()
    exact = [row for row in aliases if row['alias_norm'] == norm]
    if exact:
        return _build_match(exact[0]['code'], exact[0]['official_name'], 1.0, 'exact', city)

    partial = [row for row in aliases if row['alias_norm'] in norm or norm in row['alias_norm']]
    partial = sorted(partial, key=lambda row: len(row['alias_norm']), reverse=True)
    if partial:
        score = min(0.97, max(0.75, len(partial[0]['alias_norm']) / max(len(norm), 1)))
        return _build_match(partial[0]['code'], partial[0]['official_name'], score, 'partial', city)

    choices = {row['alias_norm']: row for row in aliases}
    best = process.extractOne(norm, list(choices.keys()), scorer=fuzz.WRatio)
    if best:
        alias_norm, score, _ = best
        if score >= 87:
            row = choices[alias_norm]
            return _build_match(row['code'], row['official_name'], float(score) / 100.0, 'fuzzy', city)

    return MatchResult(ok=False, reason='no_match')


def try_extract_two_locations(text: str, city: str | None = None) -> list[MatchResult]:
    norm = normalize_text(text)
    if not norm:
        return []
    parts = re.split(r'\b(?:desde|recogida|origen|a|hasta|para|entrega|destino|->|/|,| y )\b', norm)
    parts = [part.strip() for part in parts if part and len(part.strip()) >= 2]

    results: list[MatchResult] = []
    seen_codes: set[str] = set()
    for part in parts:
        match = match_location(part, city=city)
        if match.ok and match.code not in seen_codes:
            results.append(match)
            seen_codes.add(match.code)
        if len(results) >= 2:
            break

    if len(results) >= 2:
        return results[:2]

    # fallback: scan aliases present in text and keep the two strongest unique codes
    candidates: list[tuple[int, dict[str, str]]] = []
    for row in _alias_rows():
        alias_norm = row['alias_norm']
        if alias_norm and alias_norm in norm:
            candidates.append((len(alias_norm), row))
    for _, row in sorted(candidates, key=lambda item: item[0], reverse=True):
        if row['code'] in seen_codes:
            continue
        results.append(_build_match(row['code'], row['official_name'], 0.8, 'scan', city or SETTINGS.default_city))
        seen_codes.add(row['code'])
        if len(results) >= 2:
            break
    return results[:2]
