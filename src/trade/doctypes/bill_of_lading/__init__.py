"""Bill of Lading: POST /trade/bill-of-lading (Excel sheet BL)."""
from src.trade.core.spec import DocSpec, register
from src.trade.doctypes.bill_of_lading.prompt import SYSTEM_PROMPT
from src.trade.doctypes.bill_of_lading.schema import BillOfLading
from src.trade.doctypes.bill_of_lading.validators import VALIDATORS

SPEC = register(DocSpec(
    doc_type="BILL_OF_LADING",
    path="/trade/bill-of-lading",
    summary="OCR Bill of Lading / Sea Waybill",
    model=BillOfLading,
    system_prompt=SYSTEM_PROMPT,
    title_markers=("BILL OF LADING", "SEA WAYBILL"),
    validators=VALIDATORS,
))
