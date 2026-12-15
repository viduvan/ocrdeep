from typing import List

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from src.trade.core import pipeline
from src.trade.core.fields import tf
from src.trade.core.pipeline import doc_type_warning, extract_document
from src.trade.core.spec import DocSpec
from src.trade.core.types import TradeNumber, TradeText


class _Item(BaseModel):
    productName: TradeText = tf("Description of goods", required=True)
    quantity: TradeNumber = tf("Quantity")


class _Demo(BaseModel):
    docNo: TradeText = tf("Doc No.", required=True)
    itemList: List[_Item] = Field(default_factory=list)


def _no_items(obj: _Demo) -> List[str]:
    return [] if obj.itemList else ["NO_ITEMS"]


@pytest.fixture
def spec():
    return DocSpec(doc_type="DEMO", path="/trade/demo", summary="Demo", model=_Demo,
                   system_prompt="SYS", title_markers=("DEMO DOC",), validators=(_no_items,))


@pytest.fixture
def other_spec(monkeypatch):
    other = DocSpec(doc_type="BILL_OF_LADING", path="/trade/x", summary="x", model=_Demo,
                    system_prompt="SYS", title_markers=("BILL OF LADING",))
    monkeypatch.setitem(pipeline.REGISTRY, "BILL_OF_LADING", other)
    return other


def test_envelope_shape(spec, fake_ocr, fake_llm):
    fake_ocr(["DEMO DOC\nNo: A1"])
    fake_llm({"docNo": "A1", "itemList": [{"productName": "X", "quantity": "2"}]})
    body = extract_document("x.pdf", "x.pdf", spec, "plain", None, 60)
    assert body["docType"] == "DEMO" and body["extraction_method"] == "llm"
    assert {"filename", "docType", "duration_sec", "timings", "raw_text", "text_sources", "data",
            "validation", "llm", "ocr_mode"} <= set(body)
    assert body["data"].itemList[0].quantity == 2.0
    assert body["validation"] == {"missingRequired": [], "warnings": []}


def test_llm_failure_returns_null_data(spec, fake_ocr, fake_llm):
    fake_ocr(["DEMO DOC"])
    fake_llm(None)
    body = extract_document("x.pdf", "x.pdf", spec, "plain", None, 60)
    assert body["data"] is None and body["extraction_method"] == "failed"
    assert body["fallback_reason"] == "timeout"


def test_unparseable_json_is_failure(spec, fake_ocr, fake_llm):
    fake_ocr(["DEMO DOC"])
    fake_llm("sorry, no json here")
    body = extract_document("x.pdf", "x.pdf", spec, "plain", None, 60)
    assert body["data"] is None and body["fallback_reason"] == "json_parse_failed"


def test_missing_required_and_validator_warnings(spec, fake_ocr, fake_llm):
    fake_ocr(["DEMO DOC"])
    fake_llm({"docNo": None, "itemList": []})
    body = extract_document("x.pdf", "x.pdf", spec, "plain", None, 60)
    assert body["validation"] == {"missingRequired": ["docNo"], "warnings": ["NO_ITEMS"]}


def test_doc_type_mismatch_warning(spec, other_spec):
    assert doc_type_warning("SHENZHEN JW\nBILL OF LADING\nB/L No.", spec).startswith(
        "DOC_TYPE_MISMATCH: expected DEMO, title looks like BILL_OF_LADING")
    assert doc_type_warning("DEMO DOC\nref BILL OF LADING 123", spec) is None
    assert doc_type_warning("plain text", spec) is None


def test_mismatch_warning_does_not_block_extraction(spec, other_spec, fake_ocr, fake_llm):
    fake_ocr(["BILL OF LADING\nB/L No. X"])
    fake_llm({"docNo": "X", "itemList": [{"productName": "Y"}]})
    body = extract_document("x.pdf", "x.pdf", spec, "plain", None, 60)
    assert body["data"].docNo == "X"
    assert body["validation"]["warnings"][-1].startswith("DOC_TYPE_MISMATCH")


def test_multi_page_joined_into_one_llm_call(spec, fake_ocr, fake_llm):
    fake_ocr(["DEMO DOC p1", "p2 text"])
    spy = fake_llm({"docNo": "A", "itemList": [{"productName": "X"}]})
    body = extract_document("x.pdf", "x.pdf", spec, "plain", None, 60)
    assert len(spy.calls) == 1
    assert "--- PAGE 1 ---" in spy.calls[0]["user_content"] and "--- PAGE 2 ---" in spy.calls[0]["user_content"]
    assert body["page_count"] == 2 and not isinstance(body["data"], list)


