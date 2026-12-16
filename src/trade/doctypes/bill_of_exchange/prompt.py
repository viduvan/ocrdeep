from src.trade.core.prompting import build_system_prompt
from src.trade.doctypes.bill_of_exchange.schema import BillOfExchange

TITLE = "BILL OF EXCHANGE"

DOC_RULES = """- The title may read "BILL OF EXCHANGE" or "HỐI PHIẾU" (also called a draft).
- "No:" and "Place:" are often printed blank. Then draftNo / placeOfIssue are null.
  NEVER fill them with the "Date:" value or any text from the same line.
- "For: USD 2.00" -> currency "USD", amountInFigures 2.0. amountInWords is the text after "The sum of:", verbatim.
- Tenor: tenor is the whole phrase ("At 90 DAYS FROM DATE OF BILL OF LADING"); tenorDays is the number (90);
  tenorBase is what it counts from ("DATE OF BILL OF LADING"). "AT SIGHT" -> tenorDays 0, tenorBase null.
- draftSet: "FIRST" or "SECOND", from "this FIRST Bill of Exchange (SECOND being unpaid)" -> "FIRST".
- payee: the name after "Pay to the order of", joined across lines.
- "Drawn under Letter of Credit No. X  Date D" -> lcNo X, lcDate D.
- "Issued by XXXX": XXXX is the SWIFT/BIC of the issuing bank (issuingBankSwift); the next line is issuingBank,
  the remaining lines are issuingBankAddress.
- "To: XXXX": XXXX is the SWIFT/BIC of the drawee (draweeSwift); the next line is draweeName, the remaining
  lines of that block are draweeAddress.
- The unlabelled company block in the right column (beside "To:", above "Authorised signature") is the drawer
  (drawerName, drawerAddress). Do not mix its lines into the drawee block. Otherwise the drawer is the company
  printed in the signature block at the bottom (or the letterhead). "VALUE RECEIVED AND CHARGED ... TO (THE)
  ACCOUNT OF X" names the account party (the L/C applicant): X is NEVER the drawer or the drawee.
- authorizedSignatory: only a printed name/title; the label "Authorised signature(s)" alone -> null."""

SYSTEM_PROMPT = build_system_prompt(TITLE, BillOfExchange, DOC_RULES)
