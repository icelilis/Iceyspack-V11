from __future__ import annotations

from typing import Any

MEDIA_TYPES = {'image', 'audio', 'document', 'video'}
TEXTUAL_TYPES = {'text', 'location', 'button', 'interactive'}


def _txt(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _pick_first_text(*values: Any) -> str:
    for value in values:
        text = _txt(value)
        if text:
            return text
    return ''


def _message_fallback(media_type: str, filename: str = '') -> str:
    label_map = {
        'audio': 'Recibí tu nota de voz.',
        'image': 'Recibí tu imagen.',
        'document': 'Recibí tu documento.',
        'video': 'Recibí tu video.',
    }
    base = label_map.get(media_type, 'Recibí tu archivo.')
    if filename:
        return f'{base} Archivo: {filename}.'
    return base


def normalize_media_message(message_type: str, media_payload: dict[str, Any] | None, *, caption: str = '', extra_metadata: dict[str, Any] | None = None) -> tuple[str, dict[str, Any]]:
    media_payload = media_payload or {}
    extra_metadata = extra_metadata or {}
    filename = _pick_first_text(media_payload.get('filename'), extra_metadata.get('filename'))
    transcript = _pick_first_text(
        media_payload.get('transcript'),
        media_payload.get('transcription'),
        media_payload.get('voice_text'),
        extra_metadata.get('transcript'),
        extra_metadata.get('transcription'),
        extra_metadata.get('voice_text'),
        extra_metadata.get('text'),
    )
    extracted_text = _pick_first_text(
        extra_metadata.get('ocr_text'),
        extra_metadata.get('extracted_text'),
        extra_metadata.get('description'),
        media_payload.get('ocr_text'),
        media_payload.get('description'),
    )
    body_source = 'placeholder'
    body = ''

    if message_type == 'audio' and transcript:
        body = transcript
        body_source = 'transcript'
    elif caption:
        body = caption
        body_source = 'caption'
    elif extracted_text:
        body = extracted_text
        body_source = 'extracted_text'
    elif filename and message_type == 'document':
        body = f'Documento recibido: {filename}'
        body_source = 'filename'
    else:
        body = _message_fallback(message_type, filename=filename)

    extra = {
        'media_type': message_type,
        'media_id': _pick_first_text(media_payload.get('id'), extra_metadata.get('media_id')),
        'mime_type': _pick_first_text(media_payload.get('mime_type'), extra_metadata.get('mime_type')),
        'sha256': _pick_first_text(media_payload.get('sha256'), extra_metadata.get('sha256')),
        'filename': filename,
        'body_source': body_source,
        'has_transcript': bool(transcript),
        'has_extracted_text': bool(extracted_text),
    }
    return body, extra


def normalize_inbound_body(body: str, metadata: dict[str, Any] | None = None) -> tuple[str, dict[str, Any]]:
    metadata = metadata or {}
    msg_type = _txt(metadata.get('type') or metadata.get('media_type') or 'text').lower() or 'text'
    raw_body = _txt(body)
    if msg_type in TEXTUAL_TYPES:
        return raw_body, {'message_type': msg_type, 'body_source': 'body' if raw_body else 'empty'}
    if msg_type in MEDIA_TYPES:
        normalized, extra = normalize_media_message(msg_type, metadata, caption=raw_body, extra_metadata=metadata)
        return normalized, {'message_type': msg_type, **extra}
    return raw_body or f'[{msg_type}]', {'message_type': msg_type, 'body_source': 'unknown_type'}


def can_route_message(message_type: str, body_source: str, body: str) -> bool:
    if message_type in TEXTUAL_TYPES:
        return bool(_txt(body)) or message_type == 'location'
    if message_type in MEDIA_TYPES:
        return body_source in {'caption', 'transcript', 'extracted_text', 'filename'} and bool(_txt(body))
    return bool(_txt(body))


def unsupported_media_reply(message_type: str) -> str:
    reply_map = {
        'audio': 'Recibí tu audio, pero todavía necesito una transcripción o una breve explicación por escrito para procesarlo bien.',
        'image': 'Recibí tu imagen. Si quieres que la procese mejor, envíame una breve descripción o el texto clave por escrito.',
        'document': 'Recibí tu documento. Envíame por escrito el dato importante o una breve explicación para procesarlo sin errores.',
        'video': 'Recibí tu video. Para ayudarte bien, envíame el detalle importante por escrito.',
    }
    return reply_map.get(message_type, 'Recibí tu archivo, pero necesito una breve explicación por escrito para procesarlo correctamente.')
