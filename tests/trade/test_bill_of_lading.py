from datetime import date
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from src.trade.core.pipeline import extract_document
from src.trade.core.prompting import COMMON_RULES
from src.trade.doctypes.bill_of_lading import SPEC
from src.trade.doctypes.bill_of_lading.prompt import SYSTEM_PROMPT
from src.trade.doctypes.bill_of_lading.schema import BillOfLading, BillOfLadingItem
from src.trade.doctypes.bill_of_lading.validators import (
    check_container_no, check_container_weight, iso6346_valid)
from trade_helpers import assert_schema_matches_sheet

FIXTURE = (Path(__file__).parent / "fixtures" / "bill_of_lading.txt").read_text(encoding="utf-8")

# What a good LLM returns for the fixture (values copied from the fixture text).
LLM_JSON = {
    "blNo": "JWFEM24120648",
    "bookingNo": None,
    "shipper": "GUANGDONG NEW SHICHU IMPORT AND EXPORT COMPANY LIMITED, 6/F BLOCK 22,PHASE 3,TIANFULAI "
               "INTERNATIONAL INDUSTRIAL, CITY,NO.33,CHANGBAOXI, ROAD,RONGLI,RONGGUI,SHUNDE,FOSHAN,GUANGDONG,CHINA, "
               "TEL: 0757-26383347 FAX: 0757- 26682017",
    "consignee": "DAI PHUC VINH CO., LTD - HANOI BRANCH, ALLEY 70, DAN DI VILLAGE, UY NO COMMUNE, DONG ANH, "
                 "HA NOI, VIET NAM, TAX ID: 3600974909-003",
    "notifyParty": "SAME AS CONSIGNEE",
    "deliveryAgent": "V-MART LOGISTICS CO., LTD, ADD.: 38/6 TAN CANG, WARD 25, BINH THANH DISTRICT, "
                     "HO CHI MINH CITY, VIETNAM, TAX CODE: 0305418426",
    "preCarriageBy": None,
    "placeOfReceipt": None,
    "vesselName": "CA NAGOYA",
    "voyageNo": "2451W",
    "portOfLoading": "NANSHA PORT,CHINA",
    "portOfDischarge": "HAIPHONG,VIET NAM",
    "placeOfDelivery": "HAIPHONG,VIET NAM",
    "itemList": [{"containerNo": "BEAU6340730", "sealNo": "U612888", "containerType": "40'HQ",
                  "numberOfPackages": "4PACKAGES", "grossWeight": "6,350.000KGS", "measurement": "40.0000CBM"}],
    "marksAndNumbers": "GUANGDONG NEW SHICHU IMPORT AND EXPORT CO.,LTD, MADE IN CHINA",
    "numberOfPackages": 4,
    "kindOfPackages": "PACKAGES",
    "descriptionOfGoods": "4 AXIS CNC MILLING MACHINE, HS CODE:846592, HEAVY TWO HEAD BRUSH SANDER, "
                          "HS CODE:846593, RADIAL ARM SAW, HS CODE:846591",
    "grossWeight": "6,350.000KGS",
    "measurement": "40.0000CBM",
    "weightUnit": "KGS",
    "totalPackagesInWords": "SAY ONE(1X40'HQ) CONTAINER ONLY.",
    "freightTerms": "FREIGHT COLLECT",
    "numberOfOriginals": "THREE(3)",
    "placeOfIssue": "SHENZHEN,CHINA",
    "dateOfIssue": "2025-01-03",
    "shippedOnBoardDate": "2025-01-03",
    "carrierName": "SHENZHEN JW INTERNATIONAL TRANSPORTATION CO., LTD",
    "signedAs": "As Agent For the Carrier",
}


# (a) schema vs Excel sheet
def test_schema_matches_sheet():
    assert_schema_matches_sheet(BillOfLading, "BL")


def test_cross_document_field_names():
    names = set(BillOfLading.model_fields)
    assert {"blNo", "vesselName", "voyageNo", "portOfLoading", "portOfDischarge", "grossWeight",
            "weightUnit", "placeOfIssue", "itemList"} <= names
    assert {"containerNo", "sealNo"} <= set(BillOfLadingItem.model_fields)


def test_spec():
    assert SPEC.doc_type == "BILL_OF_LADING" and SPEC.path == "/trade/bill-of-lading"
    assert SPEC.model is BillOfLading and not SPEC.per_page and SPEC.extractor is None
    assert SPEC.title_markers == ("BILL OF LADING", "SEA WAYBILL")


