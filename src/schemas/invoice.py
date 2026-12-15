from typing import List, Optional
from pydantic import BaseModel, field_serializer, field_validator
from datetime import date

from src.schemas.invoice_item import InvoiceItem


class Invoice(BaseModel):
    invoiceID: Optional[str] = None
    invoiceName: Optional[str] = None
    currency: Optional[str] = None

    invoiceDate: Optional[date] = None

    @field_serializer('invoiceDate')
    def serialize_date(self, dt: date | str | None, _info):
        if not dt:
            return None
        if isinstance(dt, date):
            return dt.strftime('%d/%m/%Y')
        if isinstance(dt, str):
            # Convert ISO YYYY-MM-DD back to dd/MM/yyyy
            try:
                from datetime import datetime
                parsed = datetime.strptime(dt, "%Y-%m-%d")
                return parsed.strftime('%d/%m/%Y')
            except ValueError:
                return dt
        return str(dt)

    invoiceFormNo: Optional[str] = None
    invoiceSerial: Optional[str] = None
    paymentMethod: Optional[str] = None

    sellerName: Optional[str] = None
    sellerTaxCode: Optional[str] = None
    sellerEmail: Optional[str] = None
    sellerAddress: Optional[str] = None
    sellerPhoneNumber: Optional[str] = None
    sellerBank: Optional[str] = None
    sellerBankAccountNumber: Optional[str] = None

    buyerName: Optional[str] = None
    buyerTaxCode: Optional[str] = None
    buyerEmail: Optional[str] = None
    buyerAddress: Optional[str] = None
    buyerPhoneNumber: Optional[str] = None
    buyerBank: Optional[str] = None
    buyerBankAccountNumber: Optional[str] = None

    preTaxPrice: Optional[float] = None
    discountTotal: Optional[float] = None
    taxPercent: Optional[str] = None

    @field_validator('taxPercent', mode='before')
    @classmethod
    def coerce_tax_percent(cls, v):
        """Convert float/int taxPercent to string (e.g. 10.0 -> '10%')"""
        if v is None:
            return v
        if isinstance(v, (int, float)):
            if isinstance(v, float) and v == int(v):
                return str(int(v)) + '%'
            return str(v) + '%'
        return v
    taxAmount: Optional[float] = None
    totalAmount: Optional[float] = None
    invoiceTotalInWord: Optional[str] = None

    itemList: List[InvoiceItem] = []
