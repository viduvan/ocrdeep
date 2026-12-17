# Nhật ký tiến độ — OCR service

Nhật ký này ghi lại công việc đã xong, quyết định đã chốt và việc còn lại. Mục mới nhất ghi ở trên cùng.

## Quy trình cập nhật

1. Sau mỗi task: thêm một mục vào **Nhật ký** (ngày, commit, kết quả, cách kiểm chứng).
2. Khi bắt đầu một tính năng mới: viết plan vào `docs/superpowers/plans/YYYY-MM-DD-<ten>.md`, theo skill `superpowers:writing-plans`.
3. Sau khi sửa code: chạy `graphify update .` để graph khớp với code (chỉ phân tích AST, không gọi LLM).
4. Ghi rõ số liệu nào **đã đo** và số liệu nào là **suy luận**.

## Trạng thái hiện tại

| Mục | Giá trị |
|---|---|
| Branch | `perf/ocr-latency` (chưa push, chưa có PR) |
| Commit mới nhất | `98214d5` refactor |
| VM | `acgpu-vm`, `/root/ocr-deep`, A30 24GB, đã deploy cả 2 service (2026-12-14) |
| Model OCR | `allenai/olmOCR-2-7B-1025-FP8` trên vLLM 0.11.2 (W8A16 Marlin) |
| LLM trích xuất | FPT `gemma-4-31B-it`, gói Default 50 RPM / 100k TPM |

## Nhật ký

### 2026-12-15 — Trade API: 7 endpoint xong (Task 5–11), coordinator PASS cả 7
- Workflow `wf_28307c9c-f71`: 7 agent build song song, 1 coordinator review. Coordinator sửa `CommercialInvoiceItem.lineNo` thành Number để khớp Excel.
- Sau review, core sửa thêm: `doc_type_warning` lấy tiêu đề xuất hiện sớm nhất và so khớp nguyên từ (trước đó BOE upload vào API B/L không bị cảnh báo); khung JSON trong prompt bỏ dấu " - " thừa; thêm `finalize_invoice_data` public cho API VAT.
- Kiểm chứng (**đã đo**, local, LLM mock): `pytest tests/trade` 185 pass; app có đủ 7 `/trade/*` và các route `/ocr-*` cũ.
- Còn lại: chất lượng thật chưa đo (cần FPT key, Task 13 trên VM); mask PII (Task 12); tài liệu FE (Task 14); các câu hỏi BA (VND suy từ "đồng", Line No. bắt buộc, S/O No. = Booking No.?, tradeTerm vs incoterms).

### 2026-12-15 — Trade API: core xong, 7 API đang làm song song (multi-agent)
- Quyết định của người dùng: làm API song song trong lúc BA chốt trường; **hoãn** kiểm tra chữ ký số PDF; schema phẳng theo `Invoice`, các dòng lặp nằm trong `itemList`; tách logic VAT/Commercial của `/ocr-invoice` thành 2 API mới.
- Core `src/trade/core/*`, `src/api/routes/trade.py`, `tests/trade/*` (fixture chép từ 7 ảnh mẫu): 65 test pass (**đã đo** local, LLM mock). `/ocr-invoice` giữ hành vi mặc định (test override prompt).
- 2 test `tests/test_dkkd.py::TestSchema` fail từ trước, không liên quan (đã kiểm tra bằng git stash).
- Chưa commit.

### 2026-12-15 — Excel v4 theo review của người dùng
- `FPTIS_Tradelink_Data_Field_List_v4.xlsx` dựng từ v3 người dùng đã sửa: các dòng đã xóa (BL 8 dòng, CO 3 dòng) không thêm lại; AUTHENTICATION trả về 4 trường gốc trên mọi sheet; INV_VAT = schema `Invoice`/`InvoiceItem` hiện có (36 trường); cột K đánh giá khả thi từng trường tách so với ảnh mẫu.
- Plan `plans/2026-12-15-trade-documents-api.md` cập nhật theo v4: auth 4 trường; VAT dùng lại `Invoice` + regex fallback; bỏ các trường đã xóa khỏi Task 8 và Task 10.

