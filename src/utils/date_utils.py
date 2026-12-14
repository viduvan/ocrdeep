from datetime import date
import re

def parse_vn_date(text: str) -> date | None:
    """Parse ISO, dd/mm/yyyy (mm/dd/yyyy fallback) or 'Ngày .. tháng .. năm ..' dates."""
    if not text:
        return None

    text = text.strip()

    # ISO YYYY-MM-DD (LLM extractor output)
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", text)
    if m:
        y, mth, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mth, d)
        except ValueError:
            pass

    # Separated by / . or -: try D/M/Y (VN) first, then M/D/Y
    m = re.search(r"(\d{1,2})[/\.\-](\d{1,2})[/\.\-](\d{4})", text)
    if m:
        p1, p2, y = map(int, m.groups())

        try:
            return date(y, p2, p1)
        except ValueError:
            pass

        try:
            return date(y, p1, p2)
        except ValueError:
            pass

    m = re.search(
        r"Ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})",
        text,
        re.I,
    )
    if m:
        d, mth, y = map(int, m.groups())
        try:
            return date(y, mth, d)
        except ValueError:
            pass

    return None
