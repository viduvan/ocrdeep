# Trade Documents OCR API (Tradelink) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thêm 7 API riêng, mỗi loại chứng từ L/C một API: VAT Invoice, Commercial Invoice, Packing List, Bill of Exchange, Beneficiary Certificate, Bill of Lading, Certificate of Origin. Mỗi API trả đúng bộ trường trong sheet Excel tương ứng.

**Architecture:** FE cho người dùng chọn loại chứng từ, rồi gọi đúng endpoint của loại đó. **Không tự phân loại, không tự định tuyến.** Mỗi loại có schema, prompt, validator và test riêng, nằm trong `src/trade/doctypes/<code>/`; khi import, package tự đăng ký một `DocSpec`. Phần dùng chung `src/trade/core/` chỉ là hạ tầng: gọi OCR, gọi FPT LLM, kiểu dữ liệu, kiểm tra trường bắt buộc, khuôn response, route factory. Logic VAT và Commercial đang nằm chung trong `/ocr-invoice` được **tách ra** thành 2 API mới; `/ocr-invoice` giữ nguyên.

**Tech Stack:** FastAPI, Pydantic v2, OCR hiện có (`run_vision_ocr`), FPT LLM (`src/clients/fpt.chat`), pytest, openpyxl.

**Spec:** `FPTIS_Tradelink_Data_Field_List_v4.xlsx`, gồm các sheet INV, INV_VAT, PL, BOE, BEN, BL, CO. Cột B là tên trường, E là bắt buộc, F là lặp, G là xử lý; cột J ghi lý do, cột K đánh giá khả thi của trường tách. BA/BIDV chưa chốt danh sách trường. Làm theo v4; khi BA sửa Excel thì test đồng bộ sẽ báo lệch, và lúc đó mới cập nhật schema.

## Global Constraints

- Endpoint (POST, multipart): `/trade/vat-invoice`, `/trade/commercial-invoice`, `/trade/packing-list`, `/trade/bill-of-exchange`, `/trade/beneficiary-certificate`, `/trade/bill-of-lading`, `/trade/certificate-of-origin`. Form params: `file`, `ocr_mode`, `pages`, `per_file_timeout`, giống `/ocr-invoice`.
- `docType`: `VAT_INVOICE | COMMERCIAL_INVOICE | PACKING_LIST | BILL_OF_EXCHANGE | BENEFICIARY_CERTIFICATE | BILL_OF_LADING | CERTIFICATE_OF_ORIGIN`.
- Không sửa, không xóa `/ocr-invoice`, `/ocr-invoices`, `/ocr-bol`, `/ocr-cccd*`, `/ocr-dkkd`.
- **Schema phẳng theo định dạng `src/schemas/invoice.py`:**
  - Ngày dùng `TradeDate`: LLM trả `YYYY-MM-DD`, API trả `dd/MM/yyyy`.
  - Số dùng `TradeNumber` (float); đơn vị để ở field riêng nếu sheet có (ví dụ `weightUnit`).
  - Chuỗi dùng `TradeText`.
  - Không dùng object lồng nhau, trừ `itemList`.
- **Mọi dòng có cột F = "Lặp" nằm trong `itemList: List[<Doc>Item]`**, theo cách làm của `Invoice.itemList`. Field của item **dùng lại tên của `InvoiceItem`** khi cùng nghĩa (`productCode, productName, unit, quantity, unitPrice, amount`); field khác đặt camelCase. Mọi dòng không lặp là field ở cấp gốc.
- Tên field gốc: camelCase từ cột B. Các trường đối chiếu chéo **phải** viết đúng: `invoiceNo, invoiceDate, lcNo, lcDate, blNo, portOfLoading, portOfDischarge, vesselName, voyageNo, currency, totalAmount, grossWeight, netWeight, weightUnit, hsCode, containerNo, sealNo, placeOfIssue`. Riêng Commercial invoice dùng lại tên của `Invoice` cho các trường trùng nghĩa (`invoiceID, invoiceDate, sellerName, sellerAddress, buyerName, buyerAddress, currency, totalAmount, invoiceTotalInWord, itemList`).
- Mỗi field khai báo bằng `tf(excel="<cột B nguyên văn>", required=<cột E == Y>, hint="<gợi ý cho prompt>")`. VAT là ngoại lệ: dùng `Invoice` nguyên trạng, và bắt buộc khai báo qua `DocSpec.required_paths`.
- Response envelope (từ `extract_document`):
  `{filename, docType, duration_sec, ocr_mode, page_count, raw_text, text_sources, data, validation{missingRequired[], warnings[]}, extraction_method, fallback_reason, llm, timings, error?, warning?}`.
  Khi `per_page=True` và có hơn 1 trang: `data`, `validation`, `extraction_metadata` là list theo trang.
