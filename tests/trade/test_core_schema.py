from typing import List

from pydantic import BaseModel, Field

from src.trade.core.fields import tf
from src.trade.core.prompting import COMMON_RULES, build_system_prompt
from src.trade.core.schema_meta import excel_names, missing_required
from src.trade.core.types import TradeDate, TradeNumber, TradeText


class _Item(BaseModel):
    productName: TradeText = tf("Description of goods", required=True)
    quantity: TradeNumber = tf("Quantity", required=True, hint="numeric")


class _Demo(BaseModel):
    docNo: TradeText = tf("Doc No.", required=True, hint="label 'No:'")
    docDate: TradeDate = tf("Doc date")
    itemList: List[_Item] = Field(default_factory=list)


def test_excel_names_include_nested_items():
    assert excel_names(_Demo) == {"Doc No.": "docNo", "Doc date": "docDate",
                                  "Description of goods": "itemList[].productName", "Quantity": "itemList[].quantity"}


def test_missing_required_reports_null_and_item_paths():
    obj = _Demo(docNo=None, itemList=[_Item(productName="X", quantity=None)])
    assert missing_required(obj) == ["docNo", "itemList[0].quantity"]


def test_missing_required_ignores_empty_item_list():
    assert missing_required(_Demo(docNo="A")) == []


def test_prompt_contains_rules_doc_rules_and_skeleton():
    p = build_system_prompt("DEMO DOC", _Demo, "RULE-X")
    assert "DEMO DOC" in p and "RULE-X" in p and COMMON_RULES in p
    assert '"docNo": "string or null' in p and '"docDate": "YYYY-MM-DD or null' in p
    assert '"quantity": "number or null' in p and '"itemList": [' in p
    assert "label 'No:'" in p
    assert len(p) <= 8000


def test_common_rules_size():
    assert len(COMMON_RULES) <= 3000


def test_required_paths_for_models_without_metadata():
    class Row(BaseModel):
        amount: TradeNumber = None

    class Plain(BaseModel):
        invoiceID: TradeText = None
        itemList: List[Row] = Field(default_factory=list)

    obj = Plain(itemList=[Row(amount=1), Row()])
    assert missing_required(obj, ("invoiceID", "itemList[].amount")) == ["invoiceID", "itemList[1].amount"]


def test_skeleton_without_excel_tag_has_no_dangling_dash():
    class Kv(BaseModel):
        label: TradeText = Field(default=None, description="e.g. IRC NO")

    p = build_system_prompt("DEMO", Kv, "R")
    assert '"label": "string or null (e.g. IRC NO)"' in p


def test_every_registered_prompt_ends_with_no_think_output_rule():
    from src.api.routes import trade  # noqa: F401  registers all doc types
    from src.trade.core.spec import REGISTRY

    assert len(REGISTRY) >= 7
    for code, spec in REGISTRY.items():
        assert spec.system_prompt.rstrip().endswith(
            "}\n\n/no_think\nIMPORTANT: Return ONLY the JSON object. No markdown, no code fences, no explanation."), code


def test_vn_locale_swaps_number_and_date_rules_only():
    from src.trade.core.prompting import common_rules

    intl, vn = common_rules("intl"), common_rules("vn")
    assert intl == COMMON_RULES
    assert "USD160,941.50" in intl and "USD" not in vn
    assert '"69.000" -> 69000' in vn and '"09/05/2025" -> "2025-05-09"' in vn
    assert len(vn) <= 3000
    p = build_system_prompt("DEMO", _Demo, "R", locale="vn")
    assert vn in p and intl not in p


def test_field_hints_fill_schema_without_metadata():
    class Row(BaseModel):
        amount: TradeNumber = None

    class Plain(BaseModel):
        invoiceID: TradeText = None
        itemList: List[Row] = Field(default_factory=list)

    p = build_system_prompt("DEMO", Plain, "R", field_hints={"invoiceID": "'Số' value", "itemList[].amount": "pre-tax"})
    assert '"invoiceID": "string or null - \'Số\' value"' in p
    assert '"amount": "number or null - pre-tax"' in p
