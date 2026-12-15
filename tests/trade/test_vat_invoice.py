"""VAT invoice (/trade/vat-invoice): existing Invoice schema, VAT-only prompt, VN number format."""
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from src.extractors.llm_extractor import SYSTEM_PROMPT
from src.schemas.invoice import Invoice
from src.trade.core.pipeline import extract_document
from src.trade.doctypes.vat_invoice import SPEC
from src.trade.doctypes.vat_invoice.extractor import parse_vn_amount
from src.trade.doctypes.vat_invoice.prompt import VAT_SYSTEM_PROMPT
from src.trade.doctypes.vat_invoice.validators import tax_code_format, vat_total_mismatch
from trade_helpers import assert_schema_matches_sheet

FIXTURE = (Path(__file__).parent / "fixtures" / "vat_invoice.txt").read_text(encoding="utf-8")

# What a correct LLM returns for the fixture (values copied from vat_invoice.txt).
GOOD = {
    "invoiceID": "00001104",
    "invoiceName": "HÓA ĐƠN GIÁ TRỊ GIA TĂNG",
    "currency": "VND",
    "invoiceDate": "2026-02-27",
    "invoiceFormNo": "1",
    "invoiceSerial": "C26MBK",
    "paymentMethod": "Tiền mặt / Chuyển khoản",
    "sellerName": "CÔNG TY CỔ PHẦN GIẢI PHÁP MẠNG BẠCH KIM",
    "sellerTaxCode": "0104850587",
    "sellerEmail": None,
    "sellerAddress": "BT2-VT18, Khu nhà ở Xa La, Phường Hà Đông, Thành phố Hà Nội, Việt Nam",
    "sellerPhoneNumber": "02473069169",
    "sellerBank": "Ngân hàng Thương mại Cổ phần Quân Đội - Chi nhánh Thái Thịnh",
    "sellerBankAccountNumber": "838899966666",
    "buyerName": "Phạm Văn Việt",
    "buyerTaxCode": None,
    "buyerEmail": None,
    "buyerAddress": "Thôn Mão Xuyên, Xã Nguyễn Trãi, Tỉnh Hưng Yên, Việt Nam",
    "buyerPhoneNumber": None,
    "buyerBank": None,
    "buyerBankAccountNumber": None,
    "preTaxPrice": 69000,
    "discountTotal": None,
    "taxPercent": "10%",
    "taxAmount": 6900,
    "totalAmount": 75900,
    "invoiceTotalInWord": "Bảy mươi lăm nghìn chín trăm đồng chẵn",
    "itemList": [{
        "productCode": None,
        "productName": "Dịch vụ lưu trữ dữ liệu máy chủ ảo 1 Tháng",
        "unit": "Gói",
        "unitPrice": 69000,
        "quantity": 1,
        "amount": 69000,
        "discountPercent": None,
        "discountAmount": None,
        "payment": 75900,
    }],
}


def _run(fake_ocr, fake_llm, payload, pages=None):
    fake_ocr(pages or [FIXTURE])
    spy = fake_llm(payload)
    return extract_document("vat.pdf", "vat.pdf", SPEC, "plain", None, 60), spy


# (a) schema vs sheet INV_VAT
def test_schema_matches_sheet():
    assert SPEC.model is Invoice
    assert_schema_matches_sheet(Invoice, "INV_VAT", by_path=True, required_paths=SPEC.required_paths)


def test_spec_shape():
    assert SPEC.doc_type == "VAT_INVOICE" and SPEC.path == "/trade/vat-invoice"
    assert SPEC.per_page and SPEC.with_header_zoom and SPEC.extractor is not None
    assert SPEC.system_prompt == VAT_SYSTEM_PROMPT


# (b) end-to-end on the fixture
def test_fixture_end_to_end(fake_ocr, fake_llm):
    body, spy = _run(fake_ocr, fake_llm, GOOD)
    assert spy.calls[0]["system_prompt"] == VAT_SYSTEM_PROMPT
    assert body["docType"] == "VAT_INVOICE" and body["extraction_method"] == "llm"
    inv = body["data"]
    assert isinstance(inv, Invoice)
    assert inv.invoiceID == "00001104"
    assert inv.invoiceFormNo == "1"
    assert inv.invoiceSerial == "C26MBK"
    assert inv.model_dump(mode="json")["invoiceDate"] == "27/02/2026"
    assert inv.sellerTaxCode == "0104850587"
    assert inv.preTaxPrice == 69000
    assert inv.taxAmount == 6900
    assert inv.totalAmount == 75900
    assert inv.taxPercent == "10%"
    assert inv.itemList[0].payment == 75900
    assert inv.itemList[0].amount == 69000
    assert body["validation"] == {"missingRequired": [], "warnings": []}


