from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    import gspread
    from google.oauth2.service_account import Credentials
except Exception:  # pragma: no cover - optional dependency at runtime
    gspread = None
    Credentials = None

SHEETS_SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive',
]


class GoogleSheetsUnavailable(RuntimeError):
    pass


class WorksheetMissingError(KeyError):
    pass


def _resolve_service_account_info() -> dict[str, Any]:
    raw_json = os.getenv('GOOGLE_SERVICE_ACCOUNT_JSON', '').strip()
    raw_b64 = os.getenv('GOOGLE_SERVICE_ACCOUNT_JSON_BASE64', '').strip()
    raw_path = os.getenv('GOOGLE_SERVICE_ACCOUNT_FILE', '').strip()

    if raw_json:
        return json.loads(raw_json)
    if raw_b64:
        import base64

        decoded = base64.b64decode(raw_b64).decode('utf-8')
        return json.loads(decoded)
    if raw_path:
        return json.loads(Path(raw_path).read_text(encoding='utf-8'))
    raise GoogleSheetsUnavailable('Missing Google service account credentials.')


@lru_cache(maxsize=1)
def get_gspread_client():
    if gspread is None or Credentials is None:
        raise GoogleSheetsUnavailable('gspread/google-auth not installed.')
    info = _resolve_service_account_info()
    creds = Credentials.from_service_account_info(info, scopes=SHEETS_SCOPES)
    return gspread.authorize(creds)


@lru_cache(maxsize=8)
def open_spreadsheet(spreadsheet_id: str):
    if not spreadsheet_id:
        raise GoogleSheetsUnavailable('Spreadsheet id is required.')
    client = get_gspread_client()
    return client.open_by_key(spreadsheet_id)


def clear_caches() -> None:
    get_gspread_client.cache_clear()
    open_spreadsheet.cache_clear()


def worksheet_records(spreadsheet_id: str, worksheet_name: str) -> list[dict[str, Any]]:
    ws = open_spreadsheet(spreadsheet_id).worksheet(worksheet_name)
    return ws.get_all_records(default_blank='')


def worksheet_matrix(spreadsheet_id: str, worksheet_name: str) -> list[list[Any]]:
    ws = open_spreadsheet(spreadsheet_id).worksheet(worksheet_name)
    return ws.get_all_values()


def _ensure_headers(ws, headers: list[str]) -> list[str]:
    existing = ws.row_values(1)
    if not existing:
        ws.update('A1', [headers], value_input_option='USER_ENTERED')
        return headers
    return [str(h).strip() for h in existing if str(h).strip()]


def upsert_tabular_sheet(
    spreadsheet_id: str,
    worksheet_name: str,
    rows: list[dict[str, Any]],
    headers: list[str],
) -> int:
    ss = open_spreadsheet(spreadsheet_id)
    ws = ss.worksheet(worksheet_name)
    matrix: list[list[Any]] = [headers]
    for row in rows:
        matrix.append([row.get(header, '') for header in headers])
    ws.clear()
    ws.update('A1', matrix, value_input_option='USER_ENTERED')
    return max(0, len(matrix) - 1)


def upsert_rows_by_key(
    spreadsheet_id: str,
    worksheet_name: str,
    rows: list[dict[str, Any]],
    key_header: str,
    key_field: str,
    headers: list[str],
) -> int:
    ss = open_spreadsheet(spreadsheet_id)
    ws = ss.worksheet(worksheet_name)
    active_headers = _ensure_headers(ws, headers)
    header_index = {name: idx + 1 for idx, name in enumerate(active_headers)}
    key_col = header_index.get(key_header)
    if not key_col:
        raise WorksheetMissingError(f'Key header {key_header} missing on {worksheet_name}')

    key_values = ws.col_values(key_col)
    existing: dict[str, int] = {}
    first_blank: int | None = None
    for row_idx in range(2, max(len(key_values), 2) + 1):
        value = key_values[row_idx - 1] if row_idx - 1 < len(key_values) else ''
        key = str(value or '').strip()
        if key:
            existing[key] = row_idx
        elif first_blank is None:
            first_blank = row_idx
    next_append = max(len(key_values) + 1, 2)
    written = 0
    for row in rows:
        key = str(row.get(key_field) or '').strip()
        if not key:
            continue
        row_idx = existing.get(key)
        if row_idx is None:
            row_idx = first_blank or next_append
            if first_blank == row_idx:
                first_blank = None
            next_append = max(next_append, row_idx + 1)
            existing[key] = row_idx
        cells = []
        for header in headers:
            col = header_index.get(header)
            if not col or header not in row:
                continue
            value = row.get(header, '')
            cells.append(gspread.Cell(row=row_idx, col=col, value=value))
        if cells:
            ws.update_cells(cells, value_input_option='USER_ENTERED')
            written += 1
    return written


