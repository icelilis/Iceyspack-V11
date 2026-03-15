from __future__ import annotations

from pathlib import Path
from typing import Any
import json

from app.core.launch_intake import checklist_payload, intake_status_payload, lead_audit_payload, lead_board_payload
from app.data.loaders import load_config


DATA_LIVE = Path(__file__).resolve().parents[2] / 'data_live'


def _load_json(name: str) -> dict[str, Any]:
    path = DATA_LIVE / name
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return {}


def release_manifest_payload() -> dict[str, Any]:
    payload = _load_json('release_manifest.json')
    return payload if payload else {'ok': False, 'summary': {}, 'routes': [], 'files': {}}


def release_diff_payload() -> dict[str, Any]:
    payload = _load_json('release_diff.json')
    return payload if payload else {'ok': False, 'summary': {}, 'baseline': {}, 'current': {}, 'routes_added': [], 'routes_removed': []}


def release_audit_payload(route_manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    config = load_config()
    checklist = checklist_payload()
    intake_status = intake_status_payload()
    board = lead_board_payload(limit=20)
    audit = lead_audit_payload(limit=100)
    manifest = route_manifest or release_manifest_payload()
    diff = release_diff_payload()

    checklist_summary = checklist.get('summary') or {}
    intake_summary = intake_status.get('summary') or {}
    board_summary = board.get('summary') or {}
    audit_summary = (audit.get('summary') or {}) if isinstance(audit, dict) else {}
    manifest_summary = manifest.get('summary') or {}
    diff_summary = diff.get('summary') or {}

    required_pending = int(checklist_summary.get('required_pending') or 0)
    critical_alerts = int(intake_summary.get('services_at_cap') or 0) + int(intake_summary.get('critical_corridors') or 0) + int(intake_summary.get('critical_hubs') or 0)
    active_campaigns = int(intake_summary.get('active_campaigns') or 0)
    total_routes = int(manifest_summary.get('total_routes') or 0)
    public_routes = int(manifest_summary.get('public_routes') or 0)
    endpoints_removed = int(diff_summary.get('routes_removed_count') or 0)
    retention_pct = float(diff_summary.get('route_retention_pct') or 0.0)

    blockers: list[str] = []
    cautions: list[str] = []
    strengths: list[str] = []

    if required_pending > 0:
        blockers.append(f'{required_pending} requeridos siguen pendientes en el checklist de salida.')
    else:
        strengths.append('Checklist requerido sin pendientes críticos.')

    if active_campaigns <= 0:
        blockers.append('No hay campañas activas visibles para captar leads.')
    else:
        strengths.append(f'{active_campaigns} campañas activas disponibles para el arranque controlado.')

    if total_routes <= 0 or public_routes <= 0:
        blockers.append('No se detectó un manifiesto de rutas suficiente.')
    else:
        strengths.append(f'Manifiesto con {total_routes} rutas totales y {public_routes} públicas.')

    if critical_alerts > 0:
        cautions.append(f'Hay {critical_alerts} alertas de capacidad/corredor/hub que conviene vigilar antes de escalar.')
    else:
        strengths.append('Sin alertas críticas de capacidad en la lectura actual.')

    if endpoints_removed > 0:
        cautions.append(f'Se detectan {endpoints_removed} rutas removidas frente al baseline comparado.')
    elif diff.get('ok'):
        strengths.append('No se detectaron rutas removidas en el diff operativo comparado.')

    if diff.get('ok') and retention_pct and retention_pct < 100:
        cautions.append(f'La retención de rutas frente al baseline es {retention_pct:.1f}%.')
    elif diff.get('ok'):
        strengths.append('Retención de rutas del baseline en 100%.')

    if not board_summary.get('total_recent'):
        cautions.append('Todavía no hay suficiente tráfico reciente en el tablero para medir operación real.')
    else:
        strengths.append(f"Tablero con {board_summary.get('total_recent')} leads recientes y {board_summary.get('seguimiento', 0)} en seguimiento.")

    if blockers:
        readiness_state = 'not_ready'
        readiness_label = 'No lista'
    elif cautions:
        readiness_state = 'operational_minimum'
        readiness_label = 'Operativa mínima con alertas'
    else:
        readiness_state = 'operational_ready'
        readiness_label = 'Operativa mínima lista'

    return {
        'ok': True,
        'version_closure': {
            'state': readiness_state,
            'label': readiness_label,
            'blockers': blockers,
            'cautions': cautions,
            'strengths': strengths,
        },
        'summary': {
            'required_pending': required_pending,
            'active_campaigns': active_campaigns,
            'critical_alerts': critical_alerts,
            'lead_total_recent': int(board_summary.get('total_recent') or 0),
            'lead_waitlist': int(board_summary.get('waitlist') or 0),
            'audit_total_actions': int(audit_summary.get('total_actions') or 0),
            'total_routes': total_routes,
            'public_routes': public_routes,
            'routes_removed_count': endpoints_removed,
            'route_retention_pct': retention_pct,
            'readiness_pct': int(checklist_summary.get('readiness_pct') or 0),
        },
        'checklist': checklist,
        'intake_status': intake_status,
        'lead_board': board,
        'lead_audit': audit,
        'release_manifest': manifest,
        'release_diff': diff,
        'config_snapshot': {
            'launch_stage': config.get('launch_stage') or 'FASE_1',
            'network_mode': (config.get('network') or {}).get('mode') or 'private_controlled',
            'primary_corridor': (config.get('network') or {}).get('primary_corridor') or '',
            'active_hubs': (config.get('network') or {}).get('active_hubs') or [],
            'service_lines': config.get('service_lines') or [],
        },
    }
