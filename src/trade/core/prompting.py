"""System prompt = common extraction rules + document-specific rules + JSON skeleton built from the schema."""
from typing import List, Literal, Mapping, Optional, Type

from pydantic import BaseModel

from src.trade.core.schema_meta import list_item_model, scalar_kind

Locale = Literal["intl", "vn"]

_DATE_RULE = {
    "intl": """4. Dates: return YYYY-MM-DD. Named months are unambiguous ("03JAN2025" -> "2025-01-03", "9/Jun/2026" -> "2026-06-09").
   6-digit SWIFT dates are YYMMDD ("261013" -> "2026-10-13"). If day and month cannot be told apart, return the date
   exactly as printed.""",
    "vn": """4. Dates: return YYYY-MM-DD. Vietnamese numeric dates are DD/MM/YYYY ("09/05/2025" -> "2025-05-09");
   "Ngày 27 tháng 02 năm 2026" -> "2026-02-27".""",
}

_NUMBER_RULE = {
    "intl": """5. Numbers: return JSON numbers without currency symbols, units or thousand separators
   ("USD160,941.50" -> 160941.5, "6,350.000KGS" -> 6350.0). Put the unit in its own unit field when the schema has one.""",
    "vn": """5. Numbers: return JSON numbers without currency symbols ("₫", "VNĐ", "đồng") or thousand separators.
   Vietnamese format: "." separates thousands and "," is the decimal mark ("69.000" -> 69000, "10.185,19" -> 10185.19).""",
}

_RULES = """CRITICAL RULES:
1. Copy names, numbers, codes and text EXACTLY as printed. Never calculate, estimate, translate or invent values.
2. If a field is not on the document, or its label is printed but the value next to it is blank, return null.
   NEVER move the value of a neighbouring label or box into an empty field.
3. Template placeholders such as [Invoice.No] or {{field}} and dotted fill-in blanks ("........ LTD.",
   "DATE: ......") are not values: return null.
{date_rule}
{number_rule}
6. Text fields: one line; join multi-line addresses with ", ".
7. A name field holds only the name; the address goes in the address field. Remove label prefixes ("To:", "Messrs.").
8. Repeating rows (goods lines, containers) go in "itemList", one object per row, in document order.
9. Ignore digital-signature boxes, stamps and watermarks ("Signed by", "Signed Date", "Ký bởi",
   "Người ký", "Tổ chức", "Ngày ký"): never take any date, name or company from them for any field.
10. The OCR text may contain "--- PAGE N ---" markers; all pages belong to the same document."""


def common_rules(locale: Locale = "intl") -> str:
    """Rules shared by every trade document; locale only changes the date (4) and number (5) rules."""
    return _RULES.format(date_rule=_DATE_RULE[locale], number_rule=_NUMBER_RULE[locale])


COMMON_RULES = common_rules("intl")

_OUTPUT_RULE = "/no_think\nIMPORTANT: Return ONLY the JSON object. No markdown, no code fences, no explanation."
_KIND_TEXT = {"date": "YYYY-MM-DD or null", "number": "number or null", "string": "string or null"}


def _describe(field, hint: Optional[str]) -> str:
    excel = (field.json_schema_extra or {}).get("excel", "") if isinstance(field.json_schema_extra, dict) else ""
    label = excel or hint or ""
    text = _KIND_TEXT[scalar_kind(field)] + (f" - {label}" if label else "")
    if field.description:
        text += f" ({field.description})"
    return text.replace('"', "'")


def _skeleton(model: Type[BaseModel], hints: Mapping[str, str], indent: str = "  ", prefix: str = "") -> List[str]:
    lines: List[str] = []
    for name, field in model.model_fields.items():
        item = list_item_model(field)
        if item is not None:
            lines.append(f'{indent}"{name}": [')
            lines.append(f"{indent}  {{")
            lines += _skeleton(item, hints, indent + "    ", f"{prefix}{name}[].")
            lines.append(f"{indent}  }}")
            lines.append(f"{indent}],")
        else:
            lines.append(f'{indent}"{name}": "{_describe(field, hints.get(prefix + name))}",')
    if lines:
        lines[-1] = lines[-1].rstrip(",")
    return lines


def build_system_prompt(doc_title: str, model: Type[BaseModel], doc_rules: str, *, locale: Locale = "intl",
                        field_hints: Optional[Mapping[str, str]] = None) -> str:
    """doc_title e.g. 'BILL OF LADING'; doc_rules: rules that apply only to this document type.

    locale: "vn" for Vietnamese documents (number/date rules); field_hints: skeleton text by dotted path
    ("invoiceID", "itemList[].amount") for schemas declared without tf() metadata.
    """
    skeleton = "\n".join(["{"] + _skeleton(model, field_hints or {}) + ["}"])
    return (
        f"You are an expert extractor of international trade documents. The document is a {doc_title}.\n"
        f"Extract structured data from its OCR text.\n\n{common_rules(locale)}\n\n"
        f"{doc_title} RULES:\n{doc_rules.strip()}\n\n"
        f"Return a JSON object with these exact fields (use null for missing values):\n{skeleton}\n\n{_OUTPUT_RULE}"
    )
