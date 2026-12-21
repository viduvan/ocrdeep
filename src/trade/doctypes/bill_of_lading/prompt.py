from src.trade.core.prompting import build_system_prompt
from src.trade.doctypes.bill_of_lading.schema import BillOfLading

TITLE = "BILL OF LADING"

DOC_RULES = """
1. The title may read BILL OF LADING or SEA WAYBILL. "blNo" is the "B/L No." value.
2. Containers: each line like "CONT / TYPE / SEAL / PKGS / GW / CBM"
   (e.g. "BEAU6340730 / 40'HQ / U612888 / 4PACKAGES / 6,350.000KGS / 40.0000CBM") is ONE itemList object:
   containerNo, containerType, sealNo, numberOfPackages, grossWeight, measurement. A container number is
   4 letters + 7 digits; the seal number is the other code on that line. If per-container packages are listed
   separately in container order (e.g. "500 SACKS" lines), assign them to the containers in that order.
3. Pre-carriage by / Place of Receipt: if the box under the label is blank, return null. NEVER fill them with the
   Ocean Vessel or Port of Loading values printed on the next line.
4. "Ocean Vessel / Voy. No." holds the vessel name and the voyage: "CA NAGOYA 2451W" -> vesselName "CA NAGOYA",
   voyageNo "2451W" (the voyage is the last token with digits).
5. Totals: numberOfPackages and kindOfPackages come from "Quantity and packages" ("4 PACKAGES" -> 4, "PACKAGES");
   grossWeight / measurement are the cargo totals; weightUnit is KGS or MTS as printed.
6. descriptionOfGoods: the goods lines, without "SHIPPER'S LOAD COUNT & SEAL" or "SAID TO CONTAIN" clauses.
   marksAndNumbers: only the shipping marks (e.g. "N/M", a consignee name/port/"NO. 1-9", "MADE IN ..."), as printed.
   Never container numbers, seal numbers, "Container#/Seal#" lines, clauses, freight terms, "SAY ... ONLY" or goods
   text; if that column holds only container/seal data, return null.
7. numberOfOriginals: only from the "No. of Original B(s)/L" box; words become a number ("THREE(3)" -> 3,
   "(0) / ZERO" -> 0). Never take it from the "IN WITNESS WHEREOF ... original Bills" clause.
8. "Place and date of Issue": the place goes to placeOfIssue, the date to dateOfIssue.
   shippedOnBoardDate: the date of the "LADEN ON BOARD" / "SHIPPED ON BOARD" notation.
9. carrierName: the carrier company (letterhead or "As Agent For the Carrier ..." block); never a SCAC code
   alone ("MAEU", "EGLV") -> null. signedAs: the capacity printed in the signature area, as printed
   ("As Agent For the Carrier", "As a Carrier", "on behalf of the Carrier", "Master"); never from remarks or
   disclaimers ("acting as agents only").
10. freightTerms: e.g. "FREIGHT PREPAID" / "FREIGHT COLLECT", as printed.
11. deliveryAgent: the block labelled "For delivery (of goods) please apply to", "For delivery, contact",
    "Agent at destination" or "Bill of Lading must be surrendered to". "Forwarding Agent" and "Export references"
    are NOT the delivery agent.
12. Never use shipping marks, "P/NO", S/O No., file or reference numbers as blNo. totalPackagesInWords: only the
    "Total number of containers or packages (in words)" box or a "SAY ... ONLY" phrase (keep "SAY" as printed),
    never a goods line.
    Total grossWeight: from the gross weight column or a total labelled gross, never a weight inside the goods text.
13. shipper / consignee / notifyParty come only from their own labelled blocks. A "Shipping agent references" or
    "Export references" block is not the shipper; if the shipper block is blank or missing, return null.
"""

SYSTEM_PROMPT = build_system_prompt(TITLE, BillOfLading, DOC_RULES)