def append_unique_rows(
    spreadsheet_id: str,
    worksheet_name: str,
    rows: list[dict[str, Any]],
    signature_headers: list[str],
    headers: list[str],
) -> int:
    ss = open_spreadsheet(spreadsheet_id)
    ws = ss.worksheet(worksheet_name)
    active_headers = _ensure_headers(ws, headers)
    header_index = {name: idx + 1 for idx, name in enumerate(active_headers)}
    existing_rows = ws.get_all_values()
    existing: set[tuple[str, ...]] = set()
    for row in existing_rows[1:]:
        sig = []
        for header in signature_headers:
            col = header_index.get(header)
            sig.append(str(row[col - 1] if col and col - 1 < len(row) else '').strip())
        if any(sig):
            existing.add(tuple(sig))

    written = 0
    for row in rows:
        sig = tuple(str(row.get(header, '') or '').strip() for header in signature_headers)
        if not any(sig) or sig in existing:
            continue
        row_values = [row.get(header, '') if header in row else '' for header in active_headers]
        ws.append_row(row_values, value_input_option='USER_ENTERED')
        existing.add(sig)
        written += 1
    return written


def ensure_shared_readme() -> str:
    return (
        'Comparte ambos Google Sheets con el email de la cuenta de servicio '
        'como Editor para escritura y Lector/Editor para lectura.'
    )


def upsert_rows_by_signature(
    spreadsheet_id: str,
    worksheet_name: str,
    rows: list[dict[str, Any]],
    signature_headers: list[str],
    signature_fields: list[str],
    headers: list[str],
) -> int:
    ss = open_spreadsheet(spreadsheet_id)
    ws = ss.worksheet(worksheet_name)
    active_headers = _ensure_headers(ws, headers)
    header_index = {name: idx + 1 for idx, name in enumerate(active_headers)}
    sig_cols = [header_index.get(h) for h in signature_headers]
    if not all(sig_cols):
        raise WorksheetMissingError(f'Signature headers {signature_headers} missing on {worksheet_name}')

    existing_rows = ws.get_all_values()
    existing: dict[tuple[str, ...], int] = {}
    first_blank: int | None = None
    for row_idx, row in enumerate(existing_rows[1:], start=2):
        sig = tuple(str(row[col - 1] if col and col - 1 < len(row) else '').strip() for col in sig_cols)
        if any(sig):
            existing[sig] = row_idx
        elif first_blank is None:
            first_blank = row_idx
    next_append = max(len(existing_rows) + 1, 2)
    written = 0
    for row in rows:
        sig = tuple(str(row.get(field, '') or '').strip() for field in signature_fields)
        if not any(sig):
            continue
        row_idx = existing.get(sig)
        if row_idx is None:
            row_idx = first_blank or next_append
            if first_blank == row_idx:
                first_blank = None
            next_append = max(next_append, row_idx + 1)
            existing[sig] = row_idx
        cells = []
        for header in headers:
            col = header_index.get(header)
            if not col or header not in row:
                continue
            cells.append(gspread.Cell(row=row_idx, col=col, value=row.get(header, '')))
        if cells:
            ws.update_cells(cells, value_input_option='USER_ENTERED')
            written += 1
    return written
