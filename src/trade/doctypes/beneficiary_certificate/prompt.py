"""Beneficiary Certificate system prompt."""
from src.trade.core.prompting import build_system_prompt
from src.trade.doctypes.beneficiary_certificate.schema import BeneficiaryCertificate

TITLE = "BENEFICIARY'S CERTIFICATE"

DOC_RULES = """1. Title markers: "BENEFICIARY'S CERTIFICATE", "BENEFICIARY CERTIFICATE". documentTitle = the title as printed.
2. The beneficiary is the issuer: beneficiaryName / beneficiaryAddress come from the letterhead at the top.
   Do not put TEL / FAX / email lines in the address.
3. A dated place line such as "Ho Chi Minh City, 28 Apr, 2012" gives placeOfIssue = "Ho Chi Minh City" and
   certificateDate = "2012-04-28".
4. certificateNo: the number printed with the title, e.g. "(NO: D-28/04/2012)" -> "D-28/04/2012". It is a code, not a date.
5. "TO:" block: first line is addresseeName, the following lines are addresseeAddress.
6. certifiedStatement: copy the whole "WE ... CERTIFY ..." paragraph verbatim (keep its punctuation).
7. "L/C NO.: X DATED: Y" -> lcNo = X, lcDate = Y. "NET WEIGHT: 2,000 KGS" -> netWeight = 2000, weightUnit = "KGS".
   "H. S. CODE NO. 2106.90.90" -> hsCode = "2106.90.90".
8. Every other "LABEL NO.<value>" pair that has no field of its own (LCA FORM NO, IRC NO, TIN NO, VAT RGT NO, ...)
   is one itemList row: {"label": "IRC NO.", "value": "B-0187358"}, in document order. Do not repeat values
   already placed in other fields (L/C, weights, HS code, certificate number).
9. authorizedSignatory: printed signer name and title only; a repeated company name under the signature is not a signatory."""

SYSTEM_PROMPT = build_system_prompt(TITLE, BeneficiaryCertificate, DOC_RULES)
