# IceysPack Core v0.5.0

## Cambios clave
- Sincronización automática del runtime al Excel operativo.
- Escritura incremental sin borrar data existente en `ORDENES`, `EVENTOS`, `LEADS`, `SESSIONS`, `CHAT_LOG` y `TRACKING_PUBLIC`.
- Nuevos logs estructurados de chat para alimentar `CHAT_LOG`.
- Endpoints admin para verificar y forzar la sincronización del workbook operativo.
- Variables nuevas: `OPERATIONS_AUTOSYNC_ENABLED` y `OPERATIONS_WORKBOOK_PATH`.
