"""BENEFICIARY_CERTIFICATE: POST /trade/beneficiary-certificate."""
from src.trade.core.spec import DocSpec, register
from src.trade.doctypes.beneficiary_certificate.prompt import SYSTEM_PROMPT
from src.trade.doctypes.beneficiary_certificate.schema import BeneficiaryCertificate
from src.trade.doctypes.beneficiary_certificate.validators import VALIDATORS

SPEC = register(DocSpec(
    doc_type="BENEFICIARY_CERTIFICATE",
    path="/trade/beneficiary-certificate",
    summary="Extract a Beneficiary's Certificate (L/C document)",
    model=BeneficiaryCertificate,
    system_prompt=SYSTEM_PROMPT,
    title_markers=("BENEFICIARY'S CERTIFICATE", "BENEFICIARY CERTIFICATE"),
    validators=VALIDATORS,
))
