"""Beneficiary Certificate schema, mirrors Excel sheet BEN."""
from typing import List

from pydantic import BaseModel, Field

from src.trade.core.fields import tf
from src.trade.core.types import TradeDate, TradeNumber, TradeText


class BeneficiaryCertificateItem(BaseModel):
    """One 'LABEL NO.<value>' reference that has no field of its own (LCA FORM NO, IRC NO, TIN NO, ...)."""
    label: TradeText = Field(default=None, description="reference label as printed, e.g. 'IRC NO.'")
    value: TradeText = tf("Additional references (label – value)", hint="the value after the label, e.g. 'B-0187358'")


class BeneficiaryCertificate(BaseModel):
    beneficiaryName: TradeText = tf("Beneficiary name", required=True, hint="letterhead company name")
    beneficiaryAddress: TradeText = tf("Beneficiary address", required=True,
                                       hint="letterhead address, without TEL/FAX")
    documentTitle: TradeText = tf("Document title", required=True)
    certificateNo: TradeText = tf("Certificate No.", hint="'NO:' under the title, without brackets")
    certificateDate: TradeDate = tf("Certificate date", required=True)
    placeOfIssue: TradeText = tf("Place of issue", hint="place before the date, e.g. 'Ho Chi Minh City'")
    addresseeName: TradeText = tf("Addressee name", hint="name after 'TO:'")
    addresseeAddress: TradeText = tf("Addressee address")
    lcNo: TradeText = tf("L/C No. reference")
    lcDate: TradeDate = tf("L/C date", hint="'DATED:' after the L/C number")
    invoiceNo: TradeText = tf("Invoice No. reference")
    certifiedStatement: TradeText = tf("Certified statement", required=True,
                                       hint="the 'WE ... CERTIFY ...' paragraph verbatim")
    netWeight: TradeNumber = tf("Net weight")
    grossWeight: TradeNumber = tf("Gross weight")
    weightUnit: TradeText = tf("Weight unit", hint="KGS / MTS")
    hsCode: TradeText = tf("HS code")
    itemList: List[BeneficiaryCertificateItem] = Field(default_factory=list)
    authorizedSignatory: TradeText = tf("Authorized signatory name & title",
        hint="person name/title printed at the signature; not the 'For and on behalf of' company or a bare label such as 'AUTHORIZED SIGNATORY'")
