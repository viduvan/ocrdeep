"""Task 6: /trade/commercial-invoice (sheet INV)."""
from datetime import date
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from src.trade.core.pipeline import extract_document
from src.trade.core.prompting import COMMON_RULES
from src.trade.doctypes.commercial_invoice import SPEC
from src.trade.doctypes.commercial_invoice.prompt import SYSTEM_PROMPT
from src.trade.doctypes.commercial_invoice.schema import CommercialInvoice, CommercialInvoiceItem
from src.trade.doctypes.commercial_invoice.validators import (line_amount_mismatch, total_amount_mismatch,
                                                              total_qty_mismatch)
from trade_helpers import assert_schema_matches_sheet

FIXTURE = (Path(__file__).parent / "fixtures" / "commercial_invoice.txt").read_text(encoding="utf-8")

# What a good LLM returns for the fixture: values copied from the text, missing labels -> null.
GOOD_LLM = {
    "invoiceName": "COMMERCIAL INVOICE",
    "invoiceID": "ABHYJTS-2606-01",
    "invoiceDate": "2026-06-09",
    "sellerName": "HS HYOSUNG QUANG NAM CO., LTD",
    "sellerAddress": "LOT D6, TAM THANG INDUSTRIAL ZONE, THANG TRUONG COMMUNE, DANANG CITY, VIET NAM",
    "buyerName": "HYOSUNG JAPAN CO., LTD OSAKA BRANCH",
    "buyerAddress": "8F, SUN MULLION TOWER, 6-12 MINAMI-HONMACHI 2-CHOME, CHUO-KU, OSAKA, 541-0054, JAPAN",
    "consignee": None,
    "notifyParty": "Toyotsu Ambika Automotive Safety Components India Pvt. Ltd., B-300, INDOSPACE INDUSTRIAL PARK, "
                   "BADLI PVT.LTD, BADLI, JHAJJAR, HARYANA, INDIA",
    "lcNo": None,
    "lcDate": None,
    "lcIssuingBank": None,
    "contractNo": None,
    "contractDate": None,
    "paymentTerms": None,
    "beneficiaryBankName": "Vietinbank – Nhon Trach Branch",
    "beneficiaryBankAccountNo": "111002670768",
    "accountHolder": "HS HYOSUNG QUANG NAM CO., LTD",
    "beneficiaryBankSwift": "ICBVVNVX681",
    "assignmentClause": "This account receivable and all the merchandise it represents has been assigned to Vietnam "
                        "Joint Stock Commercial Bank for Industry and Trade (hereinafter referred as Vietinbank)",
    "incoterms": "EXW",
    "incotermsPlace": "HS HYOSUNG QUANG NAM",
    "countryOfOrigin": "VIETNAM",
    "portOfLoading": "DA NANG, VIET NAM",
    "portOfDischarge": None,
    "finalDestination": "GURUGRAM - GARHI HARSARU ICD",
    "vesselName": "ARAYA BHUM",
    "voyageNo": "02624W",
    "sailingOnOrAbout": "2026-06-16",
    "blNo": None,
    "shippingMarks": "ORIGIN VIETNAM",
    "numberOfPackages": None,
    "itemList": [
        {"lineNo": None, "productName": "Coated fabric Nylon 470 Dtex 195x 195 SR25- 60412", "hsCode": None,
         "quantity": "30,037.50", "unit": "M", "unitPrice": "USD4.29", "amount": "USD128,860.88"},
        {"lineNo": None, "productName": "Coated fabric Nylon 470 Dtex 195x 195 DBP- 604121", "hsCode": None,
         "quantity": 7478.0, "unit": "M", "unitPrice": 4.29, "amount": 32080.62},
    ],
    "totalQuantity": "37,515.50",
    "totalAmount": "USD160,941.50",
    "currency": "USD",
    "invoiceTotalInWord": None,
    "remarks": "The last date of the month of 75 days after B/L date",
    "authorizedSignatory": "YOO KWON YUN",
}


def _run():
    return extract_document("ci.pdf", "ci.pdf", SPEC, "plain", None, 60)


# (a) schema vs sheet
def test_schema_matches_sheet():
    assert_schema_matches_sheet(CommercialInvoice, "INV")


