from datetime import date
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from src.trade.core.pipeline import extract_document
from src.trade.core.prompting import COMMON_RULES
from src.trade.doctypes.packing_list import SPEC
from src.trade.doctypes.packing_list.prompt import SYSTEM_PROMPT
from src.trade.doctypes.packing_list.schema import PackingList, PackingListItem
from src.trade.doctypes.packing_list.validators import (
    total_gross_weight_mismatch, total_net_weight_mismatch, total_packages_mismatch)
from trade_helpers import assert_schema_matches_sheet

FIXTURE = (Path(__file__).parent / "fixtures" / "packing_list.txt").read_text(encoding="utf-8")

# What a good LLM returns for the fixture: blank "Packing list No:" and empty weight / Total cells stay null.
GOOD_LLM = {
    "documentTitle": "PACKING LIST",
    "packingListNo": None,
    "packingListDate": "2025-11-25",
    "sellerName": "HANOI TEXTILE AND GARMENT JOINT STOCK CORPORATION",
    "sellerAddress": "NO.25/13 LINH NAM, ST., HOANG MAI DIST., HANOI CITY, VIET NAM",
    "buyerName": "NAKAYAMA SHOJI CO LTD",
    "buyerAddress": "1-3-18 TOSABORI,NISHI-KU,OSAKA, JAPAN",
    "tradeTerm": "CIF OSAKA, JAPAN",
    "quantityTolerance": "QUANTITY 10 PERCENTAGE MORE OR LESS ALLOWED",
    "itemList": [{
        "lineNo": 1,
        "productName": "100 PERCENT COTTON CARDED NE 20/1 UNWAX FOR WEAVING CONTAMINATION FREE YARN "
                       "(US AND BR COTTON) YARN LENGTH FIXED (OVER 32032M PER A CONE)",
        "quantity": "18,370.80",
        "unit": "KGS",
        "packingSpecification": "0.945KGS/CONE 24CONES/CARTON",
        "unitPrice": "USD 2.70",
        "netWeight": None,
        "grossWeight": None,
    }],
    "totalPackages": None,
    "totalNetWeight": None,
    "totalGrossWeight": None,
}


def _pl(items, **totals):
    return PackingList(itemList=[PackingListItem(**i) for i in items], **totals)


# (a) schema vs Excel sheet
def test_schema_matches_sheet():
    assert_schema_matches_sheet(PackingList, "PL")


def test_spec():
    assert SPEC.doc_type == "PACKING_LIST" and SPEC.path == "/trade/packing-list"
    assert SPEC.model is PackingList and not SPEC.per_page and SPEC.extractor is None
    assert SPEC.title_markers == ("PACKING LIST", "PACKING/WEIGHT LIST")


# (b) end-to-end on the fixture
def test_fixture_end_to_end(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    spy = fake_llm(GOOD_LLM)
    body = extract_document("pl.pdf", "pl.pdf", SPEC, "plain", None, 60)
    assert spy.calls[0]["system_prompt"] == SYSTEM_PROMPT
    assert body["docType"] == "PACKING_LIST" and body["extraction_method"] == "llm"
    d = body["data"]
    assert d.packingListNo is None
    assert d.packingListDate == date(2025, 11, 25)
    assert d.sellerName == "HANOI TEXTILE AND GARMENT JOINT STOCK CORPORATION"
    assert d.buyerName == "NAKAYAMA SHOJI CO LTD"
    assert "10 PERCENTAGE" in d.quantityTolerance
    assert d.tradeTerm == "CIF OSAKA, JAPAN"
    item = d.itemList[0]
    assert item.lineNo == 1.0
    assert item.quantity == 18370.8 and item.unit == "KGS" and item.unitPrice == 2.7
    assert item.packingSpecification == "0.945KGS/CONE 24CONES/CARTON"
    assert body["validation"]["missingRequired"] == [
        "packingListNo", "itemList[0].grossWeight", "totalPackages", "totalNetWeight", "totalGrossWeight"]
    assert body["validation"]["warnings"] == []
    assert d.model_dump()["packingListDate"] == "25/11/2025"


def test_blank_packing_list_no_label_stays_null(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm({**GOOD_LLM, "packingListNo": "N/A"})
    body = extract_document("pl.pdf", "pl.pdf", SPEC, "plain", None, 60)
    assert body["data"].packingListNo is None and "packingListNo" in body["validation"]["missingRequired"]


# (c) validators
@pytest.mark.parametrize("check,field,total,code", [
    (total_gross_weight_mismatch, "grossWeight", "totalGrossWeight", "TOTAL_GW_MISMATCH"),
    (total_net_weight_mismatch, "netWeight", "totalNetWeight", "TOTAL_NW_MISMATCH"),
    (total_packages_mismatch, "numberOfPackages", "totalPackages", "TOTAL_PACKAGES_MISMATCH"),
])
def test_total_validators(check, field, total, code):
    items = [{field: "1,000.50"}, {field: 500}]
    assert check(_pl(items, **{total: 1500.5})) == []
    assert check(_pl(items, **{total: 1600})) == [code]
    assert check(_pl(items)) == []                                   # total missing
    assert check(_pl([{field: 10}, {}], **{total: 99})) == []        # a line value missing
    assert check(_pl([], **{total: 10})) == []                       # no lines
    assert check(PackingList()) == []


# (d) prompt
def test_prompt():
    assert len(SYSTEM_PROMPT) <= 8000
    assert COMMON_RULES in SYSTEM_PROMPT
    for marker in ("PACKING LIST", "BENEFICIARY", "APPLICANT", "Packing list No:"):
        assert marker in SYSTEM_PROMPT
    for foreign in ("drawee", "Incoterms named place", "Notify party", "certificate"):
        assert foreign.lower() not in SYSTEM_PROMPT.lower()


# (e) route
def test_route(fake_ocr, fake_llm, tmp_path, monkeypatch):
    from src.api.routes import trade

    router = APIRouter()
    monkeypatch.setattr(trade, "router", router)
    monkeypatch.setattr(trade, "new_session", lambda: ("s", tmp_path))
    trade.add_trade_route(SPEC)
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.post(SPEC.path).status_code == 422
    fake_ocr([FIXTURE])
    fake_llm(GOOD_LLM)
    r = client.post(SPEC.path, files={"file": ("pl.png", b"\x89PNG")})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["packingListDate"] == "25/11/2025" and data["itemList"][0]["quantity"] == 18370.8


# (f) LLM failure
def test_llm_failure_keeps_envelope(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm(None)
    body = extract_document("pl.pdf", "pl.pdf", SPEC, "plain", None, 60)
    assert body["data"] is None and body["extraction_method"] == "failed"
    assert body["fallback_reason"] == "timeout"
    assert body["validation"] == {"missingRequired": [], "warnings": []}
    assert {"filename", "docType", "duration_sec", "ocr_mode", "page_count", "raw_text", "text_sources",
            "llm", "timings"} <= set(body)
