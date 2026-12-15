"""Field types shared by every trade-document schema.

Output format follows src/schemas/invoice.py: dates serialize as dd/MM/yyyy, numbers are plain floats,
texts are trimmed strings. Unparseable values become None instead of failing validation.
"""
import re
from datetime import date
from typing import Annotated, Any, Optional

from pydantic import BeforeValidator, PlainSerializer

_MONTHS = {m: i for i, m in enumerate(
    ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"), start=1)}
_NULL_WORDS = {"", "NULL", "NONE", "N/A", "NA", "-", "--"}
_PLACEHOLDER = re.compile(r"^\[.*\]$|^\{.*\}$")
_THOUSANDS_COMMA = re.compile(r"^-?\d{1,3}(,\d{3})+$")


def parse_amount(value: Any) -> Optional[float]:
    """Parse an international-format number, ignoring currency codes and units ("USD160,941.50", "6,350KGS")."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = re.sub(r"[^\d.,\-]", "", str(value))
    s = re.sub(r"(?<!^)-", "", s)
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", "") if _THOUSANDS_COMMA.match(s) else s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _make_date(y: int, m: int, d: int) -> Optional[date]:
    if y < 100:
        y += 2000
    try:
        return date(y, m, d)
    except ValueError:
        return None


def parse_trade_date(value: Any) -> Optional[date]:
    """Parse the date spellings seen on trade documents; ambiguous numeric dates (09/05/2025) give None."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    s = str(value).strip().upper()
    if not s:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return _make_date(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{2})(\d{2})(\d{2})", s)  # YYMMDD, SWIFT style
    if m:
        return _make_date(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"\b(\d{1,2})\s*[-/ .]?\s*([A-Z]{3})[A-Z]*\.?\s*[-/ ,.]*\s*(\d{4}|\d{2})\b", s)
    if m and m[2] in _MONTHS:
        return _make_date(int(m[3]), _MONTHS[m[2]], int(m[1]))
    m = re.search(r"\b([A-Z]{3})[A-Z]*\.?\s+(\d{1,2}),?\s+(\d{4})\b", s)
    if m and m[1] in _MONTHS:
        return _make_date(int(m[3]), _MONTHS[m[1]], int(m[2]))
    m = re.search(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b", s)
    if m:
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        if a > 12 or a == b:
            return _make_date(y, b, a)
        if b > 12:
            return _make_date(y, a, b)
    return None


def clean_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    s = re.sub(r"\s+", " ", str(value)).strip()
    if s.upper() in _NULL_WORDS or _PLACEHOLDER.match(s):
        return None
    return s


def _serialize_date(d: Optional[date]) -> Optional[str]:
    return d.strftime("%d/%m/%Y") if d else None


TradeDate = Annotated[Optional[date], BeforeValidator(parse_trade_date),
                      PlainSerializer(_serialize_date, return_type=Optional[str])]
TradeNumber = Annotated[Optional[float], BeforeValidator(parse_amount)]
TradeText = Annotated[Optional[str], BeforeValidator(clean_text)]
