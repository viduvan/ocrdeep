from datetime import date
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from src.trade.core.pipeline import extract_document
from src.trade.core.prompting import COMMON_RULES
from src.trade.doctypes.beneficiary_certificate import SPEC
from src.trade.doctypes.beneficiary_certificate.prompt import SYSTEM_PROMPT
from src.trade.doctypes.beneficiary_certificate.schema import BeneficiaryCertificate
from trade_helpers import assert_schema_matches_sheet

FIXTURE = (Path(__file__).parent / "fixtures" / "beneficiary_certificate.txt").read_text(encoding="utf-8")

STATEMENT = ("WE –VIET DELTA COMPANY -CERTIFY THAT A FULL SET ON NON-NEGOTIABLE DOCS TO BE SENT TO YOKO FOOD "
             "AND AGRO LTD.101/1 K,P GHOSH STREET, ARMANITOLA, DHAKA, BANGLADESH BY EMAIL (ID: YOKOFOOD AT "
             "YAHOO.COM) WITHIN 7 DAYS OF SHIPMENT.")

GOOD_LLM = {
    "beneficiaryName": "VIET DELTA COMPANY",
    "beneficiaryAddress": "20/5 DINH BO LINH ST., WARD 24, BINH THANH, HOCHIMINH CITY, VIETNAM",
    "documentTitle": "BENEFICIARY'S CERTIFICATE",
    "certificateNo": "D-28/04/2012",
    "certificateDate": "2012-04-28",
    "placeOfIssue": "Ho Chi Minh City",
    "addresseeName": "YOKO FOOD AND AGRO LTD.",
    "addresseeAddress": "101/1, K.P GHOSH STREET, ARMANITOLA, DHAKA, BANGLADESH",
    "lcNo": "175112010110",
    "lcDate": "2012-03-27",
    "invoiceNo": None,
    "certifiedStatement": STATEMENT,
    "netWeight": "2,000",
    "grossWeight": 2040,
    "weightUnit": "KGS",
    "hsCode": "2106.90.90",
    "itemList": [
        {"label": "LCA FORM NO.", "value": "MBL-57014"},
        {"label": "IRC NO.", "value": "B-0187358"},
        {"label": "TIN NO.", "value": "435-200-0571"},
        {"label": "VAT RGT NO.", "value": "9081123147"},
    ],
    "authorizedSignatory": None,
}


def _run(fake_ocr, fake_llm, payload):
    fake_ocr([FIXTURE])
    spy = fake_llm(payload)
    return extract_document("ben.pdf", "ben.pdf", SPEC, "plain", None, 60), spy


# (a) schema vs Excel sheet
def test_schema_matches_sheet():
    assert_schema_matches_sheet(BeneficiaryCertificate, "BEN")


def test_spec_shape():
    assert SPEC.doc_type == "BENEFICIARY_CERTIFICATE"
    assert SPEC.path == "/trade/beneficiary-certificate"
    assert SPEC.model is BeneficiaryCertificate
    assert not SPEC.per_page and SPEC.extractor is None and SPEC.validators == ()


# (b) end-to-end on the fixture
def test_end_to_end_fixture(fake_ocr, fake_llm):
    body, spy = _run(fake_ocr, fake_llm, GOOD_LLM)
    assert len(spy.calls) == 1 and spy.calls[0]["system_prompt"] == SYSTEM_PROMPT
    assert body["docType"] == "BENEFICIARY_CERTIFICATE" and body["extraction_method"] == "llm"
    d = body["data"]
    assert d.certificateNo == "D-28/04/2012"
    assert d.certificateDate == date(2012, 4, 28)
    assert d.placeOfIssue == "Ho Chi Minh City"
    assert d.lcNo == "175112010110"
    assert d.lcDate == date(2012, 3, 27)
    assert d.netWeight == 2000.0
    assert d.grossWeight == 2040.0
    assert d.weightUnit == "KGS"
    assert d.hsCode == "2106.90.90"
    assert len(d.itemList) == 4
    assert [(i.label, i.value) for i in d.itemList][0] == ("LCA FORM NO.", "MBL-57014")
    assert d.certifiedStatement.startswith("WE –VIET DELTA COMPANY -CERTIFY")
    assert d.invoiceNo is None
    assert body["validation"] == {"missingRequired": [], "warnings": []}
    dumped = d.model_dump()
    assert dumped["certificateDate"] == "28/04/2012" and dumped["lcDate"] == "27/03/2012"


def test_required_fields_reported_when_null(fake_ocr, fake_llm):
    payload = dict(GOOD_LLM, certificateDate=None, certifiedStatement="", beneficiaryName=None)
    body, _ = _run(fake_ocr, fake_llm, payload)
    assert body["validation"]["missingRequired"] == ["beneficiaryName", "certificateDate", "certifiedStatement"]
    assert body["validation"]["warnings"] == []


# (c) no validators for this document type: nothing to test beyond SPEC.validators == ()

# (d) prompt
def test_system_prompt():
    assert len(SYSTEM_PROMPT) <= 8000
    assert COMMON_RULES in SYSTEM_PROMPT
    for marker in SPEC.title_markers:
        assert marker in SYSTEM_PROMPT
    for key in ('"itemList"', '"label"', '"value"', '"certifiedStatement"', '"placeOfIssue"'):
        assert key in SYSTEM_PROMPT
    # no rules from other document types
    for foreign in ("Incoterm", "Container", "tenorDays", "countryOfOrigin", "MM/DD"):
        assert foreign not in SYSTEM_PROMPT


# (e) route
def test_route_requires_file(monkeypatch, tmp_path, fake_ocr, fake_llm):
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
    r = client.post(SPEC.path, files={"file": ("ben.png", b"\x89PNG")})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["certificateDate"] == "28/04/2012" and len(data["itemList"]) == 4


# (f) LLM failure keeps the envelope
def test_llm_failure_envelope(fake_ocr, fake_llm):
    body, _ = _run(fake_ocr, fake_llm, None)
    assert body["data"] is None and body["extraction_method"] == "failed"
    assert body["fallback_reason"] == "timeout"
    assert body["validation"] == {"missingRequired": [], "warnings": []}
    assert {"filename", "docType", "duration_sec", "ocr_mode", "page_count", "raw_text", "text_sources",
            "data", "validation", "extraction_method", "fallback_reason", "llm", "timings"} <= set(body)
