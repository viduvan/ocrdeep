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
6. lineNo is the "No." column of the goods table; one itemList entry per goods row."""

SYSTEM_PROMPT = build_system_prompt(TITLE, PackingList, DOC_RULES)
