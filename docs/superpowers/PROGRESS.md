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
