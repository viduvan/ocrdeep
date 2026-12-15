"""COMMERCIAL_INVOICE: /trade/commercial-invoice, sheet INV. One invoice per page, like /ocr-invoice."""
from src.trade.core.spec import DocSpec, register
from src.trade.doctypes.commercial_invoice import extractor
from src.trade.doctypes.commercial_invoice.prompt import SYSTEM_PROMPT
from src.trade.doctypes.commercial_invoice.schema import CommercialInvoice
from src.trade.doctypes.commercial_invoice.validators import VALIDATORS

SPEC = register(DocSpec(
    doc_type="COMMERCIAL_INVOICE",
    path="/trade/commercial-invoice",
    summary="Commercial invoice (L/C) OCR",
    model=CommercialInvoice,
    system_prompt=SYSTEM_PROMPT,
    title_markers=("COMMERCIAL INVOICE", "PROFORMA INVOICE"),
    validators=VALIDATORS,
    per_page=True,
    with_header_zoom=True,
    extractor=lambda text, zoom: extractor.extract(SPEC, text, zoom),
))
