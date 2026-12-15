from datetime import date
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from src.trade.core.pipeline import extract_document
from src.trade.core.prompting import COMMON_RULES
from src.trade.doctypes.bill_of_exchange import SPEC
from src.trade.doctypes.bill_of_exchange.prompt import SYSTEM_PROMPT
from src.trade.doctypes.bill_of_exchange.schema import BillOfExchange
from src.trade.doctypes.bill_of_exchange.validators import amount_words_mismatch, parse_amount_words
from trade_helpers import assert_schema_matches_sheet

FIXTURE = (Path(__file__).parent / "fixtures" / "bill_of_exchange.txt").read_text(encoding="utf-8")

# What a good LLM returns for the fixture: "No:" and "Place:" are printed but blank.
LLM_JSON = {
    "draftNo": None,
    "placeOfIssue": None,
    "draftDate": "2026-02-10",
    "currency": "USD",
    "amountInFigures": 2.00,
    "amountInWords": "US DOLLARS TWO ONLY",
    "tenor": "At 90 DAYS FROM DATE OF BILL OF LADING",
    "tenorDays": 90,
    "tenorBase": "DATE OF BILL OF LADING",
    "draftSet": "FIRST",
    "payee": "JOINT STOCK COMMERCIAL BANK FOR INVESTMENT AND DEVELOPMENT OF VIETNAM, SO GIAO DICH 1 BRANCH",
    "lcNo": "0006NMLC0051226",
    "lcDate": "2025-08-14",
    "issuingBank": "ICICI BANK LIMITED",
    "issuingBankSwift": "ICICINBBCTS",
    "issuingBankAddress": "GLOBAL TRADE SERVICES UNIT-MUMBAI, EMPIRE HOUSE, MUMBAI INDIA",
    "invoiceNo": None,
    "invoiceDate": None,
    "draweeName": "ICICI BANK LIMITED",
    "draweeAddress": "RASOI COURT, KOLKATA (CALCUTTA), INDIA",
    "draweeSwift": "ICICINBB006",
    "drawerName": "EUROPEAN PLASTIC JOINT",
    "drawerAddress": None,
    "authorizedSignatory": None,
}


# (a) schema vs Excel sheet
def test_schema_matches_sheet():
    assert_schema_matches_sheet(BillOfExchange, "BOE")


def test_cross_check_field_names():
    fields = set(BillOfExchange.model_fields)
    assert {"invoiceNo", "invoiceDate", "lcNo", "lcDate", "currency", "placeOfIssue"} <= fields
    assert "itemList" not in fields  # BOE has no repeated rows


