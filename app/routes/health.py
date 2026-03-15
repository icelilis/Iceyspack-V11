from __future__ import annotations

from fastapi import APIRouter

from app.data.validation import build_data_status_summary
from app.settings import get_settings

router = APIRouter()


@router.get('/health')
def health() -> dict:
    settings = get_settings()
    data = build_data_status_summary()
    return {
        'ok': True,
        'provider': settings.messaging_provider,
        'auto_dispatch_on_create': settings.auto_dispatch_on_create,
        'origins': settings.allowed_origins,
        'data': data,
        'billing_runtime': str(settings.invoices_path),
        'admin_token_configured': settings.admin_token != 'changeme',
        'auth_return_dev_otp': settings.auth_return_dev_otp,
    }


@router.get('/health/ready')
def health_ready() -> dict:
    data = build_data_status_summary()
    return {
        'ok': not data.get('missing'),
        'missing': data.get('missing', []),
        'warnings': data.get('warnings', []),
        'stats': data.get('stats', {}),
    }
