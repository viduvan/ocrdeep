"""Certificate of Origin: POST /trade/certificate-of-origin, one document per file."""
from src.trade.core.spec import DocSpec, register
from src.trade.doctypes.certificate_of_origin.prompt import SYSTEM_PROMPT
from src.trade.doctypes.certificate_of_origin.schema import CertificateOfOrigin
from src.trade.doctypes.certificate_of_origin.validators import VALIDATORS

SPEC = register(DocSpec(
    doc_type="CERTIFICATE_OF_ORIGIN",
    path="/trade/certificate-of-origin",
    summary="Extract a Certificate of Origin (C/O)",
    model=CertificateOfOrigin,
    system_prompt=SYSTEM_PROMPT,
    title_markers=("CERTIFICATE OF ORIGIN", "FORM E", "FORM D", "FORM AK"),
    validators=VALIDATORS,
))
