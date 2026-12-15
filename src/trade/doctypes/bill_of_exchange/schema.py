"""Bill of Exchange (draft) fields, one per row of the Tradelink sheet BOE."""
from pydantic import BaseModel

from src.trade.core.fields import tf
from src.trade.core.types import TradeDate, TradeNumber, TradeText


class BillOfExchange(BaseModel):
    draftNo: TradeText = tf("Draft No.", required=True, hint="value after 'No:'; null if blank")
    placeOfIssue: TradeText = tf("Place of issue", required=True, hint="value after 'Place:'; null if blank")
    draftDate: TradeDate = tf("Draft date", required=True, hint="the 'Date:' at the top of the draft")
    currency: TradeText = tf("Currency", required=True, hint="ISO code after 'For:', e.g. USD")
    amountInFigures: TradeNumber = tf("Amount in figures", required=True, hint="amount after 'For:'")
    amountInWords: TradeText = tf("Amount in words", required=True, hint="text after 'The sum of:', verbatim")
    tenor: TradeText = tf("Tenor", required=True, hint="full tenor phrase, e.g. 'At 90 DAYS FROM DATE OF ...'")
    tenorDays: TradeNumber = tf("Tenor days", hint="90 for 'At 90 DAYS'; 0 for AT SIGHT")
    tenorBase: TradeText = tf("Tenor base", hint="what the days count from, e.g. 'DATE OF BILL OF LADING'")
    draftSet: TradeText = tf("Set (First / Second)", required=True, hint="FIRST or SECOND")
    payee: TradeText = tf("Payee (Pay to the order of)", required=True, hint="name after 'Pay to the order of'")
    lcNo: TradeText = tf("L/C No.", hint="after 'Drawn under Letter of Credit No.'")
    lcDate: TradeDate = tf("L/C date", hint="the 'Date' on the L/C line")
    issuingBank: TradeText = tf("Issuing bank", hint="bank name under 'Issued by'")
    issuingBankSwift: TradeText = tf("Issuing bank SWIFT/BIC", hint="code right after 'Issued by'")
    issuingBankAddress: TradeText = tf("Issuing bank address", hint="lines after the issuing bank name")
    invoiceNo: TradeText = tf("Invoice No.", hint="commercial invoice number if quoted")
    invoiceDate: TradeDate = tf("Invoice date")
    draweeName: TradeText = tf("Drawee name (To:)", required=True, hint="name line after the 'To:' SWIFT code")
    draweeAddress: TradeText = tf("Drawee address", required=True, hint="lines after the drawee name")
    draweeSwift: TradeText = tf("Drawee SWIFT/BIC", hint="code right after 'To:'")
    drawerName: TradeText = tf("Drawer name", required=True, hint="unlabelled company block in the right column")
    drawerAddress: TradeText = tf("Drawer address")
    authorizedSignatory: TradeText = tf("Authorized signatory name & title",
                                        hint="printed name/title near 'Authorised signature'; null if only the label")