### 2026-12-15 — Phân tích trường chứng từ Tradelink + plan API theo loại chứng từ
- Đối chiếu `FPTIS_Tradelink_Data_Field_List_v2.xlsx` với 7 chứng từ mẫu. Tạo `FPTIS_Tradelink_Data_Field_List_v3.xlsx`: thêm trường thiếu (xanh lá), tách trường gộp (cam), thêm sheet mới `INV_VAT`, ghi lý do ở cột J. File này chờ BA/BIDV xác nhận.
- Quyết định (người dùng chốt): **mỗi loại chứng từ có 1 API riêng**, FE chọn loại chứng từ, không tự động phân loại. Hóa đơn tách thành 2 API: VAT invoice và Commercial invoice.
- Plan: `plans/2026-12-15-trade-documents-api.md` (14 task). Chưa bắt đầu code.

### 2026-12-15 — Thiết lập theo dõi tiến độ
- Dựng graph bằng graphify: 3.350 node, 3.939 cạnh, 70 community, nằm trong `graphify-out/` (đã thêm vào gitignore).
- Tạo file nhật ký này và plan `plans/2026-12-14-ocr-latency.md`.
- **Chưa xong:** cài git hook của graphify (tự cập nhật graph sau mỗi commit). Bước này cần người dùng duyệt.

### 2026-12-14 — `98214d5` refactor cấu trúc `src/`
- Tách code thành các phần: `src/api/routes/*`, `src/services/*`, `src/clients/{vllm,fpt}.py`, `src/utils/documents.py`.
- Xóa các module không còn dùng: `vllm_service`, `ocr_worker`, `lang_handler`, `file_handler`, `fpt_limiter`, `_backup_deepseek/`.
- Đổi tên `__int__.py` thành `__init__.py`. Bỏ comment dài dòng.
- Gỡ các package không dùng khỏi requirements: pyside6, markdown, python-docx, lxml.
- **Kiểm chứng:** golden snapshot (1.304 fixture parser và 1.147 case endpoint) cho kết quả giống hệt từng byte trước và sau refactor. Kiểm tra AST cho thấy 19 file chỉ thay đổi comment. Prompt giữ nguyên.
- Đã deploy lên VM. Khi chép code lên VM, các file cũ vẫn có thể còn sót lại. Thư mục `src/ocr_engines/` chỉ có trên VM và chưa rõ nguồn gốc.

### 2026-12-14 — `1f9985d` vận hành: logging, giới hạn FPT, nhãn fallback
- `logging_setup.py`: log ở mức INFO và lọc bỏ log `/health`. Đồng thời tắt access log của vLLM.
- Client FPT: timeout 90s, connect 5s, retry 1 lần. Giới hạn tốc độ bằng token bucket (TPM 90k, RPM 45).
- Mỗi request ghi một dòng `[RESULT]` gồm method, reason (timeout, rate_limit, ...), llm_status và thời gian từng bước. Request phải dùng fallback được log ở mức WARNING.
- `OCR_MAX_PARALLEL=32`, `LLM_MAX_PARALLEL=8`.

### 2026-12-14 — `f9113e6` perf: dùng text layer của PDF và OCR song song
- Với PDF điện tử: đọc text layer bằng PyMuPDF (có kiểm tra text ẩn và lỗi mã hóa TCVN3/VNI), bỏ qua bước VLM.
- OCR các trang song song, render trực tiếp ở 1536px.
- **Đo trên VM:** hóa đơn PDF điện tử giảm từ 24,92s xuống 6,44s. Ảnh scan mất khoảng 17,9s, trong đó OCR chiếm 14,2s.
- **Đo tải đồng thời:** OCR thuần trên GPU mất 13,7s với 1 request, 17,0s với 8 và 32,9s với 16. Với đầu-cuối 10 PDF điện tử (lần chạy 2), p50 là 38s và max 45s.
- **[Suy luận]** Nút thắt khi chạy đồng thời là hàng đợi và rate limit phía FPT (TTFT từng đo được tới 93,9s), không phải GPU.

## Việc còn lại

- [ ] Duyệt và cài `graphify hook install` để graph tự cập nhật sau commit.
- [ ] Push `perf/ocr-latency` và tạo PR vào `main`.
- [ ] Dọn file cũ trên VM. Hỏi người dùng về `src/ocr_engines/`.
- [ ] (Tùy chọn) Rút ngắn prompt FPT (hiện khoảng 4,8k token/hóa đơn) để tăng số hóa đơn xử lý được mỗi phút.
- [ ] (Tùy chọn) Tăng tốc đường scan (OCR 14s/trang).
- [ ] (Tùy chọn) Nâng gói FPT nếu cần hơn khoảng 18 hóa đơn/phút.

