from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from app.core.courier_commands import handle_courier_command
from app.core.intake_flow import handle_customer_message
from app.models import GenericInboundMessage
from app.services.message_gateway import send_message
from app.services.media_intake_service import can_route_message, normalize_inbound_body, unsupported_media_reply
from app.storage.chat_log_store import append_chat_log
from app.services.meta_webhook_service import (
    extract_messages,
    is_duplicate_message,
    log_raw_payload,
    mark_processed_message,
    process_statuses,
    verify_meta_webhook,
    verify_signature,
)

router = APIRouter(tags=['messages'])
api_router = APIRouter(prefix='/api/messages', tags=['messages'])


@api_router.post('/inbound')
def inbound_message(payload: GenericInboundMessage) -> dict:
    normalized_body, media_meta = normalize_inbound_body(payload.body, payload.metadata)
    inbound_metadata = {**payload.metadata, **media_meta}
    append_chat_log(payload.from_number, 'user', normalized_body, channel=str(payload.metadata.get('channel') or 'API_INBOUND'), metadata=inbound_metadata)
    handled, reply = handle_courier_command(payload.from_number, normalized_body)
    if handled:
        return {'reply': reply, 'kind': 'courier_command'}

    if not can_route_message(media_meta.get('message_type', 'text'), media_meta.get('body_source', 'body'), normalized_body):
        reply = unsupported_media_reply(media_meta.get('message_type', 'file'))
        return {'reply': reply, 'kind': 'media_needs_text'}

    reply = handle_customer_message(payload.from_number, normalized_body, metadata=inbound_metadata)
    return {'reply': reply, 'kind': 'customer_flow'}


@router.get('/webhook/meta/whatsapp', response_class=PlainTextResponse)
def verify_webhook(
    hub_mode: str | None = Query(default=None, alias='hub.mode'),
    hub_verify_token: str | None = Query(default=None, alias='hub.verify_token'),
    hub_challenge: str | None = Query(default=None, alias='hub.challenge'),
) -> PlainTextResponse:
    ok, text = verify_meta_webhook(hub_mode, hub_verify_token, hub_challenge)
    if not ok:
        raise HTTPException(status_code=403, detail=text)
    return PlainTextResponse(text)


@router.post('/webhook/meta/whatsapp')
async def receive_meta_webhook(request: Request) -> dict:
    raw_body = await request.body()
    signature = request.headers.get('X-Hub-Signature-256')
    if not verify_signature(raw_body, signature):
        raise HTTPException(status_code=403, detail='Invalid signature')
    payload = json.loads(raw_body.decode('utf-8') or '{}')
    log_raw_payload(payload)

    processed_messages = 0
    sent_replies = 0
    skipped_duplicates = 0
    for msg in extract_messages(payload):
        message_id = msg.get('message_id') or ''
        if message_id and is_duplicate_message(message_id):
            skipped_duplicates += 1
            continue

        msg_type = str(msg.get('type') or 'text')
        msg_body = str(msg.get('body') or '')
        msg_extra = dict(msg.get('extra') or {})
        body_source = str(msg_extra.get('body_source') or ('body' if msg_body else 'empty'))
        if not can_route_message(msg_type, body_source, msg_body):
            reply = unsupported_media_reply(msg_type)
            send_message(msg['from_number'], reply, metadata={'kind': 'unsupported_message', 'message_id': message_id, 'message_type': msg_type})
            sent_replies += 1
            processed_messages += 1
            if message_id:
                mark_processed_message(message_id)
            continue

        append_chat_log(msg['from_number'], 'user', msg_body, channel='WHATSAPP_META', metadata={'message_id': message_id, 'type': msg_type, **msg_extra})
        handled, reply = handle_courier_command(msg['from_number'], msg_body)
        if not handled:
            reply = handle_customer_message(
                msg['from_number'],
                msg_body,
                metadata={
                    'profile_name': msg.get('profile_name', ''),
                    'message_id': message_id,
                    'channel': 'WHATSAPP_META',
                    **msg_extra,
                },
            )
        if reply:
            send_message(msg['from_number'], reply, metadata={'kind': 'reply', 'message_id': message_id})
            sent_replies += 1
        processed_messages += 1
        if message_id:
            mark_processed_message(message_id)

    processed_statuses = process_statuses(payload)
    return {
        'ok': True,
        'processed_messages': processed_messages,
        'processed_statuses': processed_statuses,
        'sent_replies': sent_replies,
        'skipped_duplicates': skipped_duplicates,
    }
