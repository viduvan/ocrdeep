"""Arithmetic checks for commercial invoices; each returns warning codes and skips missing values."""
from typing import List

from src.trade.doctypes.commercial_invoice.schema import CommercialInvoice


def _off(expected: float, actual: float, abs_tol: float, rel_tol: float = 0.0) -> bool:
    return abs(expected - actual) > max(abs_tol, rel_tol * abs(actual))


def line_amount_mismatch(obj: CommercialInvoice) -> List[str]:
    """quantity x unitPrice differs from amount by more than max(1, 0.1% of amount)."""
    for row in obj.itemList:
        if None in (row.quantity, row.unitPrice, row.amount):
            continue
        if _off(row.quantity * row.unitPrice, row.amount, 1, 0.001):
            return ["LINE_AMOUNT_MISMATCH"]
    return []


def total_amount_mismatch(obj: CommercialInvoice) -> List[str]:
    """Sum of line amounts differs from totalAmount by more than 1 (checked only when every line has an amount)."""
    amounts = [row.amount for row in obj.itemList]
    if obj.totalAmount is None or not amounts or None in amounts:
        return []
    return ["TOTAL_AMOUNT_MISMATCH"] if _off(sum(amounts), obj.totalAmount, 1) else []


def total_qty_mismatch(obj: CommercialInvoice) -> List[str]:
    """Sum of line quantities differs from totalQuantity (checked only when every line has a quantity)."""
    qtys = [row.quantity for row in obj.itemList]
    if obj.totalQuantity is None or not qtys or None in qtys:
        return []
    return ["TOTAL_QTY_MISMATCH"] if _off(sum(qtys), obj.totalQuantity, 0.01) else []


VALIDATORS = (line_amount_mismatch, total_amount_mismatch, total_qty_mismatch)
