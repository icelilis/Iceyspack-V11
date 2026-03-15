# IceysPack Core v3 (Meta + Render + GitHub + Excel PRO)

Esta versión queda alineada con:

- **Hostinger** como sitio web público
- **Render** como backend
- **Meta WhatsApp Cloud API** como canal principal
- **Excel Master PRO** como fuente de verdad estructural
- **Excel Operaciones PRO** como espejo operativo / auditoría

## Qué se corrigió en esta versión

- el importador ahora **sí usa** las hojas `TRANSPORTISTAS` y `ROUTING_RULES` del Master PRO
- `config.json` ahora incorpora también `PUBLIC_CONFIG` y el nombre del workbook operativo desde `CONTROL`
- el router de despacho acepta la estructura nueva del master:
  - `ciudad_origen / ciudad_destino`
  - `transportista_id`
  - `tipo = PROPIO / ALIADO`
- el motor de despacho lee `whatsapp` y `ciudad_base` del master nuevo
- se normaliza mejor ciudad con acentos para reglas de pago contra entrega y tarifas
- se incluye una utilidad para **exportar el runtime al workbook de Operaciones PRO**
- se incluyen los workbooks PRO dentro del repo para mantener una base alineada

## Estructura importante

- `data_live/` → CSV y JSON derivados del Master PRO
- `runtime/` → operación viva en JSON/JSONL
- `workbooks/` → copias base de:
  - `IceysPack_Master_Santiago_PRO.xlsx`
  - `IceysPack_Operaciones_Santiago_PRO.xlsx`

## Endpoints principales

- `GET /health`
- `GET /api/public/quote`
- `POST /api/public/quote`
- `POST /api/public/orders`
- `POST /api/public/leads`
- `GET /api/public/orders/{order_id}`
- `GET /api/tracking/{order_id}`
- `GET /api/track/{order_id}`
- `GET /estado?id=<ORDER_ID>`
- `POST /api/messages/inbound`
- `GET /webhook/meta/whatsapp`
- `POST /webhook/meta/whatsapp`

Admin:
- `GET /api/admin/orders`
- `POST /api/admin/dispatch/{order_id}`
- `POST /api/admin/orders/{order_id}/status`
- `GET /api/admin/reports/daily`
- `POST /api/admin/reload-data`

## Flujo recomendado de trabajo

### 1) importar el master PRO
```bash
python scripts/import_master_xlsx.py workbooks/IceysPack_Master_Santiago_PRO.xlsx
```

### 2) correr el backend
```bash
uvicorn app.main:app --reload --port 8000
```

### 3) si quieres un snapshot del runtime en Excel
```bash
python scripts/export_runtime_to_operations_xlsx.py \
  workbooks/IceysPack_Operaciones_Santiago_PRO.xlsx \
  exports/IceysPack_Operaciones_Santiago_RUNTIME.xlsx
```

## Variables mínimas en Render

- `MESSAGING_PROVIDER=meta`
- `META_ACCESS_TOKEN`
- `META_PHONE_NUMBER_ID`
- `META_VERIFY_TOKEN`
- `ALLOWED_ORIGINS=https://tu-dominio.com,https://www.tu-dominio.com`
- `PUBLIC_BASE_URL=https://iceyspack-core.onrender.com`

Recomendadas:
- `META_APP_SECRET`
- `META_ENFORCE_SIGNATURE=true`
- `ADMIN_TOKEN=<token-fuerte>`
- `AUTH_RETURN_DEV_OTP=false` en producción (solo úsalo en desarrollo controlado)


## Storage modular v2

El stack de storage ya contempla planes modulares sin perder los planes por `m3`, `rack` y `mixto`:

- `SET_2_ORG`
- `EST_4_ORG`
- `EST_8_ORG`
- `EST_12_ORG`
- `EST_16_ORG`
- `RACK_ICELILIS`
- `VOLUMEN_BASE_1M3`

En los workbooks el modelo `unidad` usa estas columnas nuevas:

- `tarifa_unidad_mensual_RD$`
- `unidad_tipo`
- `unidades_incluidas`
- `unidades_contratadas`

Esto permite aterrizar IceysPack como red de micro-hubs modulares sin romper compatibilidad con la facturación existente.

## Sitio Hostinger

En `assets/js/config.js` del sitio:

- `backendApiBase`: dominio de Render
- `trackingEndpoint`: `/api/tracking/`
- `submitEndpoint`: `/api/public/orders`
- `leadEndpoint`: `/api/public/leads`

## Notas de arquitectura

Esta versión sigue siendo **Santiago-first**, pero ya queda preparada para crecer a:
- más transportistas
- hubs
- aliados
- nuevos tenants
- más ciudades


## Sincronización automática al Excel operativo

- El core sincroniza automáticamente `ORDENES`, `EVENTOS`, `LEADS`, `SESSIONS`, `CHAT_LOG` y `TRACKING_PUBLIC` al workbook de operaciones.
- Por defecto usa `workbooks/IceysPack_Operaciones_Santiago_PRO.xlsx`.
- Puedes cambiarlo con `OPERATIONS_WORKBOOK_PATH`.
- Para desactivar temporalmente la escritura automática: `OPERATIONS_AUTOSYNC_ENABLED=false`.

## Google Sheets como fuente viva (nuevo)

Esta versión soporta modo híbrido sin perder funciones:

- **MASTER** puede leerse directo desde Google Sheets.
- **OPERACIONES** puede sincronizarse también a Google Sheets.
- El flujo local con `data_live/`, `runtime/` y workbook Excel sigue funcionando como respaldo.

### Variables nuevas

- `GOOGLE_SHEETS_ENABLED=true`
- `GOOGLE_SHEETS_MASTER_ID=<id del Google Sheet master>`
- `GOOGLE_SHEETS_OPERATIONS_ID=<id del Google Sheet operaciones>`
- `GOOGLE_SERVICE_ACCOUNT_JSON` o `GOOGLE_SERVICE_ACCOUNT_JSON_BASE64` o `GOOGLE_SERVICE_ACCOUNT_FILE`

### Flujo recomendado

1. Crea dos Google Sheets: **MASTER** y **OPERACIONES**.
2. Comparte ambos con el email de la cuenta de servicio de Google como **Editor**.
3. Sube la estructura inicial desde los Excel PRO:

```bash
python scripts/bootstrap_google_sheets.py <MASTER_SHEET_ID> workbooks/IceysPack_Master_Santiago_PRO.xlsx
python scripts/bootstrap_google_sheets.py <OPERATIONS_SHEET_ID> workbooks/IceysPack_Operaciones_Santiago_PRO.xlsx
```

4. En Render activa:

```env
GOOGLE_SHEETS_ENABLED=true
GOOGLE_SHEETS_MASTER_ID=...
GOOGLE_SHEETS_OPERATIONS_ID=...
OPERATIONS_AUTOSYNC_ENABLED=true
```

### Comportamiento

- Si Google Sheets está activo, el core intenta leer el **MASTER** desde Sheets.
- Si falla la API o faltan credenciales, cae automáticamente al respaldo local en `data_live/`.
- La sincronización operativa ahora escribe al Excel operativo **y también** al Google Sheet operativo si está configurado.
