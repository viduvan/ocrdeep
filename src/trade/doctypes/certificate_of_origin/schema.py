"""Certificate of Origin (sheet CO). Flat like src/schemas/invoice.py; goods rows live in itemList."""
from typing import List

from pydantic import BaseModel, Field

from src.trade.core.fields import tf
from src.trade.core.types import TradeDate, TradeNumber, TradeText


class CertificateOfOriginItem(BaseModel):
    itemNo: TradeNumber = tf("Item No.")
    marksAndNumbers: TradeText = tf("Marks and numbers", hint="box 6")
    numberOfPackages: TradeNumber = tf("Number of packages", required=True, hint="'6,480 BAGS' -> 6480")
    kindOfPackages: TradeText = tf("Kind of packages", hint="'6,480 BAGS' -> BAGS")
    productName: TradeText = tf("Description of goods", required=True)
    hsCode: TradeText = tf("HS code", required=True, hint="box 8")
    originCriterion: TradeText = tf("Origin criterion", hint="e.g. WO, PE, RVC 40%")
    quantity: TradeNumber = tf("Quantity", hint="box 9 only when it is not a weight (PCS, SETS)")
    grossWeight: TradeNumber = tf("Gross weight", required=True)
    netWeight: TradeNumber = tf("Net weight")
    weightUnit: TradeText = tf("Weight unit", hint="KGS, MTS")


class CertificateOfOrigin(BaseModel):
    certificateNo: TradeText = tf("Certificate No.", required=True)
    formType: TradeText = tf("Form type", hint="FORM E, FORM D, FORM AK, B, CCPIT")
    referenceNo: TradeText = tf("Reference No.")
    certificateDate: TradeDate = tf("Certificate date", required=True, hint="the document's own DATE, not a signature date")
    exporterName: TradeText = tf("Exporter name", required=True, hint="box 1, or the letterhead on a self-issued C/O")
    exporterAddress: TradeText = tf("Exporter address")
    consigneeName: TradeText = tf("Consignee name", hint="box 2")
    consigneeAddress: TradeText = tf("Consignee address")
    vesselName: TradeText = tf("Vessel / flight name", hint="box 3, as printed")
    portOfLoading: TradeText = tf("Port of loading")
    portOfDischarge: TradeText = tf("Port of discharge")
    departureDate: TradeDate = tf("Departure date")
    countryOfDestination: TradeText = tf("Country / region of destination", required=True, hint="box 4, only if printed")
    countryOfOrigin: TradeText = tf("Country of origin", required=True)
    lcNo: TradeText = tf("L/C No.")
    lcDate: TradeDate = tf("L/C date")
    blNo: TradeText = tf("B/L No.")
    itemList: List[CertificateOfOriginItem] = Field(default_factory=list)
    invoiceNo: TradeText = tf("Invoice No.", hint="box 10")
    invoiceDate: TradeDate = tf("Invoice date", hint="box 10")
    exporterDeclarationPlace: TradeText = tf("Exporter declaration place", hint="box 11")
    exporterDeclarationDate: TradeDate = tf("Exporter declaration date", hint="box 11")
    certifyingAuthorityName: TradeText = tf("Certifying authority name", required=True,
                                            hint="issuing chamber/ministry; not the digital-signature CA")
    certificationPlace: TradeText = tf("Certification place", hint="box 12")
    certificationDate: TradeDate = tf("Certification date", hint="box 12")
    authorizedSignatoryName: TradeText = tf("Authorized signatory name", hint="printed name under the signature")