## 2026-12-15 — VAT prompt dùng chung build_system_prompt
- `prompting.py`: thêm `common_rules(locale)` ("intl" | "vn"), `build_system_prompt(..., locale=, field_hints=)`. `COMMON_RULES` giữ nguyên; 6 prompt còn lại không đổi (so sánh từng byte).
- `vat_invoice/prompt.py`: TITLE + DOC_RULES (14 rule VAT) + FIELD_HINTS; skeleton sinh từ `Invoice`. 10.902 → 6.556 ký tự. Bỏ `/no_think` (giống 6 loại kia).
- Tests: 187 passed. Chưa đo chất lượng LLM thật (Task 13).
- Thêm `/no_think` vào `_OUTPUT_RULE` (trước dòng IMPORTANT, như prompt legacy) → áp dụng cho cả 7 loại. Test mới kiểm tra mọi spec trong REGISTRY. 188 passed.

## 2026-12-16 — E2E thật trên VM (FPT gemma-4-31B-it), chỉnh prompt 7 loại
- 62 file mẫu từ ~/Documents/OCR (BOE 2, BC 2, CO 3, BL 15, PL 10, CI 16, VAT 14), 4 vòng chạy; deploy = rsync src/trade/ + restart ocr-api-model.
- Sửa prompt: CO (certificateNo từ Reference No., certificateDate fallback box 12, referenceNo, bỏ filler ***), VAT (phone/email/bank chỉ từ khối người bán, "," = thập phân khớp parse_vn_amount, productCode), PL (lineNo, totalPackages, unit vs packingType, giá trị gộp, consignee/vessel), CI (lcNo "Credit Number", shippingMarks, dòng tham chiếu, ô trống = null, hsCode ngoài bảng, consignee "Ship To"), BL (marks, carrier SCAC, signedAs, deliveryAgent, blNo, originals, shipper chỉ từ khối có nhãn); common rule 3 thêm "dotted blanks"; hint authorizedSignatory (PL/CI/BC).
- Còn mở: LLM không ổn định dù temperature=0 (vd TL_139 date 10→18/06); CI per_page tách hóa đơn nhiều trang; nhiều câu hỏi BA (xem báo cáo trong hội thoại).
- Bộ 5 chứng từ KC Hà Tĩnh (BOE/BL/CO/CI/PL, có chữ ký số BIDV):
  - Bug: OCR olmOCR bị cắt ở max_tokens=2048 (B/L 12 container mất phần cuối: Place of issue, originals, carrier). Fix: `TRADE_OCR_MAX_TOKENS=4096` (chỉ /trade/*, legacy giữ 2048) + log cảnh báo khi finish_reason=length (src/clients/vllm.py, src/services/ocr.py, src/config.py, pipeline.py).
  - Prompt: common rule 9 cấm lấy ngày/tên từ khối chữ ký số; BOE drawer ≠ "charged to account of"; PL tách vessel/voyage.
  - Hạn chế OCR (chưa xử lý): olmOCR bỏ letterhead (địa chỉ người bán) và vùng header bị chữ ký số đè (CI No./Date, CO Date); header zoom thử không cải thiện.
- Hồi quy vòng 5 (62 file): không có regression do prompt; khác biệt còn lại là dao động LLM/OCR giữa các lần chạy.
- DEFERRED (2026-12-16, user quyết định): olmOCR bỏ letterhead + vùng header bị chữ ký số đè (địa chỉ người bán CO/CI/PL, CI No./Date, CO Date). Chưa xử lý; header zoom đã thử, không cải thiện.

## 2026-12-16 — Bộ đáp án chuẩn + script đánh giá
- Golden: `~/Documents/OCR/_golden/<endpoint>/*.json` (67 file, 4 loại trừ; ngoài repo vì chứa dữ liệu công ty thật). Soạn bằng 5 agent, đối chiếu ảnh gốc; trường mơ hồ → `uncertain`, trường OCR không đọc được → `ocr_limited`.
- Script: `scripts/eval_trade/run_eval.py` (gọi API N lần), `score.py` (acc / attain / filled / fp / stable theo endpoint và theo field). README trong thư mục.
- Baseline (3 lần, 63 chứng từ): filled 95.1%, attain 99.3%, fp 0.6%, stable 99.6%. Khoảng trống chính là OCR (BL acc 91.4% vs attain 98.2%).
- Sửa sau đo: CO rule 12 certificateDate từ box 12; giữ "SAY" trong amount/packages in words. Đo lại 3 lần: attain BL 98.2→98.3, CO 99.2→99.7, CI 99.1→99.5.
- Câu hỏi BA: docs/superpowers/trade-ba-questions.md (33 câu).
