# Câu hỏi cho BA: định nghĩa trường của API chứng từ thương mại

Các trường dưới đây đang để ở danh sách `uncertain` trong bộ đáp án chuẩn (`~/Documents/OCR/_golden`). Hệ thống chưa chấm điểm các trường này cho đến khi BA chốt định nghĩa. Mỗi câu có ghi ví dụ thực tế.

## Chung (nhiều loại chứng từ)
1. **Trường bên liên quan** (shipper, consignee, notify party, delivery agent, buyer, seller): chỉ lấy tên và địa chỉ, hay lấy cả TEL/FAX/email/ATTN/mã số thuế?
2. **Ngày 6 chữ số** (ví dụ "DATED: 261013" trên bộ KC Hà Tĩnh): hiện đọc theo YYMMDD, thành 13/10/2026. Cách đọc này có đúng không?
3. **Ngày dạng số trên CI** (ví dụ 09/05/2025): prompt hiện đọc theo MM/DD (kiểu Mỹ). Có trường hợp ngày do người bán Việt Nam lập (ví dụ intl_invoice_03, 12/07/2024). Nên đọc MM/DD hay DD/MM?
4. **Đơn vị đo**: giữ nguyên như in ("Kilos", "KG", "lbs", "Cbf") hay chuẩn hóa về KGS/CBM?
5. **Trọng lượng/số kiện tổng**: nếu chứng từ không in tổng, có cộng từ các dòng không?
6. **Các trường bắt buộc thường không có trên chứng từ thật**: `lineNo` (CI, PL), `packingListNo`, `grossWeight` của dòng hàng (CO, PL), `taxAmount` trên hóa đơn bán hàng mẫu 2 / phiếu xuất kho. Có nên chuyển các trường này thành không bắt buộc?
7. **Ký hiệu "$"** khi không có mã ISO: có hiểu là USD không?

## Commercial Invoice
8. Chứng từ chỉ có khối Consignee, không có Buyer: có lấy Consignee làm `buyerName` không?
9. Người bán là letterhead hay khối có nhãn "Beneficiary"/"Shipper by", khi hai khối này khác nhau?
10. Số "Proforma Invoice No." có đưa vào `contractNo` không?
11. Số AWB có đưa vào `blNo` không? Hay cần thêm trường riêng?
12. `productName` có gồm dòng điều khoản, kích thước, mã HS, "ORIGIN:" không?
13. Tổng tiền đã gồm thuế (sales tax): schema chưa có trường subtotal/tax. Có cần thêm không?

## Packing List
14. PL không có ngày riêng: có lấy ngày in cạnh số hóa đơn không?
15. Chứng từ gộp "INVOICE & PACKING LIST": có lấy số hóa đơn làm `packingListNo` không? "Document No." thì sao?
16. Dòng hàng in giá trị theo từng kiện (ví dụ "1 DRUM 25.00/28.50", tổng 120 DRUMS): dòng hàng giữ giá trị từng kiện hay giá trị cả lô?
17. Bảng không có cột số lượng: `quantity` lấy theo trọng lượng tịnh hay để null?
18. Chứng từ chỉ có 1 dòng hàng, chỉ in tổng: có chép tổng vào dòng hàng không?

## Bill of Lading
19. Chỉ in "S/O No." hoặc "REF NR.": có coi đó là `bookingNo` không?
20. `carrierName`: lấy theo letterhead hay theo hãng ghi ở khối chữ ký? Với House B/L, công ty phát hành có được coi là carrier không?
21. `blNo` có mã SCAC đứng trước (ví dụ "EGLV 236300083160"): giữ hay bỏ tiền tố?
22. Phạm vi `descriptionOfGoods`: có gồm các dòng L/C, mã HS, CFR, "COMMODITY-DESCRIPTION:" không?
23. `freightTerms` khi chỉ in "Freight payable at DESTINATION": lấy hay để null?
24. `totalPackagesInWords` khi ô "Carrier's Receipt" chỉ ghi số (ví dụ "12 containers"): có lấy không?

## Certificate of Origin
25. C/O không có ngày riêng: có lấy ngày chứng nhận ở box 12 làm `certificateDate` không? (Prompt hiện đang làm vậy.)
26. `certifyingAuthorityName` chỉ có trong con dấu (ví dụ "HEFEI CUSTOMS"): có lấy không?
27. `countryOfOrigin`: lấy nguyên văn ("THE PEOPLE'S REPUBLIC OF CHINA") hay rút gọn ("CHINA")?
28. Form E có thêm số serial in ở góc dưới: số này có phải `referenceNo` không?

## Bill of Exchange
29. Hối phiếu nhiều bản (FIRST/SECOND) gộp trong một file PDF: trả 1 object hay mỗi bản một object?
30. Địa chỉ người ký phát (drawer) chỉ có ở letterhead: có lấy không?

## VAT
31. `itemList[].payment` khi chứng từ không có cột thành tiền sau thuế: để null hay tự tính?
32. Có nhiều tài khoản ngân hàng người bán (VND và USD): lấy tài khoản nào?
33. Phiếu xuất kho (mẫu 6) gửi vào API VAT: có chấp nhận không, hay trả cảnh báo sai loại chứng từ?