- Trường không có trên chứng từ, hoặc có nhãn nhưng trống, phải trả `null`. Trường bắt buộc mà null thì nằm trong `validation.missingRequired`. Không trả HTTP lỗi trong trường hợp này.
- VAT và Commercial chạy theo từng trang (`per_page=True`, `with_header_zoom=True`), giống `/ocr-invoice`. 5 loại còn lại: mỗi file là 1 chứng từ, các trang ghép bằng `--- PAGE N ---`.
- Regex fallback chỉ dùng cho 2 API hóa đơn. 5 API còn lại: LLM lỗi thì `data=null`, `extraction_method="failed"`.
- Prompt: `build_system_prompt(TITLE, Model, DOC_RULES)` ≤ 8.000 ký tự (trừ VAT); `DOC_RULES` chỉ chứa quy tắc riêng của loại chứng từ đó.
- **Hoãn:** kiểm tra chữ ký số PDF (AUTHENTICATION). Các schema **không** có 4 trường auth. Đồng bộ Excel bỏ qua phần AUTHENTICATION.

## Review Focus

1. **FE chọn sai loại:** vẫn trích xuất, nhưng `validation.warnings` có `DOC_TYPE_MISMATCH: expected …, title looks like …`. Test ở core (đã có).
2. **Nhãn có nhưng giá trị trống** (BOE `No:` và `Place:`; PL `Packing list No:`): field là `null` và có trong `missingRequired`. Test ở Task 7 và Task 9.
3. **Định dạng số:** VAT dùng số VN (`69.000` = 69000); chứng từ quốc tế dùng `6,350.000KGS` = 6350.0 và `324.648` = 324.648. Test ở core (`parse_amount`) và ở Task 5.
4. **Ngày dị dạng:** `261013`, `03JAN2025`, `9/Jun/2026`, `28 Apr, 2012`; ngày mơ hồ `09/05/2025` trả `null`. Test ở core (đã có).
5. **Ngày của chữ ký số chồng lên nội dung** (C/O: `Signed Date 21/10/2026` ≠ `DATE: 20 Oct 2026`): `certificateDate` phải là 20/10/2026. Test ở Task 10.

---

## Task 1–3: Core — ✅ ĐÃ XONG (65 test pass)

Đây là hợp đồng giao diện cho Task 5–11. **Agent loại chứng từ không được sửa các file này.** Cần thay đổi gì ở core thì ghi vào báo cáo.

| File | Nội dung |
|---|---|
| `src/trade/core/types.py` | `TradeDate`, `TradeNumber`, `TradeText`, `parse_amount(v) -> float|None` (định dạng quốc tế), `parse_trade_date(v) -> date|None`, `clean_text(v)` |
| `src/trade/core/fields.py` | `tf(excel: str, *, required=False, hint="")` |
| `src/trade/core/schema_meta.py` | `iter_fields(model, all_fields=False)`, `excel_names(model)`, `missing_required(obj, required_paths=())`, `list_item_model(field)` |
| `src/trade/core/prompting.py` | `COMMON_RULES`, `build_system_prompt(doc_title, model, doc_rules) -> str` |
| `src/trade/core/spec.py` | `DocSpec(doc_type, path, summary, model, system_prompt, title_markers, validators=(), max_tokens, per_page=False, with_header_zoom=False, extractor=None, required_paths=())`, `register(spec)`, `REGISTRY` |
| `src/trade/core/pipeline.py` | `extract_document(file_path, filename, spec, ocr_mode, pages, per_file_timeout) -> dict`, `llm_extract(spec, text, zoom_text="") -> (model|None, meta)`, `doc_type_warning(raw_text, spec)` |
| `src/api/routes/trade.py` | tự import mọi package trong `src/trade/doctypes/` và tạo 1 route cho mỗi spec trong `REGISTRY` |
| `src/extractors/llm_extractor.py`, `src/services/invoice.py` | thêm tham số `system_prompt=None` cho `extract_invoice_llm` / `process_invoice_page` (mặc định giữ nguyên hành vi cũ); thêm `regex_extract(raw_text, zoom_text="") -> Invoice` |
| `src/config.py` | `USE_PDF_TEXT_LAYER_TRADE` (mặc định bật), `TRADE_LLM_MAX_TOKENS` (6144) |
| `tests/trade/conftest.py` | fixture `fake_ocr(page_texts, zoom=None, timed_out=False)`, `fake_llm(payload_or_None)` (trả spy có `.calls`) |
| `tests/trade/trade_helpers.py` | `assert_schema_matches_sheet(model, sheet, *, by_path=False, required_paths=())`, `sheet_rows(sheet)` |
| `tests/trade/fixtures/<code>.txt` | Văn bản OCR chép lại từ 7 ảnh mẫu |

