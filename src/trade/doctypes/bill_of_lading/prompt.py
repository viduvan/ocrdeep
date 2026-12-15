from src.trade.core.prompting import build_system_prompt
from src.trade.doctypes.bill_of_lading.schema import BillOfLading

TITLE = "BILL OF LADING"

DOC_RULES = """
1. The title may read BILL OF LADING or SEA WAYBILL. "blNo" is the "B/L No." value.
2. Containers: each line like "CONT / TYPE / SEAL / PKGS / GW / CBM"
   (e.g. "BEAU6340730 / 40'HQ / U612888 / 4PACKAGES / 6,350.000KGS / 40.0000CBM") is ONE itemList object:
   containerNo, containerType, sealNo, numberOfPackages, grossWeight, measurement. A container number is
   4 letters + 7 digits; the seal number is the other code on that line.
3. Pre-carriage by / Place of Receipt: if the box under the label is blank, return null. NEVER fill them with the
   Ocean Vessel or Port of Loading values printed on the next line.
4. "Ocean Vessel / Voy. No." holds the vessel name and the voyage: "CA NAGOYA 2451W" -> vesselName "CA NAGOYA",
   voyageNo "2451W" (the voyage is the last token with digits).
5. Totals: numberOfPackages and kindOfPackages come from "Quantity and packages" ("4 PACKAGES" -> 4, "PACKAGES");
   grossWeight / measurement are the cargo totals; weightUnit is KGS or MTS as printed.
6. descriptionOfGoods: the goods lines, without "SHIPPER'S LOAD COUNT & SEAL" or "SAID TO CONTAIN" clauses.
   marksAndNumbers: the shipping marks column as printed.
7. numberOfOriginals: "No. of Original B(s)/L"; words become a number ("THREE(3)" -> 3).
8. "Place and date of Issue": the place goes to placeOfIssue, the date to dateOfIssue.
   shippedOnBoardDate: the date of the "LADEN ON BOARD" / "SHIPPED ON BOARD" notation.
9. carrierName: the carrier company (letterhead or "As Agent For the Carrier ..." block);
   signedAs: the capacity printed at the signature ("As Agent For the Carrier", "As Carrier", "Master").
10. freightTerms: e.g. "FREIGHT PREPAID" / "FREIGHT COLLECT", as printed.
"""

SYSTEM_PROMPT = build_system_prompt(TITLE, BillOfLading, DOC_RULES)