# (b) end-to-end with the fixture
def test_extract_fixture(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    spy = fake_llm(LLM_JSON)
    body = extract_document("boe.pdf", "boe.pdf", SPEC, "plain", None, 60)
    d = body["data"]
    assert body["docType"] == "BILL_OF_EXCHANGE" and body["extraction_method"] == "llm"
    assert spy.calls[0]["system_prompt"] == SYSTEM_PROMPT
    assert d.draftNo is None and d.placeOfIssue is None
    assert d.draftDate == date(2026, 2, 10)
    assert d.amountInFigures == 2.0 and d.currency == "USD"
    assert d.tenorDays == 90
    assert d.draftSet == "FIRST"
    assert d.lcNo == "0006NMLC0051226" and d.lcDate == date(2025, 8, 14)
    assert d.issuingBankSwift == "ICICINBBCTS"
    assert d.draweeSwift == "ICICINBB006"
    assert d.drawerName == "EUROPEAN PLASTIC JOINT"
    assert body["validation"] == {"missingRequired": ["draftNo", "placeOfIssue"], "warnings": []}
    out = d.model_dump()
    assert out["draftDate"] == "10/02/2026" and out["lcDate"] == "14/08/2025"


def test_amount_words_mismatch_reported(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm({**LLM_JSON, "amountInFigures": "USD 3.00"})
    body = extract_document("boe.pdf", "boe.pdf", SPEC, "plain", None, 60)
    assert body["data"].amountInFigures == 3.0
    assert body["validation"]["warnings"] == ["AMOUNT_WORDS_MISMATCH"]


# (c) validator
def _boe(words, figures):
    return BillOfExchange(amountInWords=words, amountInFigures=figures)


@pytest.mark.parametrize("words,figures,expected", [
    ("US DOLLARS TWO ONLY", 2.0, []),
    ("US DOLLARS TWO ONLY", 3.0, ["AMOUNT_WORDS_MISMATCH"]),
    ("ONE HUNDRED TWENTY THREE THOUSAND AND CENTS FIFTY", 123000.5, []),
    ("ONE HUNDRED TWENTY THREE THOUSAND AND CENTS FIFTY", 123000.0, ["AMOUNT_WORDS_MISMATCH"]),
    (None, 2.0, []),
    ("US DOLLARS TWO ONLY", None, []),
    (None, None, []),
    ("SEE ATTACHED", 2.0, []),  # unreadable words: nothing to compare
])
def test_amount_words_mismatch(words, figures, expected):
    assert amount_words_mismatch(_boe(words, figures)) == expected


@pytest.mark.parametrize("words,value", [
    ("US DOLLARS TWO ONLY", 2.0),
    ("SAY USD ONE MILLION TWO HUNDRED FIFTY THOUSAND THREE HUNDRED AND FOUR ONLY", 1250304.0),
    ("TWENTY-ONE THOUSAND NINE HUNDRED NINETY-NINE", 21999.0),
    ("ONE HUNDRED TWENTY THREE THOUSAND AND CENTS FIFTY", 123000.5),
    ("US DOLLARS ONE HUNDRED AND FIVE AND 50/100 ONLY", 105.5),
    ("US DOLLARS TEN AND CENTS 05/100 ONLY", 10.05),
    ("TWO DOLLARS AND FIFTY CENTS", 2.5),
    ("FIVE HUNDRED MILLION", 500000000.0),
    ("US DOLLARS", None),
    ("", None),
])
def test_parse_amount_words(words, value):
    assert parse_amount_words(words) == value


# (d) prompt
def test_prompt():
    assert len(SYSTEM_PROMPT) <= 8000
    assert COMMON_RULES in SYSTEM_PROMPT
    for marker in SPEC.title_markers:
        assert marker in SYSTEM_PROMPT
    for name in BillOfExchange.model_fields:
        assert f'"{name}"' in SYSTEM_PROMPT
    assert "AT SIGHT" in SYSTEM_PROMPT and "Issued by" in SYSTEM_PROMPT


def test_spec():
    assert SPEC.doc_type == "BILL_OF_EXCHANGE" and SPEC.path == "/trade/bill-of-exchange"
    assert SPEC.model is BillOfExchange and SPEC.title_markers == ("BILL OF EXCHANGE", "HỐI PHIẾU")
    assert not SPEC.per_page and SPEC.extractor is None
    assert amount_words_mismatch in SPEC.validators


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
    assert client.post(SPEC.path, files={"file": ("a.txt", b"x")}).status_code == 400
    fake_ocr([FIXTURE])
    fake_llm(LLM_JSON)
    r = client.post(SPEC.path, files={"file": ("boe.png", b"\x89PNG")})
    assert r.status_code == 200
    j = r.json()
    assert j["docType"] == "BILL_OF_EXCHANGE"
    assert j["data"]["draftDate"] == "10/02/2026" and j["data"]["draftNo"] is None
    assert j["validation"]["missingRequired"] == ["draftNo", "placeOfIssue"]


# (f) LLM failure
def test_llm_failure_envelope(fake_ocr, fake_llm):
    fake_ocr([FIXTURE])
    fake_llm(None)
    body = extract_document("boe.pdf", "boe.pdf", SPEC, "plain", None, 60)
    assert body["data"] is None and body["extraction_method"] == "failed"
    assert body["fallback_reason"] == "timeout"
    assert body["validation"] == {"missingRequired": [], "warnings": []}
    assert {"filename", "docType", "duration_sec", "ocr_mode", "page_count", "raw_text", "text_sources",
            "data", "validation", "extraction_method", "fallback_reason", "llm", "timings"} <= set(body)
