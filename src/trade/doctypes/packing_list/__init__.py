from src.trade.core.spec import DocSpec, register
from src.trade.doctypes.packing_list.prompt import SYSTEM_PROMPT
from src.trade.doctypes.packing_list.schema import PackingList
from src.trade.doctypes.packing_list.validators import VALIDATORS

SPEC = register(DocSpec(
    doc_type="PACKING_LIST",
    path="/trade/packing-list",
    summary="OCR a packing list",
    model=PackingList,
    system_prompt=SYSTEM_PROMPT,
    title_markers=("PACKING LIST", "PACKING/WEIGHT LIST"),
    validators=VALIDATORS,
))
