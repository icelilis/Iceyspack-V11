from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_LIVE_DIR = BASE_DIR / 'data_live'
RUNTIME_DIR = BASE_DIR / 'runtime'


def _env_bool(name: str, default: str = 'false') -> bool:
    return os.getenv(name, default).strip().lower() in {'1', 'true', 'yes', 'si', 'sí', 'on'}


def _default_auth_return_dev_otp() -> bool:
    env = os.getenv('APP_ENV', 'development').strip().lower()
    fallback = 'false' if env == 'production' else 'true'
    return _env_bool('AUTH_RETURN_DEV_OTP', fallback)


@dataclass
class Settings:
    app_name: str = os.getenv('APP_NAME', 'IceysPack Core')
    env: str = os.getenv('APP_ENV', 'development')
    debug: bool = _env_bool('APP_DEBUG', 'false')

    data_live_dir: Path = DATA_LIVE_DIR
    runtime_dir: Path = RUNTIME_DIR

    aliases_csv: Path = DATA_LIVE_DIR / 'aliases.csv'
    zones_csv: Path = DATA_LIVE_DIR / 'zones.csv'
    tariffs_csv: Path = DATA_LIVE_DIR / 'tariffs.csv'
    couriers_csv: Path = DATA_LIVE_DIR / 'couriers.csv'
    transportistas_csv: Path = DATA_LIVE_DIR / 'transportistas.csv'
    routing_rules_csv: Path = DATA_LIVE_DIR / 'routing_rules.csv'
    config_json: Path = DATA_LIVE_DIR / 'config.json'
    cod_cities_csv: Path = DATA_LIVE_DIR / 'cod_cities.csv'
    tenants_csv: Path = DATA_LIVE_DIR / 'tenants.csv'
    ally_points_csv: Path = DATA_LIVE_DIR / 'ally_points.csv'
    hubs_csv: Path = DATA_LIVE_DIR / 'hubs.csv'
    direcciones_validas_csv: Path = DATA_LIVE_DIR / 'direcciones_validas.csv'
    hub_locations_csv: Path = DATA_LIVE_DIR / 'hub_locations.csv'
    storage_tariffs_csv: Path = DATA_LIVE_DIR / 'storage_tariffs.csv'
    storage_clients_csv: Path = DATA_LIVE_DIR / 'storage_clients.csv'
    storage_products_csv: Path = DATA_LIVE_DIR / 'storage_products.csv'
    transportistas_carga_csv: Path = DATA_LIVE_DIR / 'transportistas_carga.csv'
    camiones_carga_csv: Path = DATA_LIVE_DIR / 'camiones_carga.csv'
    tarifas_carga_mudanza_csv: Path = DATA_LIVE_DIR / 'tarifas_carga_mudanza.csv'

    sessions_dir: Path = RUNTIME_DIR / 'sessions'
    orders_dir: Path = RUNTIME_DIR / 'orders'
    events_dir: Path = RUNTIME_DIR / 'events'
    logs_dir: Path = RUNTIME_DIR / 'logs'
    inbound_dir: Path = RUNTIME_DIR / 'inbound'
    leads_dir: Path = RUNTIME_DIR / 'leads'
    processed_dir: Path = RUNTIME_DIR / 'processed'
    warehouse_dir: Path = RUNTIME_DIR / 'warehouse'
    transport_dir: Path = RUNTIME_DIR / 'transport'
    billing_dir: Path = RUNTIME_DIR / 'billing'
    mobile_dir: Path = RUNTIME_DIR / 'mobile'
    workbooks_dir: Path = BASE_DIR / 'workbooks'

    packages_hub_path: Path = RUNTIME_DIR / 'warehouse' / 'packages_hub.json'
    hub_movements_path: Path = RUNTIME_DIR / 'warehouse' / 'movements_hub.jsonl'
    storage_inventory_path: Path = RUNTIME_DIR / 'warehouse' / 'inventory_storage.json'
    storage_movements_path: Path = RUNTIME_DIR / 'warehouse' / 'movements_inventory.jsonl'
    storage_billing_path: Path = RUNTIME_DIR / 'warehouse' / 'billing_storage.json'
    hub_audits_path: Path = RUNTIME_DIR / 'warehouse' / 'audits_hub.jsonl'

    transport_requests_path: Path = RUNTIME_DIR / 'transport' / 'requests_transport.json'
    cargo_quotes_path: Path = RUNTIME_DIR / 'transport' / 'quotes_cargo.json'
    cargo_orders_path: Path = RUNTIME_DIR / 'transport' / 'orders_cargo.json'
    cargo_movements_path: Path = RUNTIME_DIR / 'transport' / 'movements_cargo.jsonl'

    invoices_path: Path = RUNTIME_DIR / 'billing' / 'invoices.json'

    admin_token: str = os.getenv('ADMIN_TOKEN', 'changeme')
    auth_return_dev_otp: bool = _default_auth_return_dev_otp()
    public_base_url: str = os.getenv('PUBLIC_BASE_URL', '').rstrip('/')
    default_city: str = os.getenv('DEFAULT_CITY', 'SANTIAGO').strip().upper()
    default_hub_id: str = os.getenv('DEFAULT_HUB_ID', 'HUB-SCL-01').strip().upper()
    order_id_prefix: str = os.getenv('ORDER_ID_PREFIX', 'IP')
    package_id_prefix: str = os.getenv('PACKAGE_ID_PREFIX', 'PKG')
    movement_id_prefix: str = os.getenv('MOVEMENT_ID_PREFIX', 'MOV')
    auto_dispatch_on_create: bool = _env_bool('AUTO_DISPATCH_ON_CREATE', 'false')
    operations_autosync_enabled: bool = _env_bool('OPERATIONS_AUTOSYNC_ENABLED', 'true')
    data_backend: str = os.getenv('DATA_BACKEND', 'local').strip().lower()
    google_sheets_enabled: bool = _env_bool('GOOGLE_SHEETS_ENABLED', 'false')
    google_sheets_master_id: str = os.getenv('GOOGLE_SHEETS_MASTER_ID', '').strip()
    google_sheets_operations_id: str = os.getenv('GOOGLE_SHEETS_OPERATIONS_ID', '').strip()

    messaging_provider: str = os.getenv('MESSAGING_PROVIDER', 'meta').strip().lower()
    meta_api_version: str = os.getenv('META_API_VERSION', 'v22.0').strip()
    meta_access_token: str = os.getenv('META_ACCESS_TOKEN', '').strip()
    meta_phone_number_id: str = os.getenv('META_PHONE_NUMBER_ID', '').strip()
    meta_verify_token: str = os.getenv('META_VERIFY_TOKEN', '').strip()
    meta_app_id: str = os.getenv('META_APP_ID', '').strip()
    meta_app_secret: str = os.getenv('META_APP_SECRET', '').strip()
    meta_waba_id: str = os.getenv('META_WABA_ID', '').strip()
    meta_enforce_signature: bool = _env_bool('META_ENFORCE_SIGNATURE', 'false')

    allowed_origins_raw: str = os.getenv('ALLOWED_ORIGINS', '*').strip()
    default_country_code: str = os.getenv('DEFAULT_COUNTRY_CODE', '1').strip()

    @property
    def allowed_origins(self) -> list[str]:
        raw = self.allowed_origins_raw
        if not raw or raw == '*':
            return ['*']
        return [item.strip() for item in raw.split(',') if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        app_name=os.getenv('APP_NAME', 'IceysPack Core'),
        env=os.getenv('APP_ENV', 'development'),
        debug=_env_bool('APP_DEBUG', 'false'),
        admin_token=os.getenv('ADMIN_TOKEN', 'changeme'),
        auth_return_dev_otp=_default_auth_return_dev_otp(),
        public_base_url=os.getenv('PUBLIC_BASE_URL', '').rstrip('/'),
        default_city=os.getenv('DEFAULT_CITY', 'SANTIAGO').strip().upper(),
        default_hub_id=os.getenv('DEFAULT_HUB_ID', 'HUB-SCL-01').strip().upper(),
        order_id_prefix=os.getenv('ORDER_ID_PREFIX', 'IP'),
        package_id_prefix=os.getenv('PACKAGE_ID_PREFIX', 'PKG'),
        movement_id_prefix=os.getenv('MOVEMENT_ID_PREFIX', 'MOV'),
        auto_dispatch_on_create=_env_bool('AUTO_DISPATCH_ON_CREATE', 'false'),
        operations_autosync_enabled=_env_bool('OPERATIONS_AUTOSYNC_ENABLED', 'true'),
        data_backend=os.getenv('DATA_BACKEND', 'local').strip().lower(),
        google_sheets_enabled=_env_bool('GOOGLE_SHEETS_ENABLED', 'false'),
        google_sheets_master_id=os.getenv('GOOGLE_SHEETS_MASTER_ID', '').strip(),
        google_sheets_operations_id=os.getenv('GOOGLE_SHEETS_OPERATIONS_ID', '').strip(),
        messaging_provider=os.getenv('MESSAGING_PROVIDER', 'meta').strip().lower(),
        meta_api_version=os.getenv('META_API_VERSION', 'v22.0').strip(),
        meta_access_token=os.getenv('META_ACCESS_TOKEN', '').strip(),
        meta_phone_number_id=os.getenv('META_PHONE_NUMBER_ID', '').strip(),
        meta_verify_token=os.getenv('META_VERIFY_TOKEN', '').strip(),
        meta_app_id=os.getenv('META_APP_ID', '').strip(),
        meta_app_secret=os.getenv('META_APP_SECRET', '').strip(),
        meta_waba_id=os.getenv('META_WABA_ID', '').strip(),
        meta_enforce_signature=_env_bool('META_ENFORCE_SIGNATURE', 'false'),
        allowed_origins_raw=os.getenv('ALLOWED_ORIGINS', '*').strip(),
        default_country_code=os.getenv('DEFAULT_COUNTRY_CODE', '1').strip(),
    )
