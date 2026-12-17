from src.trade.core.prompting import build_system_prompt
from src.trade.doctypes.certificate_of_origin.schema import CertificateOfOrigin

TITLE = "CERTIFICATE OF ORIGIN"

DOC_RULES = """1. countryOfOrigin: from the sentence "THE ORIGIN OF ... IS <COUNTRY>" or the origin box; copy the country only.
2. Digital-signature boxes overlap the content: ignore every line of them (Người ký, Tổ chức, Ngày ký, Signed by,
   Signed Date, Certificate Authority). Never use their dates or names for any field. certificateDate is the
   document's own date (e.g. "DATE: 20 Oct 2026"), not the signing date.
3. Self-issued C/O (exporter's own letterhead, no numbered boxes): exporterName and exporterAddress come from the
   letterhead; certifyingAuthorityName is null unless a chamber or ministry certifies it.
4. formType: printed form name such as FORM E, FORM D, FORM AK, FORM B; null if none is printed.
5. Goods: one itemList row per goods line (box 5-9). "6,480 BAGS" -> numberOfPackages=6480, kindOfPackages="BAGS".
6. Box 9 "Gross weight or other quantity": a weight (KGS, MTS) goes in grossWeight with weightUnit, and quantity
   stays null; fill quantity only for non-weight units (PCS, SETS). Label-style C/Os: NET WEIGHT -> netWeight,
   GROSS WEIGHT -> grossWeight of the goods row.
7. vesselName: the vessel line exactly as printed (keep the voyage suffix, e.g. "NORTHERN GUARD 642S").
8. countryOfDestination: only when a destination country/box is printed; do not derive it from the port.
9. authorizedSignatoryName: the printed name under the exporter/authority signature, not the e-signature signer.
10. certificateNo: the value after "Certificate No.". Preferential forms (FORM E, D, AK, AJ, ...) print it as
   "Reference No." -> put that value in certificateNo and in referenceNo. Any other printed serial or reference
   number (e.g. a second number under the certificate number) goes in referenceNo.
11. productName: drop filler lines of "*", "-" or "=" and the "HS CODE: ..." text (that goes in hsCode).
12. certificateDate when the C/O prints no date of its own (FORM E/D/AK, chamber C/Os): use the date of box 12
   "Certification" (e.g. "Hefei, China, DEC. 17, 2025" -> 17/12/2025). It is never null when box 12 has a date."""

SYSTEM_PROMPT = build_system_prompt(TITLE, CertificateOfOrigin, DOC_RULES)
