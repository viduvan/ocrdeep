"""VAT invoice prompt, built like the other doc types: common_rules("vn") + DOC_RULES + skeleton from Invoice.

Invoice (src/schemas/invoice.py) has no tf() metadata, so FIELD_HINTS supplies the skeleton text by JSON path.
"""
from src.schemas.invoice import Invoice
from src.trade.core.prompting import build_system_prompt

TITLE = "VIETNAMESE VAT INVOICE (HÓA ĐƠN GIÁ TRỊ GIA TĂNG / VAT INVOICE)"

DOC_RULES = """
1. invoiceName: the printed title, e.g. "HÓA ĐƠN GIÁ TRỊ GIA TĂNG". If no title is printed, return "Hóa Đơn Giá Trị Gia Tăng".
2. invoiceID: the "Số" / "Số hóa đơn" / "Invoice No." value. Keep leading zeros ("00007675"); drop trailing OCR
   punctuation ("047!" -> "047").
3. invoiceFormNo / invoiceSerial:
   A) New format (e-invoice): "Ký hiệu" is one code such as "1C25TAA" -> invoiceFormNo = "1", invoiceSerial = "C25TAA".
   B) Old format: a separate "Mẫu số" label exists -> invoiceFormNo = "Mẫu số" value ("01GTKT0/001"),
      invoiceSerial = "Ký hiệu" value ("AE/18E").
   "Mã CQT" / "Mã cơ quan thuế" is the tax authority code: IGNORE it.
4. invoiceDate: priority 1 is "Ngày X tháng Y năm Z" at the top; priority 2 is "Ký ngày". Do NOT use billing periods
   ("Từ ngày/Đến ngày"), dates inside item descriptions, or the date of a replaced invoice ("Thay thế cho hóa đơn ...").
5. Seller: "Đơn vị bán hàng" / "Người bán hàng". Buyer: "Tên đơn vị" / "Đơn vị mua hàng" / "Người mua hàng" / "Khách hàng".
   If "Tên đơn vị" is blank, use "Họ tên người mua" as buyerName.
6. sellerTaxCode / buyerTaxCode: the "Mã số thuế" / "MST" next to that party's name. Do NOT use the MST of
   "Đơn vị cung cấp hóa đơn điện tử" (the e-invoice provider). Remove spaces, KEEP hyphens ("0300942001-021").
   Seller phone/email/bank come ONLY from the seller block, never from footer lines ("Khởi tạo từ phần mềm ...",
   "Đơn vị cung cấp ...", "Hotline", "Tra cứu hóa đơn"); if the seller block has none, return null.
7. sellerBank / buyerBank: bank NAME only (e.g. "Ngân hàng MSB - Chi nhánh Đống Đa"); the number goes in *BankAccountNumber.
8. paymentMethod: the "Hình thức thanh toán" value, e.g. "TM/CK", "Chuyển khoản", "Tiền mặt".
9. itemList: one row per goods line; productName is required. amount = "Thành tiền" (pre-tax);
   payment = "Thành tiền sau thuế" / row total after tax. Utility bills (tiền điện): merge all tiers into ONE item,
   productName = "Điện tiêu thụ", quantity = total kWh, amount = total pre-tax amount.
10. Totals: copy the printed values, NEVER recompute by summing items.
    preTaxPrice = "Cộng tiền hàng" / "Tổng tiền hàng" / "Thành tiền trước thuế GTGT"; if no subtotal line is printed,
    preTaxPrice = totalAmount - taxAmount. totalAmount = "Tổng cộng tiền thanh toán". invoiceTotalInWord = full text of
    "Số tiền viết bằng chữ".
11. Tax: taxPercent is a string ("10%", "8%", "0%"). "KCT" / "Không chịu thuế" -> taxPercent = "KCT", taxAmount = 0.
    A payment term such as "30% đặt cọc" is NOT a tax rate.
12. currency: the printed code ("VND", "VNĐ"). If none is printed and the amount in words ends in "đồng", return "VND".
13. Multi-page files: different pages may be different invoices. Extract from PAGE 1 only.
14. VND amounts are whole numbers:
    - "4.463.014" -> 4463014; a lone dot-number such as "399.585" is 399585, NEVER 399.585.
    - In amount/price columns "," is the decimal mark: "49.000,00" -> 49000, "10.185,19" -> 10185.19.
      Only when quantity x unitPrice is then ~1000x off from amount, read a ",000" tail as thousands ("30.555,000" -> 30555000).
    - In the quantity column the comma is a decimal mark: "30,00" -> 30.
    - Check each row: quantity x unitPrice must be close to amount (2500 x 12222 -> 30555000, not 30555).
"""

FIELD_HINTS = {
    "invoiceID": "'Số' value",
    "invoiceName": "document title",
    "currency": "e.g. VND",
    "invoiceFormNo": "'Mẫu số', or first char of 'Ký hiệu' (e.g. '1')",
    "invoiceSerial": "'Ký hiệu' without first char (e.g. 'C25TAA' from '1C25TAA')",
    "paymentMethod": "'Hình thức thanh toán'",
    "sellerName": "company name of seller",
    "sellerAddress": "single line, comma-separated",
    "sellerBank": "bank name only",
    "buyerName": "company name of buyer, else buyer's full name",
    "buyerAddress": "single line, comma-separated",
    "buyerBank": "bank name only",
    "preTaxPrice": "subtotal before tax",
    "taxPercent": "e.g. '10%', '0%', 'KCT'",
    "taxAmount": "0 if tax is 0% or KCT",
    "totalAmount": "'Tổng cộng tiền thanh toán'",
    "invoiceTotalInWord": "total in words, as printed",
    "itemList[].productCode": "'Mã số' / 'Mã hàng'; join wrapped lines with no space",
    "itemList[].amount": "pre-tax 'Thành tiền'",
    "itemList[].payment": "row total after tax",
}

VAT_SYSTEM_PROMPT = build_system_prompt(TITLE, Invoice, DOC_RULES, locale="vn", field_hints=FIELD_HINTS)
SYSTEM_PROMPT = VAT_SYSTEM_PROMPT