def test_reuses_invoice_field_names():
    for name in ("invoiceID", "invoiceDate", "sellerName", "sellerAddress", "buyerName", "buyerAddress",
                 "currency", "totalAmount", "invoiceTotalInWord", "itemList", "lcNo", "lcDate", "blNo",
                 "portOfLoading", "portOfDischarge", "vesselName", "voyageNo"):
        assert name in CommercialInvoice.model_fields, name
    for name in ("productName", "unit", "quantity", "unitPrice", "amount", "hsCode"):
        assert name in CommercialInvoiceItem.model_fields, name


def test_line_no_is_number_like_sheet():
    # Sheet INV "Line No." is Number (same as PL); "1" -> 1.0
    assert CommercialInvoiceItem(lineNo="1").lineNo == 1.0


def test_spec_flags():
    assert SPEC.doc_type == "COMMERCIAL_INVOICE" and SPEC.path == "/trade/commercial-invoice"
    assert SPEC.per_page and SPEC.with_header_zoom and SPEC.extractor is not None
    assert SPEC.title_markers == ("COMMERCIAL INVOICE", "PROFORMA INVOICE")


# (b) end-to-end with the fixture
def test_fixture_end_to_end(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    spy = fake_llm(GOOD_LLM)
    body = _run()
    assert len(spy.calls) == 1 and spy.calls[0]["system_prompt"] == SYSTEM_PROMPT
    assert body["docType"] == "COMMERCIAL_INVOICE" and body["extraction_method"] == "llm"
    d = body["data"]
    assert d.invoiceID == "ABHYJTS-2606-01"
    assert d.invoiceDate == date(2026, 6, 9)
    assert d.incoterms == "EXW" and d.incotermsPlace == "HS HYOSUNG QUANG NAM"
    assert d.currency == "USD"
    assert d.totalAmount == 160941.5
    assert d.totalQuantity == 37515.5
    assert len(d.itemList) == 2
    assert d.itemList[0].amount == 128860.88
    assert d.itemList[0].quantity == 30037.5 and d.itemList[0].unitPrice == 4.29 and d.itemList[0].unit == "M"
    assert d.vesselName == "ARAYA BHUM" and d.voyageNo == "02624W"
    assert d.sailingOnOrAbout == date(2026, 6, 16)
    assert d.beneficiaryBankSwift == "ICBVVNVX681"
    assert d.beneficiaryBankAccountNo == "111002670768"
    assert d.portOfDischarge is None
    assert body["validation"]["missingRequired"] == [
        "lcNo", "portOfDischarge", "itemList[0].lineNo", "itemList[1].lineNo"]
    assert body["validation"]["warnings"] == []


def test_dates_serialize_like_invoice(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm(GOOD_LLM)
    dumped = _run()["data"].model_dump(mode="json")
    assert dumped["invoiceDate"] == "09/06/2026" and dumped["sailingOnOrAbout"] == "16/06/2026"


def test_multi_page_returns_one_invoice_per_page(fake_ocr, fake_llm):
    fake_ocr([FIXTURE, FIXTURE])
    spy = fake_llm(GOOD_LLM)
    body = _run()
    assert len(spy.calls) == 2
    assert isinstance(body["data"], list) and len(body["data"]) == 2
    assert len(body["validation"]) == 2 and len(body["extraction_metadata"]) == 2


def test_zoom_text_reaches_llm(fake_ocr, fake_llm):
    fake_ocr([FIXTURE], zoom={0: "ZOOMED HEADER"})
    spy = fake_llm(GOOD_LLM)
    _run()
    assert "ZOOMED HEADER" in spy.calls[0]["user_content"]


# (f) LLM failure -> regex fallback, same envelope
def test_llm_failure_uses_regex_fallback(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm(None)
    body = _run()
    assert body["extraction_method"] == "regex_fallback"
    assert body["fallback_reason"] == "timeout"
    assert isinstance(body["data"], CommercialInvoice)
    assert body["data"].currency == "USD"
    assert {"filename", "docType", "duration_sec", "ocr_mode", "page_count", "raw_text", "text_sources",
            "data", "validation", "extraction_method", "fallback_reason", "llm", "timings"} <= set(body)
    assert set(body["validation"]) == {"missingRequired", "warnings"}


def test_regex_fallback_failure_gives_null_data(fake_ocr, fake_llm, monkeypatch):
    from src.trade.doctypes.commercial_invoice import extractor

    def boom(*_):
        raise RuntimeError("parser crashed")

    monkeypatch.setattr(extractor, "regex_extract", boom)
    fake_ocr([FIXTURE])
    fake_llm(None)
    body = _run()
    assert body["data"] is None and body["extraction_method"] == "failed"
    assert body["fallback_reason"] == "timeout"


def test_pydantic_invalid_falls_back(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm({**GOOD_LLM, "itemList": "not a list"})
    body = _run()
    assert body["extraction_method"] == "regex_fallback" and body["fallback_reason"] == "pydantic_invalid"


# (c) validators
def _ci(items, **kw):
    return CommercialInvoice(itemList=[CommercialInvoiceItem(**i) for i in items], **kw)


def test_line_amount_mismatch():
    assert line_amount_mismatch(_ci([{"quantity": 30037.5, "unitPrice": 4.29, "amount": 128860.88}])) == []
    assert line_amount_mismatch(_ci([{"quantity": 10, "unitPrice": 4.29, "amount": 50}])) == ["LINE_AMOUNT_MISMATCH"]
    assert line_amount_mismatch(_ci([{"quantity": None, "unitPrice": 4.29, "amount": 50}])) == []
    assert line_amount_mismatch(_ci([])) == []


def test_line_amount_tolerance_is_relative_for_large_amounts():
    # 0.1% of 1,000,000 = 1,000
    assert line_amount_mismatch(_ci([{"quantity": 1, "unitPrice": 1000500, "amount": 1000000}])) == []
    assert line_amount_mismatch(_ci([{"quantity": 1, "unitPrice": 1002000, "amount": 1000000}])) == [
        "LINE_AMOUNT_MISMATCH"]


def test_total_amount_mismatch():
    rows = [{"amount": 128860.88}, {"amount": 32080.62}]
    assert total_amount_mismatch(_ci(rows, totalAmount=160941.5)) == []
    assert total_amount_mismatch(_ci(rows, totalAmount=170000)) == ["TOTAL_AMOUNT_MISMATCH"]
    assert total_amount_mismatch(_ci(rows, totalAmount=None)) == []
    assert total_amount_mismatch(_ci([{"amount": 1.0}, {"amount": None}], totalAmount=5)) == []
    assert total_amount_mismatch(_ci([], totalAmount=5)) == []


def test_total_qty_mismatch():
    rows = [{"quantity": 30037.5}, {"quantity": 7478.0}]
    assert total_qty_mismatch(_ci(rows, totalQuantity=37515.5)) == []
    assert total_qty_mismatch(_ci(rows, totalQuantity=37000)) == ["TOTAL_QTY_MISMATCH"]
    assert total_qty_mismatch(_ci(rows, totalQuantity=None)) == []
    assert total_qty_mismatch(_ci([{"quantity": None}], totalQuantity=3)) == []


def test_validators_report_through_pipeline(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm({**GOOD_LLM, "totalAmount": 170000, "totalQuantity": 1})
    warnings = _run()["validation"]["warnings"]
    assert warnings == ["TOTAL_AMOUNT_MISMATCH", "TOTAL_QTY_MISMATCH"]


# (d) prompt
def test_prompt():
    assert len(SYSTEM_PROMPT) <= 8000
    assert COMMON_RULES in SYSTEM_PROMPT
    for marker in SPEC.title_markers:
        assert marker in SYSTEM_PROMPT
    for token in ("MM/DD/YYYY", "Sailing on about", "L/C", "EXW", "DDP", "ARAYA BHUM", "02624W", "assigned to"):
        assert token in SYSTEM_PROMPT, token


def test_prompt_has_no_vat_rules():
    for token in ("Mã số thuế", "Ký hiệu", "GTGT", "Mã CQT", "taxPercent", "preTaxPrice"):
        assert token not in SYSTEM_PROMPT, token


# (e) route
@pytest.fixture
def client(monkeypatch, tmp_path):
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
    fake_llm(GOOD_LLM)
    r = client.post(SPEC.path, files={"file": ("ci.png", b"\x89PNG")})
    assert r.status_code == 200
    body = r.json()
    assert body["docType"] == "COMMERCIAL_INVOICE"
    assert body["data"]["invoiceDate"] == "09/06/2026" and body["data"]["totalAmount"] == 160941.5
