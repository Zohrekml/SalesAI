import io

from openpyxl import Workbook, load_workbook


def build_template_xlsx(headers: list[str], example_row: list[str]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    ws.append(example_row)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def read_rows(file_bytes: bytes, column_aliases: dict[str, list[str]]) -> list[dict[str, str]]:
    """Parses an uploaded xlsx file into a list of dicts keyed by the canonical field names
    in `column_aliases`. Header matching is case-insensitive and accepts any of the aliases
    (Persian or English) listed for each field."""
    wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    ws = wb.active

    rows = ws.iter_rows(values_only=True)
    header_row = next(rows, None)
    if header_row is None:
        return []

    field_by_column: dict[int, str] = {}
    for index, cell in enumerate(header_row):
        if cell is None:
            continue
        cell_text = str(cell).strip().lower()
        for field, aliases in column_aliases.items():
            if cell_text in (alias.lower() for alias in aliases):
                field_by_column[index] = field
                break

    results = []
    for row in rows:
        record: dict[str, str] = {}
        for index, field in field_by_column.items():
            value = row[index] if index < len(row) else None
            record[field] = str(value).strip() if value is not None else ""
        if record:
            results.append(record)
    return results
