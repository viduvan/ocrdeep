from typing import List

import openpyxl
import pytest
from pydantic import BaseModel, Field

from src.trade.core.fields import tf
from src.trade.core.types import TradeNumber, TradeText
from trade_helpers import XLSX, assert_schema_matches_sheet, sheet_rows


def _sheet(tmp_path, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DEMO"
    ws.append(["title"]); ws.append(["note"]); ws.append(["STT", "Field name (EN)", "VI", "Type", "Bắt buộc", "Lặp"])
    for r in rows:
        ws.append(r)
    path = tmp_path / "demo.xlsx"
    wb.save(path)
    return path


ROWS = [[1, "Doc No.", "", "Text", "Y", None], [2, "Description", "", "Text", "N", "Lặp"],
        [None, "AUTHENTICATION (theo file chứng từ này)"], [3, "Signing time", "", "DateTime", "Y", None]]


class _Item(BaseModel):
    productName: TradeText = tf("Description")


class _Ok(BaseModel):
    docNo: TradeText = tf("Doc No.", required=True)
    itemList: List[_Item] = Field(default_factory=list)


class _Bad(BaseModel):
    docNo: TradeText = tf("Doc No.")
    productName: TradeText = tf("Description")
    extra: TradeNumber = tf("Extra")


def test_rows_stop_at_authentication(tmp_path):
    assert [r["name"] for r in sheet_rows("DEMO", _sheet(tmp_path, ROWS))] == ["Doc No.", "Description"]


def test_matching_schema_passes(tmp_path):
    assert_schema_matches_sheet(_Ok, "DEMO", xlsx=_sheet(tmp_path, ROWS))


def test_mismatches_are_all_reported(tmp_path):
    with pytest.raises(AssertionError) as e:
        assert_schema_matches_sheet(_Bad, "DEMO", xlsx=_sheet(tmp_path, ROWS))
    msg = str(e.value)
    assert "'Extra'" in msg and "required mismatch for 'Doc No.'" in msg and "'Description' repeated=True" in msg


def test_real_workbook_has_all_sheets():
    names = openpyxl.load_workbook(XLSX, read_only=True).sheetnames
    assert {"INV", "INV_VAT", "PL", "BOE", "BEN", "BL", "CO"} <= set(names)


def test_by_path_mode_uses_required_paths(tmp_path):
    class Item(BaseModel):
        productName: TradeText = None

    class Plain(BaseModel):
        docNo: TradeText = None
        itemList: List[Item] = Field(default_factory=list)

    rows = [[1, "docNo", "", "Text", "Y", None], [2, "itemList[].productName", "", "Text", "N", "Lặp"]]
    path = _sheet(tmp_path, rows)
    assert_schema_matches_sheet(Plain, "DEMO", by_path=True, required_paths=("docNo",), xlsx=path)
    with pytest.raises(AssertionError):
        assert_schema_matches_sheet(Plain, "DEMO", by_path=True, xlsx=path)
