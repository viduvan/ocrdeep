"""Certificate of Origin checks: (obj) -> list of warning codes."""
from typing import List

from src.trade.doctypes.certificate_of_origin.schema import CertificateOfOrigin


def missing_origin(obj: CertificateOfOrigin) -> List[str]:
    """The origin country is the core fact of a C/O."""
    return [] if (obj.countryOfOrigin or "").strip() else ["MISSING_ORIGIN"]


VALIDATORS = (missing_origin,)
