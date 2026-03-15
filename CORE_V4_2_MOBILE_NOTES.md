# IceysPack Core v4.2 Mobile Ready

## Qué se añadió
- Autenticación móvil por OTP de prueba:
  - `POST /api/auth/request-otp`
  - `POST /api/auth/verify-otp`
  - `GET /api/auth/me`
  - `POST /api/auth/logout`
- Portales móviles conectados al mismo core:
  - Cliente:
    - `GET /api/customer/profile`
    - `PATCH /api/customer/profile`
    - `GET /api/customer/orders`
    - `GET /api/customer/orders/{order_id}`
    - `GET /api/customer/addresses`
    - `POST /api/customer/addresses`
    - `PATCH /api/customer/addresses/{address_id}`
    - `DELETE /api/customer/addresses/{address_id}`
  - Repartidor:
    - `GET /api/driver/profile`
    - `PATCH /api/driver/profile`
    - `POST /api/driver/availability`
    - `GET /api/driver/assignments`
    - `GET /api/driver/assignments/{id}`
    - `POST /api/driver/assignments/{id}/accept`
    - `POST /api/driver/assignments/{id}/status`
    - `POST /api/driver/assignments/{id}/location`
    - `POST /api/driver/assignments/{id}/incident`
    - `POST /api/driver/assignments/{id}/evidence`
- Config pública para app:
  - `GET /api/public/config`
  - `GET /api/public/app-config`
- Registro de dispositivos push:
  - `POST /api/mobile/push-token`
  - `DELETE /api/mobile/push-token`
- Tracking enriquecido con:
  - `pickup`
  - `dropoff`
  - `amount`
  - `last_location`
  - `events` normalizados para la app

## Persistencia nueva en runtime
- `runtime/mobile/users_app.json`
- `runtime/mobile/auth_challenges.json`
- `runtime/mobile/auth_tokens.json`
- `runtime/mobile/customer_addresses.json`
- `runtime/mobile/driver_state.json`
- `runtime/mobile/push_devices.json`
- `runtime/mobile/driver_locations.jsonl`
- `runtime/mobile/driver_incidents.jsonl`
- `runtime/mobile/delivery_evidence.jsonl`

## Alineación con Sheets
Se añadió sincronización del core hacia estas hojas operativas si existen:
- `USUARIOS_APP`
- `PUSH_DEVICES`
- `ASIGNACIONES_REPARTIDOR`
- `UBICACIONES_REPARTIDOR`
- `EVIDENCIAS_ENTREGA`
- `INCIDENCIAS_OPERATIVAS`
- `ADMIN_AUDIT`
- `SYSTEM_EVENTS`
- `SYSTEM_ERRORS`

## Workbooks internos actualizados
Los workbooks incluidos en `workbooks/` fueron sustituidos por las versiones alineadas para app:
- MASTER v5 app-ready
- OPERACIONES v5 app-ready

## Compatibilidad mantenida
No se eliminaron funciones previas del core.
Se conservaron:
- rutas públicas existentes
- admin
- transporte/carga
- storage/hubs
- tracking web
- proforma/facturas
- sync a operaciones