def test_vn_number_strings_are_parsed(fake_ocr, fake_llm):
    """Review Focus 3: '69.000' on a VAT invoice is 69000, not 69.0."""
    payload = {**GOOD, "preTaxPrice": "69.000", "taxAmount": "6.900", "totalAmount": "75.900",
               "itemList": [{**GOOD["itemList"][0], "unitPrice": "69.000", "amount": "69.000",
                             "payment": "75.900"}]}
    body, _ = _run(fake_ocr, fake_llm, payload)
    inv = body["data"]
    assert body["extraction_method"] == "llm"
    assert (inv.preTaxPrice, inv.taxAmount, inv.totalAmount) == (69000, 6900, 75900)
    assert (inv.itemList[0].unitPrice, inv.itemList[0].amount, inv.itemList[0].payment) == (69000, 69000, 75900)
    assert body["validation"]["warnings"] == []


def test_missing_required_reported(fake_ocr, fake_llm):
    payload = {**GOOD, "invoiceSerial": None, "currency": None,
               "itemList": [{**GOOD["itemList"][0], "amount": None}]}
    body, _ = _run(fake_ocr, fake_llm, payload)
    assert body["validation"]["missingRequired"] == ["currency", "invoiceSerial", "itemList[0].amount"]


def test_multi_page_is_per_page(fake_ocr, fake_llm):
    body, spy = _run(fake_ocr, fake_llm, GOOD, pages=[FIXTURE, FIXTURE])
    assert len(spy.calls) == 2
    assert isinstance(body["data"], list) and len(body["data"]) == 2
    assert len(body["validation"]) == 2 and len(body["extraction_metadata"]) == 2


# (c) validators
def test_vat_total_mismatch():
    assert vat_total_mismatch(Invoice(preTaxPrice=69000, taxAmount=6900, totalAmount=75900)) == []
    assert vat_total_mismatch(Invoice(preTaxPrice=69000, taxAmount=6900, totalAmount=75901)) == []
    assert vat_total_mismatch(Invoice(preTaxPrice=69000, taxAmount=6900, totalAmount=76900)) == ["VAT_TOTAL_MISMATCH"]
    assert vat_total_mismatch(Invoice(preTaxPrice=69000, taxAmount=None, totalAmount=76900)) == []
    assert vat_total_mismatch(Invoice()) == []


@pytest.mark.parametrize("code,expected", [
    ("0104850587", []),
    ("0300942001-021", []),
    ("0300942001021", []),
    (None, []),
    ("010485058", ["TAX_CODE_FORMAT"]),
    ("0104850587-21", ["TAX_CODE_FORMAT"]),
    ("ABC1234567", ["TAX_CODE_FORMAT"]),
])
def test_tax_code_format(code, expected):
    assert tax_code_format(Invoice(sellerTaxCode=code)) == expected


def test_validators_warn_in_response(fake_ocr, fake_llm):
    body, _ = _run(fake_ocr, fake_llm, {**GOOD, "totalAmount": 80000, "sellerTaxCode": "01048505"})
    assert body["validation"]["warnings"] == ["VAT_TOTAL_MISMATCH", "TAX_CODE_FORMAT"]


@pytest.mark.parametrize("value,expected", [
    ("69.000", 69000.0), ("4.463.014", 4463014.0), ("10.185,19", 10185.19), ("30,00", 30.0),
    ("75.900 ₫", 75900.0), (69000, 69000.0), (1.5, 1.5), (None, None), ("", None), ("KCT", None),
])
def test_parse_vn_amount(value, expected):
    assert parse_vn_amount(value) == expected


# (d) prompt
def test_prompt_is_vat_only():
    from src.trade.core.prompting import common_rules

    p = VAT_SYSTEM_PROMPT
    assert len(p) < len(SYSTEM_PROMPT)
    assert common_rules("vn") in p and len(p) <= 8000
    for marker in SPEC.title_markers:
        assert marker.lower() in p.lower()
    for kept in ("4.463.014", "1C25TAA", "Ngày X tháng Y năm Z", "Ký ngày", "Mã CQT", "Ngân hàng MSB",
                 "Đơn vị cung cấp hóa đơn điện tử", '"itemList"', '"payment"'):
        assert kept in p
    for dropped in ("MM/DD", "Sailing", "L/C", "Shipper", "Consignee", "Applicant", "Beneficiary",
                    "USD", "EUR", "COMMERCIAL INVOICE", "Proforma"):
        assert dropped not in p, dropped
    assert p.rstrip().endswith("No markdown, no code fences, no explanation.")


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
    fake_llm(GOOD)
    r = client.post(SPEC.path, files={"file": ("vat.png", b"\x89PNG")})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["invoiceID"] == "00001104" and data["invoiceDate"] == "27/02/2026"


# (f) LLM failure -> regex fallback, envelope intact
def test_llm_failure_uses_regex_fallback(fake_ocr, fake_llm):
    body, _ = _run(fake_ocr, fake_llm, None)
    assert body["extraction_method"] == "regex_fallback"
    assert body["fallback_reason"] == "timeout"
    assert isinstance(body["data"], Invoice)
    assert {"filename", "docType", "duration_sec", "ocr_mode", "page_count", "raw_text", "text_sources",
            "data", "validation", "extraction_method", "fallback_reason", "llm", "timings"} <= set(body)
    assert set(body["validation"]) == {"missingRequired", "warnings"}