## Task 4: Xác thực chữ ký số PDF — ⏸ HOÃN (theo yêu cầu người dùng)

---

## Task 5–11: Mỗi loại chứng từ một task, cùng khuôn — ✅ ĐÃ XONG (coordinator PASS cả 7, 185 test pass)

**Mỗi agent chỉ được tạo hoặc sửa các file sau:**
- `src/trade/doctypes/<code>/__init__.py`: `SPEC = register(DocSpec(...))`
- `src/trade/doctypes/<code>/schema.py`: `<Doc>(BaseModel)` + `<Doc>Item(BaseModel)` nếu sheet có dòng "Lặp" (VAT không có file này)
- `src/trade/doctypes/<code>/prompt.py`: `TITLE`, `DOC_RULES`, `SYSTEM_PROMPT`
- `src/trade/doctypes/<code>/validators.py`: các hàm `(obj) -> list[str]` trả về mã warning
- `tests/trade/test_<code>.py`

**Test bắt buộc trong `tests/trade/test_<code>.py`:**
- (a) `assert_schema_matches_sheet(<Doc>, "<SHEET>")`.
- (b) Chạy end-to-end bằng `fake_ocr([fixture text])` và `fake_llm(<JSON đúng như LLM tốt sẽ trả cho fixture>)` gọi `extract_document(...)`; assert các giá trị liệt kê dưới đây, `missingRequired`, và `warnings`.
- (c) Test cho từng validator, cả trường hợp đúng và sai.
- (d) `len(SYSTEM_PROMPT) <= 8000` (trừ VAT); prompt có chứa `COMMON_RULES` và các marker tiêu đề.
- (e) Route: `TestClient(app).post(SPEC.path)` trả 422 khi thiếu file, với `app` lấy từ `src.api_server`.
- (f) LLM lỗi (`fake_llm(None)`) thì response vẫn đúng khuôn.

**Lệnh kiểm chứng:** `python3 -m pytest tests/trade -q`, phải pass toàn bộ, kể cả test của core.

Danh sách 4 bước cho mỗi task: viết test (FAIL) → implement → `pytest` (PASS) → tự review theo checklist ở mục "Điều phối". **Không commit** (người dùng tự commit).

#### Task 5: VAT Invoice — `vat_invoice`, sheet `INV_VAT`, `/trade/vat-invoice`
- `model=Invoice` (`src/schemas/invoice.py`), không tạo schema mới, không sửa `Invoice`. `per_page=True`, `with_header_zoom=True`.
- `required_paths` = các dòng có E = Y của sheet: `invoiceID, currency, invoiceDate, invoiceSerial, sellerName, sellerTaxCode, sellerAddress, preTaxPrice, taxAmount, totalAmount, itemList[].productName, itemList[].amount`. Test (a): `assert_schema_matches_sheet(Invoice, "INV_VAT", by_path=True, required_paths=SPEC.required_paths)`.
- `extractor = lambda text, zoom: process_invoice_page(text, zoom, page_label="vat", system_prompt=VAT_SYSTEM_PROMPT)`. Dùng lại InvoiceValidator và regex fallback có sẵn.
- `VAT_SYSTEM_PROMPT`: chép `llm_extractor.SYSTEM_PROMPT` rồi **bỏ mọi nhánh của Commercial/L-C**: rule 4b (MM/DD), fallback ngày theo Sailing/L/C ở rule 4, đoạn L/C claim ở rule 8, nhãn Shipper/Consignee/Applicant/Beneficiary ở rule 5–6, ví dụ USD/EUR. Giữ nguyên rule 15 (số VN), 17, 18, 20, 21, 22 và khung JSON. Prompt phải ngắn hơn `SYSTEM_PROMPT`.
- `title_markers=("HÓA ĐƠN GIÁ TRỊ GIA TĂNG", "VAT INVOICE", "MÃ CQT")`.
- Validators: `VAT_TOTAL_MISMATCH` (|preTaxPrice + taxAmount − totalAmount| > 1); `TAX_CODE_FORMAT` (sellerTaxCode khác dạng `^\d{10}(-\d{3})?$` hoặc 13 chữ số).
- Test (b) với `vat_invoice.txt`: `invoiceID=="00001104"`, `invoiceFormNo=="1"`, `invoiceSerial=="C26MBK"`, ngày trong JSON là `"27/02/2026"`, `sellerTaxCode=="0104850587"`, `preTaxPrice==69000`, `taxAmount==6900`, `totalAmount==75900`, `taxPercent=="10%"`, `itemList[0].payment==75900`, `warnings==[]`. Thêm test: LLM trả `"preTaxPrice": "69.000"` thì kết quả cuối là 69000 (Review Focus 3); LLM lỗi thì `extraction_method=="regex_fallback"`.

