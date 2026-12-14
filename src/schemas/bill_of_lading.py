from typing import List, Optional
from pydantic import BaseModel


class BolItem(BaseModel):
    """A single cargo/goods line item in a Bill of Lading or Packing List."""
    description: Optional[str] = None
    hsCode: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None           # PCS, SETS, PALLETS, CASES, CARTONS...
    grossWeight: Optional[float] = None  # KGS
    netWeight: Optional[float] = None    # KGS
    measurement: Optional[float] = None  # CBM
    size: Optional[str] = None           # Dimensions, e.g. 1220*1070*570 mm


class BillOfLading(BaseModel):
    """Schema for Bill of Lading (B/L) and Packing List documents."""

    blNumber: Optional[str] = None       # e.g. JWFEM24120648
    issueDate: Optional[str] = None
    issuePlace: Optional[str] = None

    shipperName: Optional[str] = None
    shipperAddress: Optional[str] = None
    shipperTel: Optional[str] = None

    consigneeName: Optional[str] = None
    consigneeAddress: Optional[str] = None
    consigneeTaxId: Optional[str] = None

    notifyParty: Optional[str] = None

    carrier: Optional[str] = None
    vesselVoyage: Optional[str] = None
    portOfLoading: Optional[str] = None
    portOfDischarge: Optional[str] = None
    placeOfReceipt: Optional[str] = None
    placeOfDelivery: Optional[str] = None

    containerNo: Optional[str] = None             # e.g. BEAU6340730
    sealNo: Optional[str] = None
    typeOfMovement: Optional[str] = None          # CY-CY, CFS-CFS

    description: Optional[str] = None
    packages: Optional[str] = None                # e.g. 10 PALLETS
    grossWeight: Optional[str] = None             # e.g. 13,500.000KGS
    netWeight: Optional[str] = None
    measurement: Optional[str] = None             # e.g. 32.2000CBM
    shippingMarks: Optional[str] = None

    freightTerms: Optional[str] = None            # FREIGHT COLLECT / FREIGHT PREPAID
    tradeTerm: Optional[str] = None               # FOB, CIF, CFR...
    lcNumber: Optional[str] = None
    numberOfOriginals: Optional[str] = None       # e.g. THREE (3)
    shippedOnBoardDate: Optional[str] = None
    totalContainers: Optional[str] = None         # e.g. SAY ONE (1X40'HQ) CONTAINER ONLY

    deliveryAgent: Optional[str] = None

    itemList: List[BolItem] = []
