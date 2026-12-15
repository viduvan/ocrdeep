from datetime import date
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from src.trade.core.pipeline import extract_document
from src.trade.core.prompting import COMMON_RULES
from src.trade.doctypes.certificate_of_origin import SPEC
from src.trade.doctypes.certificate_of_origin.prompt import SYSTEM_PROMPT
from src.trade.doctypes.certificate_of_origin.schema import CertificateOfOrigin, CertificateOfOriginItem
from src.trade.doctypes.certificate_of_origin.validators import missing_origin
from trade_helpers import assert_schema_matches_sheet

FIXTURE = (Path(__file__).parent / "fixtures" / "certificate_of_origin.txt").read_text(encoding="utf-8")

# What a good LLM returns for the fixture: only values printed on it; signature-box text ignored.
GOOD = {
    "certificateNo": None,
    "formType": None,
    "referenceNo": None,
    "certificateDate": "2026-10-20",
    "exporterName": "KC HA TINH CORPORATION JOINT STOCK COMPANY",
    "exporterAddress": "No.16 Nguyen Phuc Chu, Tan Son Ward, Ho Chi Minh City, Vietnam.",
    "consigneeName": None,
    "consigneeAddress": None,
    "vesselName": "NORTHERN GUARD 642S",
    "portOfLoading": "HAI PHONG PORT IN VIETNAM",
    "portOfDischarge": "BINTULU, MALAYSIA",
    "departureDate": None,
    "countryOfDestination": None,
    "countryOfOrigin": "VIETNAM",
    "lcNo": "TCXM870312",
    "lcDate": "2026-10-13",
    "blNo": "279126491",
    "itemList": [{
        "itemNo": None,
        "marksAndNumbers": None,
        "numberOfPackages": 6480,
        "kindOfPackages": "BAGS",
        "productName": "FUSED MAGNESIUM PHOSPHATE (SANDY FMP)",
        "hsCode": None,
        "originCriterion": None,
        "quantity": None,
        "grossWeight": 324.648,
        "netWeight": 324.0,
        "weightUnit": "MTS",
    }],
    "invoiceNo": None,
    "invoiceDate": None,
    "exporterDeclarationPlace": None,
    "exporterDeclarationDate": None,
    "certifyingAuthorityName": None,
    "certificationPlace": None,
    "certificationDate": None,
    "authorizedSignatoryName": "NGUYEN SY KHANH",
}

EXPECTED_MISSING = ["certificateNo", "countryOfDestination", "itemList[0].hsCode", "certifyingAuthorityName"]


def _run(fake_ocr, fake_llm, payload, pages=None):
    fake_ocr(pages or [FIXTURE])
    spy = fake_llm(payload)
    return extract_document("co.pdf", "co.pdf", SPEC, "plain", None, 60), spy


# (a) schema vs Excel sheet
def test_schema_matches_sheet():
    assert_schema_matches_sheet(CertificateOfOrigin, "CO")


def test_cross_check_field_names():
    names = set(CertificateOfOrigin.model_fields)
    assert {"certificateDate", "countryOfOrigin", "lcNo", "lcDate", "blNo", "vesselName", "portOfLoading",
            "portOfDischarge", "invoiceNo", "invoiceDate", "itemList"} <= names
    assert {"productName", "quantity", "hsCode", "grossWeight", "netWeight", "weightUnit"} <= set(
        CertificateOfOriginItem.model_fields)


# (b) end-to-end on the fixture
def test_fixture_end_to_end(fake_ocr, fake_llm):
    body, spy = _run(fake_ocr, fake_llm, GOOD)
    assert len(spy.calls) == 1 and spy.calls[0]["system_prompt"] == SYSTEM_PROMPT
    assert body["docType"] == "CERTIFICATE_OF_ORIGIN" and body["extraction_method"] == "llm"
    d = body["data"]
    assert d.certificateDate == date(2026, 10, 20)
    assert d.countryOfOrigin == "VIETNAM"
    assert d.exporterName == "KC HA TINH CORPORATION JOINT STOCK COMPANY"
    assert d.lcNo == "TCXM870312" and d.lcDate == date(2026, 10, 13)
    assert d.blNo == "279126491" and d.vesselName == "NORTHERN GUARD 642S"
    assert d.portOfLoading == "HAI PHONG PORT IN VIETNAM" and d.portOfDischarge == "BINTULU, MALAYSIA"
    item = d.itemList[0]
    assert item.grossWeight == 324.648 and item.netWeight == 324.0 and item.weightUnit == "MTS"
    assert item.quantity is None and item.numberOfPackages == 6480 and item.kindOfPackages == "BAGS"
    assert d.certificateNo is None
    assert body["validation"] == {"missingRequired": EXPECTED_MISSING, "warnings": []}


