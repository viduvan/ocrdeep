"""Bill of Exchange checks: (obj) -> list of warning codes."""
import re
from typing import List, Optional

from src.trade.doctypes.bill_of_exchange.schema import BillOfExchange

_UNITS = {w: i for i, w in enumerate((
    "ZERO ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN ELEVEN TWELVE THIRTEEN FOURTEEN FIFTEEN "
    "SIXTEEN SEVENTEEN EIGHTEEN NINETEEN").split())}
_TENS = {w: 10 * i for i, w in enumerate("TWENTY THIRTY FORTY FIFTY SIXTY SEVENTY EIGHTY NINETY".split(), start=2)}
_SCALES = {"THOUSAND": 10 ** 3, "MILLION": 10 ** 6, "BILLION": 10 ** 9}
_NUMBER_WORDS = set(_UNITS) | set(_TENS) | set(_SCALES) | {"HUNDRED"}
_FRACTION = re.compile(r"\b(\d{1,2})\s*/\s*100\b")


def _is_number(token: str) -> bool:
    return token in _NUMBER_WORDS or token.isdigit()


def _words_to_int(tokens: List[str]) -> Optional[int]:
    """English number words (and bare digits) to an int; other tokens (currency, AND, ONLY) are skipped."""
    total, current, seen = 0, 0, False
    for t in tokens:
        if t.isdigit():
            current += int(t)
        elif t in _UNITS:
            current += _UNITS[t]
        elif t in _TENS:
            current += _TENS[t]
        elif t == "HUNDRED":
            current = (current or 1) * 100
        elif t in _SCALES:
            total += (current or 1) * _SCALES[t]
            current = 0
        else:
            continue
        seen = True
    return total + current if seen else None


def parse_amount_words(text: Optional[str]) -> Optional[float]:
    """'US DOLLARS TWO ONLY' -> 2.0; 'ONE HUNDRED TWENTY THREE THOUSAND AND CENTS FIFTY' -> 123000.5;
    '... AND 50/100' -> .50. None when no number words are found."""
    if not text:
        return None
    s = text.upper()
    cents: Optional[int] = None
    m = _FRACTION.search(s)
    if m:
        cents, s = int(m[1]), s[:m.start()] + " " + s[m.end():]
    tokens = re.sub(r"[^A-Z0-9]+", " ", s).split()
    cent_at = next((i for i, t in enumerate(tokens) if t.startswith("CENT")), None)
    main = tokens
    if cent_at is not None:
        after = [t for t in tokens[cent_at + 1:] if _is_number(t)]
        if after:  # "AND CENTS FIFTY"
            if cents is None:
                cents = _words_to_int(after)
            main = tokens[:cent_at]
        else:  # "AND FIFTY CENTS"
            start = cent_at
            while start > 0 and _is_number(tokens[start - 1]):
                start -= 1
            if cents is None and start < cent_at:
                cents = _words_to_int(tokens[start:cent_at])
            main = tokens[:start]
    whole = _words_to_int(main)
    if whole is None and cents is None:
        return None
    return round((whole or 0) + (cents or 0) / 100, 2)


def amount_words_mismatch(obj: BillOfExchange) -> List[str]:
    if obj.amountInWords is None or obj.amountInFigures is None:
        return []
    words = parse_amount_words(obj.amountInWords)
    if words is None:
        return []
    return ["AMOUNT_WORDS_MISMATCH"] if abs(words - obj.amountInFigures) > 0.005 else []