#### Task 6: Commercial Invoice — `commercial_invoice`, sheet `INV`, `/trade/commercial-invoice`
- `CommercialInvoice` + `CommercialInvoiceItem`, dùng lại tên của `Invoice`/`InvoiceItem` cho các trường trùng nghĩa (xem Global Constraints). `per_page=True`, `with_header_zoom=True`.
- `extractor`: gọi `llm_extract(SPEC, text, zoom)`. Nếu thất bại thì gọi `regex_extract(text, zoom)` và ánh xạ các field trùng của `Invoice` sang `CommercialInvoice`, với `meta["extraction_method"]="regex_fallback"` và giữ `fallback_reason`.
- `DOC_RULES`: lấy từ các nhánh Commercial của `SYSTEM_PROMPT` hiện có: rule 4b (ngày số dạng MM/DD), rule 4 fallback ngày (Sailing on about → L/C date), rule 8 (L/C claim amount), nhãn bên bán/bên mua ở rule 5–6, rule 2 (invoice ID), rule 14. Thêm: mã Incoterms (EXW, FCA, FAS, FOB, CFR, CIF, CPT, CIP, DAP, DPU, DDP) tách khỏi địa điểm; `Carrier "ARAYA BHUM 02624W"` → `vesselName="ARAYA BHUM"`, `voyageNo="02624W"`; khối "assigned to … bank" điền vào các trường ngân hàng thụ hưởng.
- `title_markers=("COMMERCIAL INVOICE", "PROFORMA INVOICE")`.
- Validators: `LINE_AMOUNT_MISMATCH` (|qty×price − amount| > max(1, 0,1% amount)); `TOTAL_AMOUNT_MISMATCH` (tổng amount các dòng ≠ totalAmount); `TOTAL_QTY_MISMATCH`.
- Test (b) với `commercial_invoice.txt`: `invoiceID=="ABHYJTS-2606-01"`, `invoiceDate==date(2026,6,9)`, `incoterms=="EXW"`, `currency=="USD"`, `totalAmount==160941.5`, `len(itemList)==2`, `itemList[0].amount==128860.88`, `vesselName=="ARAYA BHUM"`, `voyageNo=="02624W"`, `sailingOnOrAbout==date(2026,6,16)`, beneficiary SWIFT `"ICBVVNVX681"`, `portOfDischarge is None` và có trong `missingRequired`, `warnings==[]`. Thêm test: LLM lỗi thì kết quả lấy từ regex fallback (`extraction_method=="regex_fallback"`).

#### Task 7: Bill of Exchange — `bill_of_exchange`, sheet `BOE`, `/trade/bill-of-exchange`
- `title_markers=("BILL OF EXCHANGE", "HỐI PHIẾU")`.
- `DOC_RULES`: `tenorDays` lấy từ "At 90 DAYS…" (AT SIGHT → 0); set là `FIRST`/`SECOND`; "Issued by XXXX" = SWIFT của ngân hàng phát hành; "To: XXXX" = SWIFT của drawee, các dòng sau là tên và địa chỉ; khối không nhãn ở cột phải là drawer; `No:` hoặc `Place:` trống thì null (không lấy giá trị `Date`).
- Validators: `AMOUNT_WORDS_MISMATCH`: tự viết bộ đọc số tiền bằng chữ tiếng Anh trong `validators.py` (tới hàng triệu, có "AND CENTS/… /100"). Chỉ so khi cả hai phía có giá trị.
- Test (b) với `bill_of_exchange.txt`: `draftNo is None`, `placeOfIssue is None`, cả hai có trong `missingRequired`; `draftDate==date(2026,2,10)`, `amountInFigures==2.0`, `currency=="USD"`, `tenorDays==90`, `lcNo=="0006NMLC0051226"`, `lcDate==date(2025,8,14)`, `issuingBankSwift=="ICICINBBCTS"`, `draweeSwift=="ICICINBB006"`, `drawerName=="EUROPEAN PLASTIC JOINT"`. Validator: `("US DOLLARS TWO ONLY", 2.0)` → [], `("US DOLLARS TWO ONLY", 3.0)` → `["AMOUNT_WORDS_MISMATCH"]`, `("ONE HUNDRED TWENTY THREE THOUSAND AND CENTS FIFTY", 123000.5)` → [].

