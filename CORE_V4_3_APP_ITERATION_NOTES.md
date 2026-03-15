# IceysPack Core v4.3 - App Iteration Notes

## Objetivo
Preparar mejor el core para la iteración 0.3 de la app **Iceys**, con foco en tracking de mapa más útil para cliente y repartidor.

## Cambios principales
- `tracking` ahora incluye `recent_locations` además de `last_location`.
- `driver assignment detail` ahora incluye:
  - `recent_locations`
  - `route_summary`
  - `events`, `incidents` y `evidence` ya listos para la UI.
- `mobile_store` ahora expone `list_driver_locations(order_id, limit)` para alimentar mapas y rutas recientes.
- Se mantuvo compatibilidad con las rutas ya existentes.

## Compatibilidad
- No se eliminaron rutas previas.
- `last_location` se mantiene para no romper web/app previas.
- `recent_locations` se agrega como mejora aditiva.

## Impacto para la app
- Cliente puede ver una polyline simple con puntos recientes.
- Repartidor puede abrir ruta y ver el historial corto de su trayecto.
- La UI ya puede refrescar tracking sin inventar estados.
