"""VAT invoice checks: each returns a list of warning codes and never raises on None fields."""
import re
from typing import List

from src.schemas.invoice import Invoice

_TAX_CODE = re.compile(r"^\d{10}(-\d{3})?$|^\d{13}$")


def vat_total_mismatch(obj: Invoice) -> List[str]:
    """preTaxPrice + taxAmount must equal totalAmount (±1 VND)."""
    pre, tax, total = obj.preTaxPrice, obj.taxAmount, obj.totalAmount
    if pre is None or tax is None or total is None:
        return []
    return ["VAT_TOTAL_MISMATCH"] if abs(pre + tax - total) > 1 else []


def tax_code_format(obj: Invoice) -> List[str]:
    """Seller MST: 10 digits, 10 digits + '-' + 3-digit branch, or 13 digits."""
    if not obj.sellerTaxCode:
        return []
    return [] if _TAX_CODE.match(re.sub(r"\s+", "", obj.sellerTaxCode)) else ["TAX_CODE_FORMAT"]


VALIDATORS = (vat_total_mismatch, tax_code_format)
