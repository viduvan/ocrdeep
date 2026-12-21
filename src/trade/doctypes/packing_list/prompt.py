from src.trade.core.prompting import build_system_prompt
from src.trade.doctypes.packing_list.schema import PackingList

TITLE = "PACKING LIST"

DOC_RULES = """1. Seller = the BENEFICIARY / SHIPPER / exporter block (or the letterhead); buyer = the APPLICANT / SOLD TO block.
2. A company name may wrap over several lines: join them into one name. The address starts at the first line
   with a street/house number (e.g. "NO.25/13 ..."); join the remaining lines, including a lone ", VIET NAM".
3. When the goods description cell also holds other data, move each part to its own field and leave it out
   of productName: tolerance sentence ("10 PERCENT MORE OR LESS ALLOWED") -> quantityTolerance;
   "QUANTITY:18,370.80KGS" -> quantity 18370.8 + unit "KGS"; "UNIT PRICE : USD 2.70/KGS" -> unitPrice 2.7;
   packing details ("0.945KGS/CONE 24CONES/CARTON") -> packingSpecification; Incoterm line ("CIF OSAKA, JAPAN")
   -> tradeTerm.
4. "Packing list No:" printed with nothing after it -> packingListNo null. Do not use the date or invoice number.
5. Net/gross weight and package columns, and the Total row, are often blank: return null, never sum the lines.
6. One itemList entry per goods row. lineNo = the row number printed in a No./Item/STT column or at the start of
   the description ("1) Diesel Engine" -> 1; drop the number from productName). If none is printed, return null;
   never number the rows yourself.
7. totalPackages = the package count printed once for the whole shipment ("GRAND TOTAL CARTON : 445 CTN",
   "QUANTITY: 2,000 BAGS", "ALL PACKED IN 120 DRUMS", "Total 30 Wooden Boxes"). Do not also copy it into an
   item's numberOfPackages or packingSpecification.
8. unit is the unit of the goods quantity. A package kind (PALLET, DRUM, CTN, CASE) in a package column goes to
   packingType and its count to numberOfPackages; never use it as unit.
9. A value printed once for several goods rows (a merged CBM cell, a container line such as "1x20ft FCL" or
   "1*40HQ") is not repeated in each item: use totalMeasurement / containerTypeQuantity only.
10. consignee comes only from a Consignee / Ship To block; "TO: WHOM IT MAY CONCERN" and "SHIP TO" text inside the
    shipping marks are not the consignee. vesselName is a vessel or flight name only; a transport mode
    ("SHIPPED PER: AIR", "BY SEA") -> null."""

SYSTEM_PROMPT = build_system_prompt(TITLE, PackingList, DOC_RULES)
