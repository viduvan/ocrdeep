"""Keep each schema in step with its sheet in the Tradelink Excel field list."""
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Type

import openpyxl
from pydantic import BaseModel

from src.trade.core.schema_meta import is_required, iter_fields

XLSX = Path(__file__).resolve().parents[2] / "FPTIS_Tradelink_Data_Field_List_v4.xlsx"


def sheet_rows(sheet: str, xlsx: Path = XLSX) -> List[Dict[str, object]]:
    """Business rows of a sheet (AUTHENTICATION section excluded): name, required, repeated."""
    ws = openpyxl.load_workbook(xlsx, read_only=True)[sheet]
    rows = []
    for r in ws.iter_rows(min_row=4, values_only=True):
        name = r[1]
        if name is None:
            continue
        if r[0] is None and "AUTHENTICATION" in str(name):
            break
        rows.append({"name": str(name).strip(), "required": str(r[4]).strip().upper() == "Y",
                     "repeated": bool(r[5] and str(r[5]).strip().lower().startswith("lặp"))})
    return rows


def assert_schema_matches_sheet(model: Type[BaseModel], sheet: str, *, by_path: bool = False,
                                required_paths: Sequence[str] = (), xlsx: Optional[Path] = None) -> None:
    """Every sheet row has exactly one schema field, with the same 'Bắt buộc' flag, and repeated ('Lặp')
    rows live under itemList[].

    Default: rows match tf(excel=...) names. by_path=True (VAT, existing Invoice schema): column B holds the
    JSON path ("itemList[].amount") and the required flags come from required_paths."""
    rows = {row["name"]: row for row in sheet_rows(sheet, xlsx or XLSX)}
    fields = {(path if by_path else field.json_schema_extra["excel"]): (path, field)
              for path, field in iter_fields(model, all_fields=by_path)}
    problems = []
    for name in sorted(set(rows) - set(fields)):
        problems.append(f"in sheet, not in schema: {name!r}")
    for name in sorted(set(fields) - set(rows)):
        problems.append(f"in schema, not in sheet: {name!r}")
    for name in sorted(set(rows) & set(fields)):
        path, field = fields[name]
        required = path in required_paths if by_path else is_required(field)
        if rows[name]["required"] != required:
            problems.append(f"required mismatch for {name!r}: sheet={rows[name]['required']}")
        if rows[name]["repeated"] != path.startswith("itemList[]."):
            problems.append(f"{name!r} repeated={rows[name]['repeated']} but path is {path}")
    assert not problems, f"{model.__name__} vs sheet {sheet}:\n  " + "\n  ".join(problems)