#### Task 8: Bill of Lading — `bill_of_lading`, sheet `BL`, `/trade/bill-of-lading`
- `itemList` là các dòng container (Container No., Seal No., Container type, Packages / Gross weight / Measurement per container). `Shipper`, `Consignee`, `Notify party` là một field text mỗi trường, đúng như sheet.
- `title_markers=("BILL OF LADING", "SEA WAYBILL")`.
- `DOC_RULES`: dòng `CONT / TYPE / SEAL / PKGS / GW / CBM` → 1 item; ô Pre-carriage by / Place of receipt trống thì null, không lấy giá trị của Ocean Vessel hay Port of Loading; "Ocean Vessel / Voy. No." tách thành `vesselName` + `voyageNo`; "THREE(3)" → 3.
- Validators: `CONTAINER_WEIGHT_MISMATCH` (tổng GW các item ≠ grossWeight, khi cả hai có giá trị); `CONTAINER_NO_CHECK_DIGIT` (ISO 6346).
- Test (b) với `bill_of_lading.txt`: `blNo=="JWFEM24120648"`, `vesselName=="CA NAGOYA"`, `voyageNo=="2451W"`, `preCarriageBy is None`, `placeOfReceipt is None`, `itemList[0].containerNo=="BEAU6340730"`, `sealNo=="U612888"`, `containerType=="40'HQ"`, `grossWeight==6350.0`, `weightUnit=="KGS"`, `numberOfOriginals==3`, `placeOfIssue=="SHENZHEN,CHINA"`, `dateOfIssue==date(2025,1,3)`, `shippedOnBoardDate==date(2025,1,3)`, `warnings==[]`. Validator: `BEAU6340730` hợp lệ, `BEAU6340731` → `CONTAINER_NO_CHECK_DIGIT`.

#### Task 9: Packing List — `packing_list`, sheet `PL`, `/trade/packing-list`
- `title_markers=("PACKING LIST", "PACKING/WEIGHT LIST")`.
- `DOC_RULES`: `BENEFICIARY` → bên bán, `APPLICANT` → bên mua; tên công ty xuống nhiều dòng phải ghép lại (địa chỉ bắt đầu từ số nhà); quy cách đóng gói, dung sai, đơn giá, số lượng nằm trong ô mô tả thì tách ra field riêng; `Packing list No:` trống thì null.
- Validators: `TOTAL_GW_MISMATCH`, `TOTAL_NW_MISMATCH`, `TOTAL_PACKAGES_MISMATCH` (tổng các dòng ≠ Total; chỉ kiểm tra khi cả hai phía có giá trị).
- Test (b) với `packing_list.txt`: `packingListNo is None` và có trong `missingRequired`; `packingListDate==date(2025,11,25)`; `sellerName=="HANOI TEXTILE AND GARMENT JOINT STOCK CORPORATION"`; `buyerName=="NAKAYAMA SHOJI CO LTD"`; `quantityTolerance` chứa `"10 PERCENTAGE"`; `itemList[0].quantity==18370.8`; `itemList[0].unit=="KGS"`; `itemList[0].unitPrice==2.7`; `warnings==[]`.

