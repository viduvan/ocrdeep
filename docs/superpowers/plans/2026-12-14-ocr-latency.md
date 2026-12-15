# OCR latency: kế hoạch và kết quả

**Mục tiêu:** đưa thời gian xử lý mỗi hóa đơn xuống 10–13s, chạy được nhiều request song song, và giữ nguyên chất lượng OCR.
**Đầu vào:** chủ yếu là PDF điện tử (hóa đơn, ĐKKD); một phần là ảnh hoặc bản scan.
**Branch:** `perf/ocr-latency`

## Task

- [x] **1. Dùng text layer của PDF.** Thêm `src/utils/pdf_text.py`. Text layer chỉ được dùng khi qua đủ các kiểm tra: độ dài tối thiểu `PDF_TEXT_MIN_CHARS`, không có text ẩn (render mode 3), không lỗi mã hóa TCVN3/VNI. Commit `f9113e6`.
- [x] **2. OCR trang và vùng header song song.** Dùng `OCR_POOL`/`LLM_POOL` trong `src/services/ocr.py`. Commit `f9113e6`.
- [x] **3. Render ảnh trực tiếp ở `TARGET_LONGEST_IMAGE_DIM`=1536.** Commit `f9113e6`.
- [x] **4. Logging, lọc log `/health`, timeout và retry cho FPT, giới hạn TPM/RPM.** Commit `1f9985d`.
- [x] **5. Gắn nhãn nguồn kết quả trong log `[RESULT]`:** FPT LLM hay regex fallback, kèm lý do. Commit `1f9985d`.
- [x] **6. Refactor `src/`.** Tách thành api/services/clients, xóa code chết, bỏ comment thừa. Commit `98214d5`.
- [x] **7. Deploy lên VM `acgpu-vm`** (2026-12-14).
- [ ] **8. Push và tạo PR vào `main`.**
- [ ] **9. Rút gọn prompt FPT.** Prompt hóa đơn khoảng 13k ký tự; prompt ĐKKD khoảng 10,5k ký tự.
- [ ] **10. Tăng tốc đường scan.** Hướng thử: giảm kích thước ảnh hoặc giảm `max_tokens`. Chưa đánh giá ảnh hưởng tới chất lượng.

## Cách kiểm chứng

- Golden snapshot nằm ở `golden.py` trong scratchpad của phiên trước. Script mock FPT, chạy toàn bộ fixture, rồi so JSON trước và sau khi thay đổi.
- Benchmark trên VM: gửi request bằng Postman hoặc `load_test.py`, rồi lấy thời gian từng bước từ các dòng `[RESULT]` trong log.
