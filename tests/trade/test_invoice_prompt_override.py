"""/ocr-invoice keeps its prompt; the /trade invoice endpoints can pass their own."""
from src.clients import fpt
from src.extractors import llm_extractor
from src.services import invoice as invoice_service


def _capture(monkeypatch):
    seen = []
    monkeypatch.setattr(fpt, "chat", lambda **k: seen.append(k["system_prompt"]) or '{"invoiceID": "1", "itemList": []}')
    return seen


def test_default_prompt_unchanged(monkeypatch):
    seen = _capture(monkeypatch)
    llm_extractor.extract_invoice_llm("text")
    assert seen == [llm_extractor.SYSTEM_PROMPT]


def test_override_prompt(monkeypatch):
    seen = _capture(monkeypatch)
    llm_extractor.extract_invoice_llm("text", system_prompt="VAT ONLY")
    assert seen == ["VAT ONLY"]


def test_process_invoice_page_passes_prompt(monkeypatch):
    seen = _capture(monkeypatch)
    invoice, meta = invoice_service.process_invoice_page("Số: 1", system_prompt="VAT ONLY")
    assert seen == ["VAT ONLY"] and meta["extraction_method"] == "llm" and invoice.invoiceID == "1"