def test_signature_box_date_not_used_review_focus_5(fake_ocr, fake_llm):
    body, _ = _run(fake_ocr, fake_llm, GOOD)
    dumped = body["data"].model_dump(mode="json")
    assert dumped["certificateDate"] == "20/10/2026" and dumped["lcDate"] == "13/10/2026"
    assert "21/10/2026" not in str(dumped)


def test_raw_spellings_are_normalised(fake_ocr, fake_llm):
    raw = dict(GOOD, certificateDate="20 Oct 2026", lcDate="261013",
               itemList=[dict(GOOD["itemList"][0], numberOfPackages="6,480 BAGS", grossWeight="324.648 MTS",
                              netWeight="324.00 MTS")])
    d = _run(fake_ocr, fake_llm, raw)[0]["data"]
    assert d.certificateDate == date(2026, 10, 20) and d.lcDate == date(2026, 10, 13)
    assert d.itemList[0].numberOfPackages == 6480 and d.itemList[0].grossWeight == 324.648
    assert d.itemList[0].netWeight == 324.0


def test_multi_page_is_one_document(fake_ocr, fake_llm):
    body, spy = _run(fake_ocr, fake_llm, GOOD, pages=[FIXTURE, "page two"])
    assert len(spy.calls) == 1 and "--- PAGE 2 ---" in spy.calls[0]["user_content"]
    assert not isinstance(body["data"], list) and body["page_count"] == 2


def test_missing_origin_warning_end_to_end(fake_ocr, fake_llm):
    body, _ = _run(fake_ocr, fake_llm, dict(GOOD, countryOfOrigin=None))
    assert "countryOfOrigin" in body["validation"]["missingRequired"]
    assert body["validation"]["warnings"] == ["MISSING_ORIGIN"]


# (c) validators
def test_missing_origin_validator():
    assert missing_origin(CertificateOfOrigin(countryOfOrigin="VIETNAM")) == []
    assert missing_origin(CertificateOfOrigin()) == ["MISSING_ORIGIN"]
    assert missing_origin(CertificateOfOrigin(countryOfOrigin="  ")) == ["MISSING_ORIGIN"]


# (d) prompt
def test_prompt():
    assert len(SYSTEM_PROMPT) <= 8000
    assert COMMON_RULES in SYSTEM_PROMPT
    for marker in SPEC.title_markers:
        assert marker in SYSTEM_PROMPT
    for phrase in ("Signed Date", "Ngày ký", "letterhead", "IS <COUNTRY>"):
        assert phrase in SYSTEM_PROMPT
    for other in ("BILL OF EXCHANGE", "PACKING LIST", "Incoterms", "tenorDays"):
        assert other not in SYSTEM_PROMPT


def test_spec():
    assert SPEC.doc_type == "CERTIFICATE_OF_ORIGIN" and SPEC.path == "/trade/certificate-of-origin"
    assert SPEC.model is CertificateOfOrigin and not SPEC.per_page and SPEC.extractor is None
    assert SPEC.title_markers == ("CERTIFICATE OF ORIGIN", "FORM E", "FORM D", "FORM AK")
    assert missing_origin in SPEC.validators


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
    fake_llm(GOOD)
    r = client.post(SPEC.path, files={"file": ("co.pdf", b"%PDF-1.4")})
    assert r.status_code == 200
    j = r.json()
    assert j["docType"] == "CERTIFICATE_OF_ORIGIN"
    assert j["data"]["certificateDate"] == "20/10/2026" and j["data"]["itemList"][0]["grossWeight"] == 324.648


# (f) LLM failure
def test_llm_failure_keeps_envelope(fake_ocr, fake_llm):
    body, _ = _run(fake_ocr, fake_llm, None)
    assert body["data"] is None and body["extraction_method"] == "failed"
    assert body["fallback_reason"] == "timeout"
    assert body["validation"] == {"missingRequired": [], "warnings": []}
    assert {"filename", "docType", "duration_sec", "ocr_mode", "page_count", "raw_text", "text_sources",
            "data", "validation", "extraction_method", "fallback_reason", "llm", "timings"} <= set(body)


def test_unparseable_llm_output(fake_ocr, fake_llm):
    body, _ = _run(fake_ocr, fake_llm, "not json")
    assert body["data"] is None and body["fallback_reason"] == "json_parse_failed"