# (b) end-to-end with the fixture
def test_extract_fixture(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    spy = fake_llm(LLM_JSON)
    body = extract_document("bl.pdf", "bl.pdf", SPEC, "plain", None, 60)
    assert len(spy.calls) == 1 and spy.calls[0]["system_prompt"] == SYSTEM_PROMPT
    assert body["docType"] == "BILL_OF_LADING" and body["extraction_method"] == "llm"
    d = body["data"]
    assert d.blNo == "JWFEM24120648"
    assert d.vesselName == "CA NAGOYA" and d.voyageNo == "2451W"
    assert d.preCarriageBy is None and d.placeOfReceipt is None
    assert d.portOfLoading == "NANSHA PORT,CHINA" and d.portOfDischarge == "HAIPHONG,VIET NAM"
    assert len(d.itemList) == 1
    item = d.itemList[0]
    assert item.containerNo == "BEAU6340730" and item.sealNo == "U612888" and item.containerType == "40'HQ"
    assert item.numberOfPackages == 4.0 and item.grossWeight == 6350.0 and item.measurement == 40.0
    assert d.grossWeight == 6350.0 and d.weightUnit == "KGS" and d.measurement == 40.0
    assert d.numberOfPackages == 4.0 and d.kindOfPackages == "PACKAGES"
    assert d.numberOfOriginals == 3
    assert d.placeOfIssue == "SHENZHEN,CHINA"
    assert d.dateOfIssue == date(2025, 1, 3) and d.shippedOnBoardDate == date(2025, 1, 3)
    assert d.carrierName == "SHENZHEN JW INTERNATIONAL TRANSPORTATION CO., LTD"
    assert body["validation"] == {"missingRequired": [], "warnings": []}
    dumped = d.model_dump()
    assert dumped["dateOfIssue"] == "03/01/2025" and dumped["shippedOnBoardDate"] == "03/01/2025"


def test_missing_required_fields_reported(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm({**LLM_JSON, "blNo": None, "portOfDischarge": "", "shippedOnBoardDate": "N/A"})
    body = extract_document("bl.pdf", "bl.pdf", SPEC, "plain", None, 60)
    assert body["validation"]["missingRequired"] == ["blNo", "portOfDischarge", "shippedOnBoardDate"]


def test_number_of_originals_in_words():
    assert BillOfLading(numberOfOriginals="THREE").numberOfOriginals == 3.0
    assert BillOfLading(numberOfOriginals="THREE(3)").numberOfOriginals == 3.0
    assert BillOfLading(numberOfOriginals=2).numberOfOriginals == 2.0
    assert BillOfLading(numberOfOriginals="ZERO OR SO").numberOfOriginals is None


# (c) validators
def test_iso6346():
    assert iso6346_valid("BEAU6340730")
    assert not iso6346_valid("BEAU6340731")
    assert iso6346_valid("beau 634073-0")
    assert not iso6346_valid("BEAU634073")


def test_container_no_check():
    ok = BillOfLading(itemList=[{"containerNo": "BEAU6340730"}, {"containerNo": None}])
    assert check_container_no(ok) == []
    bad = BillOfLading(itemList=[{"containerNo": "BEAU6340731"}, {"containerNo": "XYZ"}])
    assert check_container_no(bad) == ["CONTAINER_NO_CHECK_DIGIT"]
    assert check_container_no(BillOfLading()) == []


def test_container_weight_check():
    ok = BillOfLading(grossWeight=6350, itemList=[{"grossWeight": 6000}, {"grossWeight": 350}])
    assert check_container_weight(ok) == []
    bad = BillOfLading(grossWeight=6350, itemList=[{"grossWeight": 6000}])
    assert check_container_weight(bad) == ["CONTAINER_WEIGHT_MISMATCH"]
    assert check_container_weight(BillOfLading(grossWeight=6350)) == []
    assert check_container_weight(BillOfLading(itemList=[{"grossWeight": 1}])) == []
    assert check_container_weight(BillOfLading(grossWeight=6350, itemList=[{"grossWeight": 6000}, {}])) == []


def test_validators_registered(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    bad_item = {**LLM_JSON["itemList"][0], "containerNo": "BEAU6340731", "grossWeight": 6000}
    fake_llm({**LLM_JSON, "itemList": [bad_item]})
    body = extract_document("bl.pdf", "bl.pdf", SPEC, "plain", None, 60)
    assert sorted(body["validation"]["warnings"]) == ["CONTAINER_NO_CHECK_DIGIT", "CONTAINER_WEIGHT_MISMATCH"]


# (d) prompt
def test_prompt():
    assert len(SYSTEM_PROMPT) <= 8000
    assert COMMON_RULES in SYSTEM_PROMPT
    for marker in SPEC.title_markers:
        assert marker in SYSTEM_PROMPT
    assert "THREE(3)" in SYSTEM_PROMPT and "Pre-carriage by" in SYSTEM_PROMPT
    for other in ("INVOICE", "PACKING LIST", "CERTIFICATE OF ORIGIN", "BILL OF EXCHANGE"):
        assert other not in SYSTEM_PROMPT


# (e) route
@pytest.fixture
def client(tmp_path, monkeypatch):
    from src.api.routes import trade

    router = APIRouter()
    monkeypatch.setattr(trade, "router", router)
    monkeypatch.setattr(trade, "new_session", lambda: ("s", tmp_path))
    trade.add_trade_route(SPEC)
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_route(client, fake_ocr, fake_llm):
    assert client.post(SPEC.path).status_code == 422
    fake_ocr([FIXTURE])
    fake_llm(LLM_JSON)
    r = client.post(SPEC.path, files={"file": ("bl.png", b"\x89PNG")})
    assert r.status_code == 200
    body = r.json()
    assert body["docType"] == "BILL_OF_LADING"
    assert body["data"]["blNo"] == "JWFEM24120648" and body["data"]["dateOfIssue"] == "03/01/2025"
    assert body["data"]["itemList"][0]["containerNo"] == "BEAU6340730"


# (f) LLM failure
def test_llm_failure_envelope(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm(None)
    body = extract_document("bl.pdf", "bl.pdf", SPEC, "plain", None, 60)
    assert body["data"] is None and body["extraction_method"] == "failed"
    assert body["fallback_reason"] == "timeout"
    assert body["validation"] == {"missingRequired": [], "warnings": []}
    assert {"filename", "docType", "duration_sec", "ocr_mode", "page_count", "raw_text", "text_sources",
            "llm", "timings"} <= set(body)
