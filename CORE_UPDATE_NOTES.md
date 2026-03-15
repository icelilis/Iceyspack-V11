# IceysPack Core Update Notes

## Cambios aplicados

### Proforma / Facturas
- Nuevo servicio `app/services/invoice_service.py`.
- Nuevo store `app/storage/invoices_store.py`.
- Generación automática de proforma al crear pedido público.
- Nuevas rutas:
  - `GET /api/public/orders/{order_id}/proforma`
  - `GET /api/public/proformas/{invoice_id}`
  - `GET /api/admin/invoices`
  - `GET /api/admin/orders/{order_id}/proforma`
  - `GET /api/admin/invoices/{invoice_id}`
- Persistencia en `runtime/billing/invoices.json`.
- Sync de `FACTURAS` hacia workbook/Google Sheets.

### COD
- `cod_allowed_for_city()` ahora interpreta `COD_CIUDADES` como lista de cobertura.
- Si la ciudad existe en la hoja y `cod_habilitado` viene vacío, el core la trata como habilitada.

### Transporte / Mudanza
- Normalización de aliases de `tipo_servicio` y `tipo_camion`.
- Conserva `mudanza` cuando viene desde la solicitud.
- Si la fila de tarifa existe pero todos los montos están vacíos, genera cotización con defaults seguros y marca revisión comercial.
- Nuevos campos en la cotización:
  - `pricing_source`
  - `needs_review`
  - `estado_cotizacion=ESTIMADA_CON_DEFAULTS` cuando aplica.

### Datos / Salud
- `health` ahora reporta `billing_runtime`.
- `build_data_status_summary()` agrega warnings sobre:
  - tarifas de carga vacías
  - uso de COD por lista con celdas vacías

## Validaciones manuales ejecutadas
- Creación de pedido público y generación de proforma.
- Sync de proforma a `FACTURAS` en workbook de operaciones.
- Cotización de mudanza con montos no cero usando fallback por defaults.
- Consulta pública de proforma por pedido.
