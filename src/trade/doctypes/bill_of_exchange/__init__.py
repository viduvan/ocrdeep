"""Bill of Exchange (draft): POST /trade/bill-of-exchange."""
from src.trade.core.spec import DocSpec, register
from src.trade.doctypes.bill_of_exchange.prompt import SYSTEM_PROMPT
from src.trade.doctypes.bill_of_exchange.schema import BillOfExchange
from src.trade.doctypes.bill_of_exchange.validators import amount_words_mismatch

SPEC = register(DocSpec(
    doc_type="BILL_OF_EXCHANGE",
    path="/trade/bill-of-exchange",
    summary="Extract a Bill of Exchange (draft)",
    model=BillOfExchange,
    system_prompt=SYSTEM_PROMPT,
    title_markers=("BILL OF EXCHANGE", "HỐI PHIẾU"),
    validators=(amount_words_mismatch,),
))
