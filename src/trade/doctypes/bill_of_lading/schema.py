"""Bill of Lading schema, mirrors sheet BL of the Tradelink field list. Container rows live in itemList."""
import re
from typing import Annotated, Any, List, Optional

from pydantic import BaseModel, BeforeValidator, Field

from src.trade.core.fields import tf
from src.trade.core.types import TradeDate, TradeNumber, TradeText, parse_amount

_WORDS = {w: i for i, w in enumerate(
    ("ZERO", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN"))}


def _count(value: Any) -> Optional[float]:
    """'THREE(3)' -> 3, 'THREE' -> 3, '3' -> 3."""
    if isinstance(value, str) and not re.search(r"\d", value):
        words = re.findall(r"[A-Z]+", value.upper())
        return float(_WORDS[words[0]]) if len(words) == 1 and words[0] in _WORDS else None
    return parse_amount(value)


TradeCount = Annotated[Optional[float], BeforeValidator(_count)]


class BillOfLadingItem(BaseModel):
    containerNo: TradeText = tf("Container No.", hint="ISO 6346, 4 letters + 7 digits, e.g. BEAU6340730")
    sealNo: TradeText = tf("Seal No.")
    containerType: TradeText = tf("Container type", hint="e.g. 40'HQ, 20'GP")
    numberOfPackages: TradeNumber = tf("Packages per container")
    grossWeight: TradeNumber = tf("Gross weight per container")
    measurement: TradeNumber = tf("Measurement per container", hint="CBM")


class BillOfLading(BaseModel):
    blNo: TradeText = tf("B/L No.", required=True)
    bookingNo: TradeText = tf("Booking No.")
    shipper: TradeText = tf("Shipper", required=True, hint="name and address")
    consignee: TradeText = tf("Consignee", required=True, hint="name and address, or 'TO ORDER OF ...'")
    notifyParty: TradeText = tf("Notify party", hint="name and address, or as printed e.g. 'SAME AS CONSIGNEE'")
    deliveryAgent: TradeText = tf("Delivery agent (For delivery please apply to)", hint="name, address, tax code")
    preCarriageBy: TradeText = tf("Pre-carriage by")
    placeOfReceipt: TradeText = tf("Place of receipt")
    vesselName: TradeText = tf("Ocean vessel", required=True, hint="vessel name without voyage")
    voyageNo: TradeText = tf("Voyage No.")
    portOfLoading: TradeText = tf("Port of loading", required=True)
    portOfDischarge: TradeText = tf("Port of discharge", required=True)
    placeOfDelivery: TradeText = tf("Place of delivery")
    itemList: List[BillOfLadingItem] = Field(default_factory=list)
    marksAndNumbers: TradeText = tf("Marks and numbers")
    numberOfPackages: TradeNumber = tf("Number of packages", required=True, hint="total, number only")
    kindOfPackages: TradeText = tf("Kind of packages", required=True, hint="e.g. PACKAGES, CARTONS, PALLETS")
    descriptionOfGoods: TradeText = tf("Description of goods", required=True)
    grossWeight: TradeNumber = tf("Gross weight", required=True, hint="total")
    measurement: TradeNumber = tf("Measurement", hint="total CBM")
    weightUnit: TradeText = tf("Weight unit", hint="KGS or MTS")
    totalPackagesInWords: TradeText = tf("Total containers / packages in words")
    freightTerms: TradeText = tf("Freight terms (prepaid / collect)")
    numberOfOriginals: TradeCount = tf("Number of original B/Ls", required=True)
    placeOfIssue: TradeText = tf("Place of issue", required=True)
    dateOfIssue: TradeDate = tf("Date of issue", required=True)
    shippedOnBoardDate: TradeDate = tf("Shipped on board date / On-board notation", required=True,
                                       hint="date of the 'LADEN ON BOARD' / 'SHIPPED ON BOARD' notation")
    carrierName: TradeText = tf("Carrier name", required=True, hint="the carrier company, usually the letterhead")
    signedAs: TradeText = tf("Signed as (carrier / master / agent)", hint="e.g. 'As Agent For the Carrier'")