#### Task 10: Certificate of Origin — `certificate_of_origin`, sheet `CO`, `/trade/certificate-of-origin`
- `title_markers=("CERTIFICATE OF ORIGIN", "FORM E", "FORM D", "FORM AK")`.
- `DOC_RULES`: `countryOfOrigin` lấy từ câu "ORIGIN … IS <COUNTRY>" hoặc ô xuất xứ; **bỏ qua chữ của khung chữ ký số** (Người ký / Signed by / Signed Date / Ngày ký / Certificate Authority) khi điền ngày và tên; C/O tự cấp thì exporter lấy từ letterhead; ô 9 là trọng lượng (KGS/MTS) thì điền `grossWeight` và để `quantity` null.
- Validators: `MISSING_ORIGIN` (`countryOfOrigin` null).
- Test (b) với `certificate_of_origin.txt`: `certificateDate==date(2026,10,20)` (Review Focus 5), `countryOfOrigin=="VIETNAM"`, `exporterName=="KC HA TINH CORPORATION JOINT STOCK COMPANY"`, `lcNo=="TCXM870312"`, `lcDate==date(2026,10,13)`, `blNo=="279126491"`, `vesselName=="NORTHERN GUARD 642S"`, `itemList[0].grossWeight==324.648`, `itemList[0].netWeight==324.0`, `itemList[0].weightUnit=="MTS"`, `itemList[0].quantity is None`, `itemList[0].numberOfPackages==6480`, `certificateNo` có trong `missingRequired`.

#### Task 11: Beneficiary Certificate — `beneficiary_certificate`, sheet `BEN`, `/trade/beneficiary-certificate`
- `title_markers=("BENEFICIARY'S CERTIFICATE", "BENEFICIARY CERTIFICATE")`.
- `DOC_RULES`: mỗi cặp "LABEL NO.<value>" nằm ngoài schema (LCA FORM NO, IRC NO, TIN NO, VAT RGT NO, …) là 1 item trong `itemList`; `certifiedStatement` lấy nguyên văn đoạn "WE … CERTIFY …"; nơi và ngày trên dòng "Ho Chi Minh City, 28 Apr, 2012" tách thành `placeOfIssue` và `certificateDate`.
- Validators: không có.
- Test (b) với `beneficiary_certificate.txt`: `certificateNo=="D-28/04/2012"`, `certificateDate==date(2012,4,28)`, `placeOfIssue=="Ho Chi Minh City"`, `lcNo=="175112010110"`, `lcDate==date(2012,3,27)`, `netWeight==2000.0`, `grossWeight==2040.0`, `weightUnit=="KGS"`, `hsCode=="2106.90.90"`, `len(itemList)==4`.

---

## Điều phối (multi-agent)

- 7 agent chạy song song, mỗi agent làm 1 task trong Task 5–11. Mỗi agent tự viết test, chạy `pytest tests/trade -q`, tự review theo checklist dưới đây, rồi trả báo cáo: các file đã tạo, kết quả test, và các điểm còn nghi ngờ.
- Sau đó **1 agent điều phối** review lần lượt cả 7 API theo cùng checklist. Agent này chạy lại toàn bộ test, kiểm tra `/openapi.json` có đủ 7 path, sửa lỗi ngay trong thư mục doctype nếu cần, và đưa kết luận PASS/FAIL cho từng API.
- **Checklist review:**
  1. Schema khớp sheet: test (a) pass; tên trường đối chiếu chéo đúng Global Constraints; trường lặp nằm trong `itemList`.
  2. Prompt: chỉ chứa quy tắc của đúng loại đó; không có quy tắc của loại khác; ≤ 8.000 ký tự (trừ VAT).
  3. Test (b) assert đúng các giá trị lấy từ fixture, `missingRequired` và `warnings`.
  4. Validator có test cho cả trường hợp đúng và sai; không raise khi field là None.
  5. Không sửa file nào ngoài danh sách được phép; `/ocr-invoice` không đổi hành vi.

## Task 12: Mask PII theo cột "Xử lý" — chờ BA trả lời câu hỏi mở 3
## Task 13: Eval chất lượng trên mẫu thật — chạy trên VM `acgpu-vm` với FPT key thật, sau khi Task 5–11 xong
## Task 14: Tài liệu cho FE (`docs/trade-api.md`), Postman, deploy, `graphify update .`

## Câu hỏi mở (BA/BIDV)

1. Chốt các trường xanh/cam của v4; sheet INV_VAT (schema Invoice) có nằm trong phạm vi Tradelink không.
2. "Bắt buộc = Y" nghĩa là bắt buộc trên chứng từ hay bắt buộc API phải trả về? (BOE No/Place trống; PL số PL và GW trống; INV không có Port of discharge; C/O tự cấp không có số C/O.)
3. Mask áp dụng cho response trả Tradelink hay cho dữ liệu gửi lên LLM?
4. C/O ô 9 Quantity / Gross weight: không tách cứng, xử lý theo Task 10.
5. Ngưỡng độ chính xác để nghiệm thu.
