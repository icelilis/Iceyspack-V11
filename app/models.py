from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class QuoteRequest(BaseModel):
    pickup_text: str = Field('', min_length=0)
    dropoff_text: str = Field('', min_length=0)
    city: str | None = None
    tenant_id: str | None = None
    cod_total: float | None = None
    pickup_city: str | None = None
    pickup_sector: str | None = None
    pickup_subsector: str | None = None
    pickup_reference: str | None = None
    dropoff_city: str | None = None
    dropoff_sector: str | None = None
    dropoff_subsector: str | None = None
    dropoff_reference: str | None = None


class QuoteResponse(BaseModel):
    ok: bool
    price: int | None = None
    pickup_zone: str | None = None
    dropoff_zone: str | None = None
    pickup_code: str | None = None
    dropoff_code: str | None = None
    route_type: str | None = None
    cod_allowed: bool | None = None
    hub_suggested: str | None = None
    structured_ok: bool | None = None
    risk_level: str | None = None
    message: str


class CreateOrderRequest(BaseModel):
    customer_name: str
    customer_phone: str
    pickup_text: str = ''
    dropoff_text: str = ''
    city: str | None = None
    tenant_id: str | None = None
    cod_total: float = Field(default=0, ge=0)
    notes: str = ''
    source: str = 'api'
    source_page: str = ''
    request_type: str = 'delivery'
    pickup_city: str | None = None
    pickup_sector: str | None = None
    pickup_subsector: str | None = None
    pickup_reference: str | None = None
    dropoff_city: str | None = None
    dropoff_sector: str | None = None
    dropoff_subsector: str | None = None
    dropoff_reference: str | None = None


class LeadRequest(BaseModel):
    kind: Literal['business', 'courier', 'contact', 'generic'] = 'generic'
    title: str = 'Lead web'
    payload: dict[str, Any] = Field(default_factory=dict)
    source: str = 'website'
    source_page: str = ''
    campaign: str = ''
    desired_service: str = ''
    channel: str = 'website'


class IntakeRequest(BaseModel):
    kind: Literal['business', 'courier', 'contact', 'generic'] = 'generic'
    title: str = 'Intake web'
    customer_name: str = ''
    customer_phone: str = ''
    city: str = ''
    desired_service: str = ''
    payload: dict[str, Any] = Field(default_factory=dict)
    source: str = 'website'
    source_page: str = ''
    campaign: str = ''
    channel: str = 'website'


class LeadBoardActionRequest(BaseModel):
    lead_id: str
    action_code: str
    assignee: str = ''
    note: str = ''
    outcome: str = 'in_progress'
    next_step: str = ''
    lead_status: str = ''


class GenericInboundMessage(BaseModel):
    from_number: str
    body: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class CourierCommandRequest(BaseModel):
    from_number: str
    body: str


class UpdateOrderStatusRequest(BaseModel):
    status: Literal['CREATED','QUOTED','DISPATCHED','ASSIGNED','PICKED_UP','IN_TRANSIT','DELIVERED','CANCELLED','COD_COLLECTED','DEPOSIT_REPORTED']
    actor_phone: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class StorageInventoryUpsertRequest(BaseModel):
    fecha_snapshot: str = ''
    cliente_id: str
    sku: str
    hub_id: str
    location_id: str
    cantidad_en_stock: float = Field(default=0, ge=0)
    estado_stock: str = ''
    observacion: str = ''


class StorageMovementRequest(BaseModel):
    fecha: str = ''
    tipo_movimiento: str
    cliente_id: str
    sku: str
    hub_id: str
    location_id_origen: str = ''
    location_id_destino: str = ''
    cantidad: float = Field(default=0, gt=0)
    package_id: str = ''
    referencia: str = ''
    usuario: str = ''
    evidencia_url: str = ''
    observacion: str = ''


class HubPackageMoveRequest(BaseModel):
    package_id: str
    accion: str
    hub_origen: str = ''
    location_origen: str = ''
    hub_destino: str = ''
    location_destino: str = ''
    usuario: str = ''
    rol_usuario: str = ''
    evidencia_url: str = ''
    observacion: str = ''


class TransportRequestCreate(BaseModel):
    cliente_nombre: str
    telefono: str
    origen_ciudad: str
    origen_sector: str = ''
    origen_subsector: str = ''
    destino_ciudad: str
    destino_sector: str = ''
    destino_subsector: str = ''
    origen_direccion: str = ''
    destino_direccion: str = ''
    tipo_servicio: str = 'carga_pesada'
    tipo_carga: str = ''
    peso_estimado_kg: float = Field(default=0, ge=0)
    volumen_estimado_m3: float = Field(default=0, ge=0)
    tipo_camion_sugerido: str = ''
    ayudantes_requeridos: int = Field(default=0, ge=0)
    piso_origen: int = Field(default=0, ge=0)
    piso_destino: int = Field(default=0, ge=0)
    horas_espera: float = Field(default=0, ge=0)
    descripcion: str = ''
    canal: str = 'web'
    notas: str = ''


class TransportQuoteCreate(BaseModel):
    solicitud_id: str = ''
    tarifa_id: str = ''
    tipo_servicio: str = 'carga_pesada'
    tipo_camion: str = ''
    origen_ciudad: str = ''
    destino_ciudad: str = ''
    km_estimados: float = Field(default=0, ge=0)
    ayudantes: int = Field(default=0, ge=0)
    piso_origen: int = Field(default=0, ge=0)
    piso_destino: int = Field(default=0, ge=0)
    horas_espera: float = Field(default=0, ge=0)
    observacion: str = ''


class CargoOrderCreate(BaseModel):
    cotizacion_id: str
    fecha_programada: str = ''
    transportista_carga_id: str = ''
    camion_id: str = ''
    cliente_nombre: str = ''
    telefono: str = ''
    direccion_origen: str = ''
    direccion_destino: str = ''
    observacion: str = ''


class CargoMovementCreate(BaseModel):
    orden_carga_id: str
    estado_nuevo: str
    estado_anterior: str = ''
    transportista_carga_id: str = ''
    camion_id: str = ''
    usuario: str = ''
    evidencia_url: str = ''
    observacion: str = ''


class DispatchResult(BaseModel):
    order_id: str
    dispatched_count: int
    route_type: str
    transportista: str | None = None
