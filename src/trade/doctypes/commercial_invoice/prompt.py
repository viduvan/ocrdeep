"""Commercial-invoice prompt: the Commercial/L-C branches of llm_extractor.SYSTEM_PROMPT plus trade-specific rules."""
from src.trade.core.prompting import build_system_prompt
from src.trade.doctypes.commercial_invoice.schema import CommercialInvoice

TITLE = "COMMERCIAL INVOICE"

DOC_RULES = """1. These rules also apply to a PROFORMA INVOICE. invoiceName is the printed title.
2. invoiceID: value of "No.", "No:", "Invoice No", "Invoice Number", "No & Date of invoice", "INV.", "#".
   Remove trailing OCR punctuation ("047!" -> "047").
3. Numeric dates on commercial invoices are MM/DD/YYYY: "09/05/2025" -> "2025-09-05".
4. invoiceDate fallback: if no date is printed next to the invoice number, use in this order the
   "Sailing on about" / "B/L Date" date, then the "No & Date of L/C" / "L/C Date" date.
5. Seller: "Shipper", "Exporter", "Seller", "FROM", "Ship From", "THE SELLER", "Beneficiary".
   Buyer: "For Account & Risk of Messrs.", "Importer", "Buyer", "Bill To", "THE BUYER", "Applicant".
   "Consignee" and "Notify Party" go in their own fields, never in buyerName.
   consignee also comes from a "Ship To" / "Ship To Add" block, even when it is printed inside the goods cell.
6. totalAmount: the printed total ("TOTAL", "Total Amount", "Grand Total", "TOTAL VALUE"); never re-add the lines.
   Under an L/C, if "TOTAL AMOUNT CLAIM UNDER THIS LC", "AMOUNT PAYABLE UNDER L/C" or a similar L/C claim/payable
   amount is printed, use that amount as totalAmount.
7. Remove currency symbols and thousand separators: "USD4.29/M" -> unitPrice 4.29, "$25,475.00" -> 25475.0.
   currency is the ISO code (USD, EUR, JPY). The unit after "/" or after the quantity goes in unit ("30,037.50 M" -> "M").
   A blank quantity / price cell is null, not 0; a printed "0.00" stays 0.
8. Incoterms: incoterms is only the code (EXW, FCA, FAS, FOB, CFR, CIF, CPT, CIP, DAP, DPU, DDP);
   the place after it goes in incotermsPlace ("EXW HS HYOSUNG QUANG NAM" -> "EXW" + "HS HYOSUNG QUANG NAM").
9. Carrier / Vessel: split vessel name and voyage number: Carrier "ARAYA BHUM 02624W" -> vesselName "ARAYA BHUM",
   voyageNo "02624W".
10. A block like "... has been assigned to <bank> ... Account number : X with <bank branch> / Account holder : Y /
   Swift Code: Z" fills assignmentClause (the "assigned to" sentence), beneficiaryBankName (<bank branch>),
   beneficiaryBankAccountNo (X), accountHolder (Y) and beneficiaryBankSwift (Z).
11. countryOfOrigin: from "ORIGIN <COUNTRY>", "Made in <COUNTRY>" or a "Country of origin" box.
   shippingMarks: the "Marks & Numbers" text. Container / seal numbers are not shippingMarks.
12. itemList: one row per goods line; skip TOTAL / sub-total rows (they fill totalQuantity / totalAmount).
   A row that only refers to another document ("AS PER PROFORMA INVOICE NO. ...") or only carries terms / origin
   is not a goods line: put its values on the goods line it belongs to. Join the cells of one description with a
   space; never keep the "|" column separator.
13. authorizedSignatory: the name (and title) printed in the signature area.
14. lcNo: "L/C No.", "L/C Number", "Credit Number", "Documentary Credit No.", "DC No."; the date printed with it
   ("Issuing Date", "Date of Issue") is lcDate.
15. hsCode: an HS code printed outside the table ("H.S CODE", "HS NUMBER", "CUSTOM TARIFF CODE") applies to the
   goods line when the invoice has only one goods line."""

SYSTEM_PROMPT = build_system_prompt(TITLE, CommercialInvoice, DOC_RULES)
