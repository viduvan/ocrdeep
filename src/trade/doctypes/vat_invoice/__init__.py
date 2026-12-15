"""VAT invoice (Hóa đơn GTGT) -> /trade/vat-invoice. Reuses the Invoice schema of /ocr-invoice (sheet INV_VAT)."""
from src.schemas.invoice import Invoice
from src.trade.core.spec import DocSpec, register
from src.trade.doctypes.vat_invoice.extractor import extract_vat_page
from src.trade.doctypes.vat_invoice.prompt import VAT_SYSTEM_PROMPT
from src.trade.doctypes.vat_invoice.validators import VALIDATORS

# Sheet INV_VAT rows with 'Bắt buộc' = Y (Invoice has no tf() metadata).
REQUIRED_PATHS = (
    "invoiceID", "currency", "invoiceDate", "invoiceSerial", "sellerName", "sellerTaxCode", "sellerAddress",
    "preTaxPrice", "taxAmount", "totalAmount", "itemList[].productName", "itemList[].amount",
)

SPEC = register(DocSpec(
    doc_type="VAT_INVOICE",
    path="/trade/vat-invoice",
    summary="OCR a Vietnamese VAT invoice (Hóa đơn GTGT)",
    model=Invoice,
    system_prompt=VAT_SYSTEM_PROMPT,
    title_markers=("HÓA ĐƠN GIÁ TRỊ GIA TĂNG", "VAT INVOICE", "MÃ CQT"),
    validators=VALIDATORS,
    per_page=True,
    with_header_zoom=True,
    extractor=extract_vat_page,
    required_paths=REQUIRED_PATHS,
))
