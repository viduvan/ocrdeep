"""LLM extraction with the /ocr-invoice regex parser as fallback."""
import logging
from typing import Any, Dict, Optional, Tuple

from src.schemas.invoice import Invoice
from src.services.invoice import regex_extract
from src.trade.core.pipeline import llm_extract
from src.trade.core.spec import DocSpec
from src.trade.doctypes.commercial_invoice.schema import CommercialInvoice, CommercialInvoiceItem

logger = logging.getLogger(__name__)

# Invoice field -> CommercialInvoice field, for fields with the same meaning.
_SHARED = {name: name for name in ("invoiceID", "invoiceName", "invoiceDate", "sellerName", "sellerAddress",
                                    "buyerName", "buyerAddress", "currency", "totalAmount", "invoiceTotalInWord")}
_SHARED.update(sellerBank="beneficiaryBankName", sellerBankAccountNumber="beneficiaryBankAccountNo")
_ITEM_SHARED = ("productName", "unit", "quantity", "unitPrice", "amount")


def from_invoice(inv: Invoice) -> CommercialInvoice:
    data: Dict[str, Any] = {dst: getattr(inv, src) for src, dst in _SHARED.items()}
    data["itemList"] = [CommercialInvoiceItem(**{k: getattr(row, k) for k in _ITEM_SHARED}) for row in inv.itemList]
    return CommercialInvoice.model_validate(data)


def extract(spec: DocSpec, text: str, zoom: str) -> Tuple[Optional[CommercialInvoice], Dict[str, Any]]:
    obj, meta = llm_extract(spec, text, zoom)
    if obj is not None:
        return obj, meta
    try:
        fallback = from_invoice(regex_extract(text, zoom))
    except Exception as e:  # keep the LLM failure reason; data stays null
        logger.warning(f"[{spec.doc_type}] regex fallback failed: {e}")
        return None, meta
    meta["extraction_method"] = "regex_fallback"
    return fallback, meta
