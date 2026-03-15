# IceysPack Core v4.1 Full

## Qué se consolidó
- Se reconstruyó el paquete sobre el **core endurecido v4**.
- Se reincorporó el **runtime operativo** que faltaba en el v4 liviano.
- Se reemplazaron los workbooks internos por los archivos más recientes que subiste:
  - `IceysPack_MASTER_GoogleSheets_Ready_v2.xlsx`
  - `IceysPack_OPERACIONES_GoogleSheets_Ready_v2.xlsx`
- Se limpiaron caches y archivos temporales (`__pycache__`, `.pytest_cache`, `tmp*.xlsx`) para entregar un paquete más limpio sin perder funciones.
- Se normalizaron permisos de `runtime/`, `data_live/` y `workbooks/` para evitar bloqueos de escritura.

## Mejoras heredadas de v3/v4 que quedan incluidas
- Proforma automática al crear pedidos.
- Persistencia de facturas/proformas en `runtime/billing/invoices.json`.
- Sync de `FACTURAS` al workbook de operaciones.
- COD interpretado por lista de ciudades cuando `cod_habilitado` viene vacío.
- Cotización de carga/mudanza con fallback seguro cuando la tarifa maestra está en blanco.
- Soporte útil de media:
  - audio con transcripción
  - imagen/documento/video con mensaje guiado si falta texto útil
- Auditoría admin en `runtime/logs/admin_audit.jsonl`.
- Endpoint `/api/admin/audit-log`.
- Endpoint `/health/ready`.
- Validaciones más estrictas para montos y cantidades.
- Logging de errores/eventos de runtime en JSONL.

## Ajuste nuevo en v4.1
- El importador `scripts/import_master_xlsx.py` ahora también lee `APP_CONFIG` del MASTER y lo refleja en `data_live/config.json`.
- Esto deja al core alineado con la futura app móvil desde ahora:
  - `app_mvp_enabled`
  - `customer_app_enabled`
  - `partner_app_enabled`
  - `push_fcm_enabled`
  - `public_tracking_enabled`
- Las banderas móviles relevantes también se reflejan donde aplica en `public`.

## Qué se mantuvo compatible
- Endpoints públicos usados por el sitio web actual:
  - `/api/public/address/catalog`
  - `/api/public/leads`
  - `/api/public/orders`
  - `/api/public/quote`
  - `/api/public/transport/catalog`
  - `/api/public/transport/orders`
  - `/api/public/transport/quote`
  - `/api/public/transport/requests`
  - `/api/tracking/{order_id}`
- Flujos existentes de delivery, tracking, storage, reputación y transporte.
- Integración local/Google Sheets.

## Observaciones honestas
- `health/ready` queda en `ok=true`, pero siguen apareciendo warnings de datos/configuración que vienen del contenido actual del MASTER/config y no de un fallo del core.
- Entre esos warnings están el `ADMIN_TOKEN` por defecto y campos comerciales que no vienen llenos para la proforma (como RNC/dirección comercial).
