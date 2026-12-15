"""Bill of Lading checks; each returns a list of warning codes and tolerates missing values."""
import re
from typing import List

from src.trade.doctypes.bill_of_lading.schema import BillOfLading

_LETTERS = {}
_v = 10
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    if _v % 11 == 0:  # ISO 6346 skips multiples of 11
        _v += 1
    _LETTERS[_c] = _v
    _v += 1


def iso6346_valid(container_no: str) -> bool:
    """ISO 6346 container number with a correct check digit (spaces and dashes ignored)."""
    s = re.sub(r"[\s\-]", "", container_no or "").upper()
    if not re.fullmatch(r"[A-Z]{4}\d{7}", s):
        return False
    total = sum((_LETTERS[c] if c.isalpha() else int(c)) * 2 ** i for i, c in enumerate(s[:10]))
    return total % 11 % 10 == int(s[10])


def check_container_no(obj: BillOfLading) -> List[str]:
    bad = [i.containerNo for i in obj.itemList if i.containerNo and not iso6346_valid(i.containerNo)]
    return ["CONTAINER_NO_CHECK_DIGIT"] if bad else []


def check_container_weight(obj: BillOfLading) -> List[str]:
    weights = [i.grossWeight for i in obj.itemList]
    if obj.grossWeight is None or not weights or any(w is None for w in weights):
        return []
    return ["CONTAINER_WEIGHT_MISMATCH"] if abs(sum(weights) - obj.grossWeight) > 0.01 else []


VALIDATORS = (check_container_weight, check_container_no)
