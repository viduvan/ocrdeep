from datetime import date

import pytest
from pydantic import BaseModel

from src.trade.core.types import TradeDate, TradeNumber, TradeText, parse_amount, parse_trade_date


@pytest.mark.parametrize("raw,expected", [
    ("USD160,941.50", 160941.5), ("6,350.000KGS", 6350.0), ("324.648", 324.648), ("2,040 KGS", 2040.0),
    ("30,037.50 M", 30037.5), ("USD4.29/M", 4.29), ("1.234.567", 1234567.0), ("10.185,19", 10185.19),
    ("12,5", 12.5), ("-3.5", -3.5), (12, 12.0), (12.5, 12.5), ("", None), (None, None), ("N/A", None),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("2026-10-13", date(2026, 10, 13)), ("261013", date(2026, 10, 13)), ("03JAN2025", date(2025, 1, 3)),
    ("9/Jun/2026", date(2026, 6, 9)), ("28 Apr, 2012", date(2012, 4, 28)), ("20 Oct 2026", date(2026, 10, 20)),
    ("MARCH 27, 2012", date(2012, 3, 27)), ("Feb 14, 2019", date(2019, 2, 14)), ("28-Oct-25", date(2025, 10, 28)),
    ("25/12/2025", date(2025, 12, 25)), ("12/25/2025", date(2025, 12, 25)), ("09/05/2025", None),
    ("05/05/2025", date(2025, 5, 5)), ("not a date", None), ("", None), (None, None), ("2026-02-30", None),
])
def test_parse_trade_date(raw, expected):
    assert parse_trade_date(raw) == expected


class _M(BaseModel):
    d: TradeDate = None
    n: TradeNumber = None
    t: TradeText = None


def test_types_validate_and_serialize_like_invoice():
    m = _M(d="03JAN2025", n="6,350.000KGS", t="  CA NAGOYA  ")
    assert m.model_dump(mode="json") == {"d": "03/01/2025", "n": 6350.0, "t": "CA NAGOYA"}


@pytest.mark.parametrize("raw", ["", "   ", "[Invoice.No]", "{field}", "{{x}}", "null", "N/A"])
def test_text_placeholders_become_none(raw):
    assert _M(t=raw).t is None


def test_unparseable_values_become_none_not_errors():
    m = _M(d="soon", n="abc")
    assert (m.d, m.n) == (None, None)
