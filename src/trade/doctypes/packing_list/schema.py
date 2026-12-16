"""Packing list (sheet PL). Item field names follow InvoiceItem where the meaning is the same."""
from typing import List

from pydantic import BaseModel, Field

from src.trade.core.fields import tf
from src.trade.core.types import TradeDate, TradeNumber, TradeText


class PackingListItem(BaseModel):
    lineNo: TradeNumber = tf("Line No.", required=True)
    productName: TradeText = tf("Name / Description of goods", required=True,
                                hint="goods description only, without tolerance/quantity/price/packing lines")
    quantity: TradeNumber = tf("Quantity", required=True, hint="'QUANTITY:18,370.80KGS' -> 18370.8")
    unit: TradeText = tf("Unit of quantity", required=True, hint="e.g. KGS, PCS")
    numberOfPackages: TradeNumber = tf("Number of packages")
    packingType: TradeText = tf("Packing type", hint="e.g. CARTONS, PALLETS")
    packingSpecification: TradeText = tf("Packing specification", hint="e.g. '0.945KGS/CONE 24CONES/CARTON'")
    unitPrice: TradeNumber = tf("Unit price", hint="'UNIT PRICE : USD 2.70/KGS' -> 2.7")
    netWeight: TradeNumber = tf("Net weight")
    grossWeight: TradeNumber = tf("Gross weight", required=True)
    measurement: TradeNumber = tf("Measurement (CBM)")
    containerNo: TradeText = tf("Container No.")
    sealNo: TradeText = tf("Seal No.")


class PackingList(BaseModel):
    documentTitle: TradeText = tf("Document title")
    packingListNo: TradeText = tf("Packing list No.", required=True)
    packingListDate: TradeDate = tf("Packing list date", required=True)
    sellerName: TradeText = tf("Seller / Shipper / Beneficiary name", required=True)
    sellerAddress: TradeText = tf("Seller / Shipper / Beneficiary address", required=True)
    buyerName: TradeText = tf("Buyer / Applicant name", required=True)
    buyerAddress: TradeText = tf("Buyer / Applicant address", required=True)
    consignee: TradeText = tf("Consignee", hint="name and address as one line")
    invoiceNo: TradeText = tf("Invoice No. reference")
    lcNo: TradeText = tf("L/C No.")
    portOfLoading: TradeText = tf("Port of loading")
    portOfDischarge: TradeText = tf("Port of discharge / delivery")
    blNo: TradeText = tf("B/L No.")
    vesselName: TradeText = tf("Ocean vessel", hint="name only; 'NORTHERN GUARD 642S' -> 'NORTHERN GUARD'")
    voyageNo: TradeText = tf("Voyage No.", hint="last token with digits of the vessel line, e.g. '642S'")
    tradeTerm: TradeText = tf("Trade term", hint="Incoterm with its place as printed, e.g. 'CIF OSAKA, JAPAN'")
    quantityTolerance: TradeText = tf("Quantity tolerance", hint="the full tolerance sentence")
    itemList: List[PackingListItem] = Field(default_factory=list)
    weightUnit: TradeText = tf("Weight unit", hint="unit of the weight columns/totals: KGS or MTS")
    totalPackages: TradeNumber = tf("Total packages", required=True)
    totalNetWeight: TradeNumber = tf("Total net weight", required=True)
    totalGrossWeight: TradeNumber = tf("Total gross weight", required=True)
    totalMeasurement: TradeNumber = tf("Total measurement (CBM)")
    containerTypeQuantity: TradeText = tf("Container type & quantity", hint="e.g. 2 x 40'")
    shippingMarks: TradeText = tf("Shipping marks")
    authorizedSignatory: TradeText = tf("Authorized signatory name & title",
        hint="person name/title printed at the signature; not the 'For and on behalf of' company or a bare label such as 'AUTHORIZED SIGNATORY'")
