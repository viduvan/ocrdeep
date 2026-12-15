"""VAT page extraction: the /ocr-invoice flow (LLM -> InvoiceValidator -> regex fallback) with the VAT prompt.

Same steps as services.invoice.process_invoice_page, plus one fix: amounts the LLM returns as VN-format
strings ("69.000") are parsed as VN numbers first. Raw strings would crash InvoiceValidator's arithmetic
and pydantic would read "69.000" as 69.0.
"""
import logging
import re
from typing import Any, Dict, Optional, Tuple

from src.clients.fpt import pop_last_status
from src.extractors.invoice_validator import InvoiceValidator
from src.extractors.llm_extractor import extract_invoice_llm
from src.schemas.invoice import Invoice
from src.services.invoice import finalize_invoice_data, regex_extract
from src.trade.doctypes.vat_invoice.prompt import VAT_SYSTEM_PROMPT

logger = logging.getLogger(__name__)

_AMOUNTS = ("preTaxPrice", "discountTotal", "taxAmount", "totalAmount")
_ITEM_AMOUNTS = ("unitPrice", "quantity", "amount", "discountAmount", "payment")
_VN_THOUSANDS = re.compile(r"^-?\d{1,3}(\.\d{3})+$")


def parse_vn_amount(value: Any) -> Optional[float]:
    """VN number format: '.' thousands, ',' decimal ("69.000" -> 69000, "10.185,19" -> 10185.19)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = re.sub(r"[^\d.,\-]", "", str(value))
    if not re.search(r"\d", s):
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif _VN_THOUSANDS.match(s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _coerce_amounts(data: Dict[str, Any]) -> None:
    for key in _AMOUNTS:
        if isinstance(data.get(key), str):
            data[key] = parse_vn_amount(data[key])
    for item in data.get("itemList") or []:
        if isinstance(item, dict):
            for key in _ITEM_AMOUNTS:
                if isinstance(item.get(key), str):
                    item[key] = parse_vn_amount(item[key])


def extract_vat_page(raw_text: str, zoom_text: str = "") -> Tuple[Invoice, Dict[str, Any]]:
    metadata: Dict[str, Any] = {"extraction_method": "llm", "validation": {}}
    result = extract_invoice_llm(raw_text, zoom_text, system_prompt=VAT_SYSTEM_PROMPT)
    metadata["llm"] = pop_last_status()

    if result is not None:
        try:
            _coerce_amounts(result)
            validator = InvoiceValidator()
            result = validator.validate(result, raw_text, zoom_text)
            metadata["validation"] = validator.get_summary(result)
            finalize_invoice_data(result, "LLM")
            result.pop("_flags", None)
            result.pop("_confidence", None)
            return Invoice(**result), metadata
        except Exception as e:
            reason = "pydantic_invalid"
            logger.warning(f"[VAT_INVOICE] LLM result invalid, falling back to regex: {e}")
    else:
        reason = metadata["llm"].get("llm_status", "unknown")
        logger.warning(f"[VAT_INVOICE] LLM failed ({reason}), falling back to regex")

    metadata.update(extraction_method="regex_fallback", fallback_reason=reason)
    return regex_extract(raw_text, zoom_text), metadata
