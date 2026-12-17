"""Commercial invoice (sheet INV). Shared meanings keep the names of src/schemas/invoice.py."""
from typing import List

from pydantic import BaseModel, Field

from src.trade.core.fields import tf
from src.trade.core.types import TradeDate, TradeNumber, TradeText


class CommercialInvoiceItem(BaseModel):
    lineNo: TradeNumber = tf("Line No.", required=True, hint="row number as printed; null if the table has none")
    productName: TradeText = tf("Description of goods", required=True)
    hsCode: TradeText = tf("HS code")
    quantity: TradeNumber = tf("Quantity", required=True)
    unit: TradeText = tf("Unit of quantity", required=True, hint="e.g. M, PCS, KGS")
    unitPrice: TradeNumber = tf("Unit price", required=True)
    amount: TradeNumber = tf("Amount", required=True)


class CommercialInvoice(BaseModel):
    invoiceName: TradeText = tf("Document title")
    invoiceID: TradeText = tf("Invoice No.", required=True)
    invoiceDate: TradeDate = tf("Invoice date", required=True)
    sellerName: TradeText = tf("Seller / Beneficiary / Exporter name", required=True)
    sellerAddress: TradeText = tf("Seller address", required=True)
    buyerName: TradeText = tf("Buyer / Applicant name", required=True)
    buyerAddress: TradeText = tf("Buyer address", required=True)
    consignee: TradeText = tf("Consignee", hint="name and address in one line")
    notifyParty: TradeText = tf("Notify party", hint="name and address in one line")
    lcNo: TradeText = tf("L/C No.", required=True)
    lcDate: TradeDate = tf("L/C date")
    lcIssuingBank: TradeText = tf("L/C issuing bank")
    contractNo: TradeText = tf("Contract / PO No.")
    contractDate: TradeDate = tf("Contract / PO date")
    paymentTerms: TradeText = tf("Payment terms", hint="e.g. T/T, L/C AT SIGHT")
    beneficiaryBankName: TradeText = tf("Beneficiary bank name")
    beneficiaryBankAccountNo: TradeText = tf("Beneficiary bank account No.")
    accountHolder: TradeText = tf("Account holder")
    beneficiaryBankSwift: TradeText = tf("Beneficiary bank SWIFT/BIC")
    assignmentClause: TradeText = tf("Assignment / factoring clause", hint="the 'assigned to ... bank' sentence")
    incoterms: TradeText = tf("Incoterms", required=True, hint="3-letter code only")
    incotermsPlace: TradeText = tf("Incoterms named place", required=True)
    countryOfOrigin: TradeText = tf("Country of origin")
    portOfLoading: TradeText = tf("Port of loading", required=True)
    portOfDischarge: TradeText = tf("Port of discharge", required=True)
    finalDestination: TradeText = tf("Final destination")
    vesselName: TradeText = tf("Carrier / Vessel name")
    voyageNo: TradeText = tf("Voyage No.")
    sailingOnOrAbout: TradeDate = tf("Sailing on or about")
    blNo: TradeText = tf("B/L No.")
    shippingMarks: TradeText = tf("Shipping marks")
    numberOfPackages: TradeNumber = tf("Number of packages", hint="count of cartons/bags/cases/pallets, not containers")
    itemList: List[CommercialInvoiceItem] = Field(default_factory=list)
    totalQuantity: TradeNumber = tf("Total quantity")
    totalAmount: TradeNumber = tf("Total amount", required=True)
    currency: TradeText = tf("Currency", required=True, hint="ISO code, e.g. USD")
    invoiceTotalInWord: TradeText = tf("Amount in words", hint="as printed, including 'SAY' and the currency words")
    remarks: TradeText = tf("Remarks / Certification statement")
    authorizedSignatory: TradeText = tf("Authorized signatory name & title",
        hint="person name/title printed at the signature; not the 'For and on behalf of' company or a bare label such as 'AUTHORIZED SIGNATORY'")
