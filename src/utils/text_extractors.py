import re
from typing import Optional


def extract_phone(line: str) -> Optional[str]:
    """Extract the phone number after 'Điện thoại' or 'Tel', ignoring any Fax number."""
    if not line:
        return None

    m = re.search(
        r"(Điện thoại|Tel|TEL)\s*[:\-]?\s*([\d\.\s\(\)\-]{8,})",
        line,
        re.IGNORECASE,
    )

    if not m:
        return None

    phone_raw = m.group(2)

    # Cut off a trailing Fax number
    phone_raw = re.split(r"Fax|FAX", phone_raw)[0]

    phone = re.sub(r"[^\d]", "", phone_raw)

    return phone if len(phone) >= 8 else None
