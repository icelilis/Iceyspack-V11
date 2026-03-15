# IceysPack Core v4 - Hardening Pass

## Qué se añadió
- Soporte útil para media entrante con normalización de audio, imagen, documento y video.
- Ruta segura de procesamiento para media: si no hay transcripción, OCR, caption o filename útil, el sistema responde pidiendo texto en vez de forzar un flujo incoherente.
- Auditoría admin en `runtime/logs/admin_audit.jsonl`.
- Endpoint admin nuevo: `GET /api/admin/audit-log?limit=100`.
- Endpoint nuevo: `GET /health/ready` con readiness, warnings y stats.
- Logger runtime central para eventos y errores (`system_events.jsonl`, `errors.jsonl`).

## Qué se endureció
- Comparación segura del `ADMIN_TOKEN` con `hmac.compare_digest`.
- Validación Pydantic para montos y cantidades no negativas en órdenes, storage y transporte.
- Validaciones de data ampliadas: duplicados, conteos, config comercial faltante y advertencia por token admin por defecto.
- Autosync y loaders ya no silencian errores críticos; ahora los registran en logs.

## Cambios funcionales del flujo de media
- Audio con `transcript`/`transcription` entra al flujo como texto real.
- Imagen/documento/video aprovechan `caption`, `ocr_text`, `extracted_text`, `description` o `filename`.
- Si solo llega un media sin texto útil, el sistema devuelve una respuesta específica pidiendo contexto por escrito.

## Compatibilidad
- No se eliminaron rutas existentes.
- Se mantuvieron proforma, COD, transporte, storage, tracking y sync de operaciones.