def test_per_page_spec_with_custom_extractor(fake_ocr):
    seen = []

    def extractor(text, zoom):
        seen.append((text, zoom))
        return _Demo(docNo=text, itemList=[_Item(productName="X")]), {"extraction_method": "llm", "llm": {}}

    spec = DocSpec(doc_type="DEMO", path="/trade/demo", summary="Demo", model=_Demo, system_prompt="",
                   title_markers=("DEMO",), per_page=True, extractor=extractor)
    fake_ocr(["DEMO A", "DEMO B"], zoom={1: "Z"})
    body = extract_document("x.pdf", "x.pdf", spec, "plain", None, 60)
    assert [d.docNo for d in body["data"]] == ["DEMO A", "DEMO B"]
    assert ("DEMO B", "Z") in seen
    assert len(body["validation"]) == 2 and len(body["extraction_metadata"]) == 2


def test_ocr_timeout_warning(spec, fake_ocr, fake_llm):
    fake_ocr(["DEMO DOC"], timed_out=True)
    fake_llm({"docNo": "A", "itemList": [{"productName": "X"}]})
    assert "OCR timeout" in extract_document("x.pdf", "x.pdf", spec, "plain", None, 60)["warning"]


def test_route_factory(spec, fake_ocr, fake_llm, tmp_path, monkeypatch):
    from src.api.routes import trade

    router = APIRouter()
    monkeypatch.setattr(trade, "router", router)
    monkeypatch.setattr(trade, "new_session", lambda: ("s", tmp_path))
    trade.add_trade_route(spec)
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.post("/trade/demo").status_code == 422
    assert client.post("/trade/demo", files={"file": ("a.txt", b"x")}).status_code == 400
    fake_ocr(["DEMO DOC"])
    fake_llm({"docNo": "A", "itemList": [{"productName": "X"}]})
    r = client.post("/trade/demo", files={"file": ("a.png", b"\x89PNG")})
    assert r.status_code == 200 and r.json()["data"]["docNo"] == "A"


def test_earliest_title_wins_over_later_mentions(spec, other_spec, monkeypatch):
    # A bill of exchange quotes "BILL OF LADING" in its tenor; it must still be flagged on the B/L endpoint.
    monkeypatch.setitem(pipeline.REGISTRY, "DEMO", spec)
    boe_like = "DEMO DOC\nAt 90 DAYS FROM DATE OF BILL OF LADING"
    assert doc_type_warning(boe_like, other_spec).startswith("DOC_TYPE_MISMATCH: expected BILL_OF_LADING")
    assert doc_type_warning(boe_like, spec) is None


def test_markers_match_whole_words(spec, monkeypatch):
    form_d = DocSpec(doc_type="CO_DEMO", path="/trade/y", summary="y", model=_Demo, system_prompt="SYS",
                     title_markers=("FORM D",))
    monkeypatch.setitem(pipeline.REGISTRY, "CO_DEMO", form_d)
    assert doc_type_warning("APPLICATION FORM DATED 1 JAN", spec) is None
    assert doc_type_warning("FORM D\nCERTIFICATE", spec).startswith("DOC_TYPE_MISMATCH")


def test_fixtures_flag_every_other_registered_type():
    import os
    from src.api.routes import trade  # noqa: F401  (registers all doctypes)
    fixtures = os.path.join(os.path.dirname(__file__), "fixtures")
    codes = {s.doc_type: s for s in pipeline.REGISTRY.values() if s.path.startswith("/trade/") and s.path != "/trade/demo"}
    by_file = {"vat_invoice": "VAT_INVOICE", "commercial_invoice": "COMMERCIAL_INVOICE",
               "packing_list": "PACKING_LIST", "bill_of_exchange": "BILL_OF_EXCHANGE",
               "beneficiary_certificate": "BENEFICIARY_CERTIFICATE", "bill_of_lading": "BILL_OF_LADING",
               "certificate_of_origin": "CERTIFICATE_OF_ORIGIN"}
    for name, own in by_file.items():
        text = open(os.path.join(fixtures, f"{name}.txt"), encoding="utf-8").read()
        for doc_type, s in codes.items():
            warning = doc_type_warning(text, s)
            if doc_type == own:
                assert warning is None, (name, doc_type)
            else:
                assert warning and f"title looks like {own}" in warning, (name, doc_type, warning)
