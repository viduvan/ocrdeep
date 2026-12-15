"""Line totals vs the Total row. Checked only when the total and every line value are present."""
from typing import List, Optional

from src.trade.doctypes.packing_list.schema import PackingList


def _line_sum(obj: PackingList, field: str) -> Optional[float]:
    values = [getattr(item, field) for item in obj.itemList]
    if not values or any(v is None for v in values):
        return None
    return sum(values)


def _check(obj: PackingList, field: str, total_field: str, code: str) -> List[str]:
    total = getattr(obj, total_field)
    lines = _line_sum(obj, field)
    if total is None or lines is None:
        return []
    return [code] if abs(lines - total) > max(0.01, abs(total) * 0.001) else []


def total_gross_weight_mismatch(obj: PackingList) -> List[str]:
    return _check(obj, "grossWeight", "totalGrossWeight", "TOTAL_GW_MISMATCH")


def total_net_weight_mismatch(obj: PackingList) -> List[str]:
    return _check(obj, "netWeight", "totalNetWeight", "TOTAL_NW_MISMATCH")


def total_packages_mismatch(obj: PackingList) -> List[str]:
    return _check(obj, "numberOfPackages", "totalPackages", "TOTAL_PACKAGES_MISMATCH")


VALIDATORS = (total_gross_weight_mismatch, total_net_weight_mismatch, total_packages_mismatch)
