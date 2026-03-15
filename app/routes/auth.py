from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException

from app.data.loaders import load_config
from app.core.platform_bootstrap import portal_for_role, role_capabilities
from app.settings import get_settings
from app.storage.mobile_store import (
    create_auth_challenge,
    ensure_user,
    get_session_by_token,
    get_user,
    issue_session,
    revoke_session,
    verify_auth_challenge,
)
from app.utils.runtime_logging import log_runtime_event
from pydantic import BaseModel, Field

router = APIRouter(prefix='/api/auth', tags=['auth'])


class OtpRequest(BaseModel):
    identifier: str = Field(..., min_length=3)
    role: str = Field(default='customer')


class OtpVerifyRequest(BaseModel):
    identifier: str = Field(..., min_length=3)
    role: str = Field(default='customer')
    code: str = Field(..., min_length=4)
    challenge_id: str | None = None


class ProfilePatchRequest(BaseModel):
    display_name: str | None = None
    phone: str | None = None
    email: str | None = None


def _bearer_token(authorization: str | None = Header(default=None)) -> str:
    raw = (authorization or '').strip()
    if not raw.lower().startswith('bearer '):
        raise HTTPException(status_code=401, detail='Missing bearer token')
    token = raw.split(' ', 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail='Missing bearer token')
    return token


def require_session(role: str | None = None):
    def _dep(token: str = Depends(_bearer_token)) -> dict:
        session = get_session_by_token(token)
        if not session:
            raise HTTPException(status_code=401, detail='Invalid or expired session')
        user = get_user(str(session.get('user_id') or '')) or ensure_user(str(session.get('identifier') or ''), str(session.get('role') or 'customer'))
        session_payload = {**session, 'user': user}
        if role and str(session.get('role') or '').lower() != role.lower():
            raise HTTPException(status_code=403, detail='Forbidden')
        return session_payload
    return _dep


@router.post('/request-otp')
def request_otp(payload: OtpRequest) -> dict:
    challenge = create_auth_challenge(payload.identifier, payload.role)
    app_cfg = (load_config().get('app') or {})
    settings = get_settings()
    response = {
        'ok': True,
        'challenge_id': challenge['challenge_id'],
        'delivery': 'mock',
        'mvp_enabled': bool(app_cfg.get('app_mvp_enabled', True)),
    }
    if settings.auth_return_dev_otp:
        response['dev_code'] = challenge['code']
    return response


@router.post('/verify-otp')
def verify_otp(payload: OtpVerifyRequest) -> dict:
    challenge = verify_auth_challenge(payload.identifier, payload.role, payload.code, payload.challenge_id)
    if not challenge:
        raise HTTPException(status_code=400, detail='Invalid or expired OTP')
    user = ensure_user(payload.identifier, payload.role)
    session = issue_session(user)
    log_runtime_event('mobile_login_success', {'user_id': user.get('user_id'), 'role': user.get('role')}, channel='mobile_auth')
    role = session['role']
    return {
        'token': session['token'],
        'role': role,
        'userId': session['user_id'],
        'displayName': session['display_name'],
        'phone': session.get('phone') or user.get('phone') or '',
        'capabilities': role_capabilities().get(str(role).lower(), []),
        'portal': portal_for_role(str(role)),
    }


@router.get('/me')
def auth_me(session: dict = Depends(require_session())) -> dict:
    user = session['user']
    role = session['role']
    return {
        'token': session['token'],
        'role': role,
        'userId': user.get('user_id'),
        'displayName': user.get('display_name') or session.get('display_name') or 'Iceys',
        'phone': user.get('phone') or session.get('phone') or '',
        'capabilities': role_capabilities().get(str(role).lower(), []),
        'portal': portal_for_role(str(role)),
    }


@router.post('/logout')
def auth_logout(session: dict = Depends(require_session())) -> dict:
    revoke_session(session['token'])
    return {'ok': True}
