from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import load_workbook

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.integrations.google_sheets import GoogleSheetsUnavailable, open_spreadsheet  # noqa: E402


def upload_workbook(spreadsheet_id: str, workbook_path: Path) -> None:
    wb = load_workbook(workbook_path, data_only=False)
    ss = open_spreadsheet(spreadsheet_id)
    existing = {ws.title for ws in ss.worksheets()}

    for title in wb.sheetnames:
        matrix = []
        ws_local = wb[title]
        for row in ws_local.iter_rows(values_only=True):
            matrix.append(['' if value is None else value for value in row])
        if title not in existing:
            cols = max(26, len(matrix[0]) + 10 if matrix else 26)
            rows = max(100, len(matrix) + 20)
            ss.add_worksheet(title=title, rows=rows, cols=cols)
        ws = ss.worksheet(title)
        ws.clear()
        if matrix:
            ws.update('A1', matrix, value_input_option='USER_ENTERED')
        print(f'Uploaded {title} -> {spreadsheet_id}')


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit('Usage: python scripts/bootstrap_google_sheets.py <spreadsheet_id> <workbook.xlsx>')
    spreadsheet_id = sys.argv[1].strip()
    workbook_path = Path(sys.argv[2]).resolve()
    if not workbook_path.exists():
        raise SystemExit(f'Workbook not found: {workbook_path}')
    try:
        upload_workbook(spreadsheet_id, workbook_path)
    except GoogleSheetsUnavailable as exc:
        raise SystemExit(str(exc))


if __name__ == '__main__':
    main()
