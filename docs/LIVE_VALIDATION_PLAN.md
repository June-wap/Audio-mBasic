# AI Story Factory V1.1 — Kế hoạch Nghiệm thu LIVE (`LIVE_VALIDATION_PLAN`)

- **Phiên bản áp dụng:** V1.1 Audio-Only (Milestone 06 — sau khi nghiệm thu Offline Release Candidate Phase 8)
- **Nguyên tắc bắt buộc:** Chỉ thực hiện khi **Project Owner trực tiếp phê duyệt** và tự nhập API key vào **Windows Credential Manager** qua giao diện LocalWeb (`http://127.0.0.1:<port>`). Không bao giờ lưu key trong Git, `.env`, SQLite, log hoặc trình duyệt.

---

## 1. Phạm vi Provider & Ngân sách tối đa đề xuất

| Giai đoạn | Provider | Mục đích kiểm thử | Số request dự kiến | Ngân sách trần tối đa |
|---|---|---|---|---|
| **L1 — AI Smoke Test** | **OpenAI** (`gpt-4o-mini` / model PO chọn) | Kiểm tra kết nối `/providers/test`, 1 lượt văn bản ngắn (`max_tokens=64`, `single_attempt=true`), 1 lượt JSON schema ngắn | 3 requests | **$0.10** |
| **L2 — AI Smoke Test** | **Google Gemini** (`gemini-2.5-flash` / model PO chọn) | Kiểm tra kết nối `/providers/test` (phân trang tối đa 10 trang), 1 lượt văn bản ngắn, 1 lượt JSON schema ngắn | 3 requests | **$0.10** |
| **L3 — Story & Quality LIVE** | OpenAI hoặc Gemini | Sinh 1 truyện LIVE 30 phút đầy đủ (P01–P08 + P09–P11 + Approval Gate), xác nhận consent tường minh từng bước | ~15–20 requests | **$1.00** |
| **L4 — OpenAI TTS Smoke** | **OpenAI TTS** (`gpt-4o-mini-tts` / `tts-1`) | Tổng hợp 1 Audio LIVE cho kịch bản LIVE đã duyệt ở L3 (hoặc 1 chương mẫu), kiểm tra MP3 + SRT/ASS + FFprobe | ~10–40 segments | **$0.50** |
| **L5 — Google Cloud TTS Smoke** | **Google Cloud TTS** (`vi-VN-Neural2` / `Wavenet`) | Tổng hợp 1 Audio LIVE với Voice Profile Google Cloud TTS, kiểm tra MP3 + SRT/ASS + cache key v2 | ~10–40 segments | **$0.50** |
| **L6 — ASF-027 Reader Study** | OpenAI / Gemini (chỉ tạo khi PO duyệt ngân sách riêng) | Chuẩn bị 15 kịch bản thật thuộc 5 nhóm thể loại để đánh giá độ chính xác bộ so trùng | ~225–300 requests | **$10.00 – $15.00** *(duyệt riêng)* |

**Tổng trần pha Smoke L1–L5:** **$2.20 USD** (mọi provider cài đặt trần cứng trong SQLite + `PersistentBudgetGuard` trước khi chạy).

---

## 2. Điều kiện dừng bắt buộc (Hard Stop Conditions)

Dừng ngay lập tức phiên LIVE Validation nếu xảy ra bất kỳ điều kiện nào sau đây:
1. **Vượt ngân sách (`overrun > 0` hoặc `exposure > budget`):** Backend tự chặn lượt gửi mới; không tăng hạn mức trước khi kiểm tra hóa đơn.
2. **Phát sinh `unknown` usage chưa đối soát (`unresolved > 0`):** Dừng mọi lượt gửi LIVE mới trên provider đó cho đến khi đối soát hóa đơn thật.
3. **Lỗi xác thực (`401` / `403` từ provider) hoặc `429` liên tiếp:** Không tăng retry; kiểm tra trạng thái key & quota tại trang quản trị nhà cung cấp.
4. **Phát hiện rò rỉ secret:** Nếu thấy bất kỳ chuỗi `sk-`, `AIza` hay header xác thực trong log, manifest, DB hay UI → dừng ngay và thu hồi khóa tại nhà cung cấp.
5. **Chệch trạng thái MOCK/LIVE (`mode_mismatch`):** Nếu kịch bản MOCK lọt qua cổng vào Audio LIVE (phải luôn bị chặn `409 mode_mismatch`) → dừng ngay và coi là lỗi P0.

---

## 3. Kiểm soát `unknown` usage & Quy trình đối chiếu hóa đơn

1. **Cơ chế dự trù (Reservation Hold):** Trước mọi request LIVE, AI Gateway & `PersistentBudgetGuard` giữ chỗ khoản chi phí ước tính tối đa (`initial_hold` / `reserved`) bằng giao dịch ngắn `BEGIN IMMEDIATE` (không giữ khóa SQLite khi gọi mạng).
2. **Xử lý lỗi không xác định kết quả (`timeout`, mất mạng giữa chừng):** Bản ghi được đánh dấu `status = "unknown:*"` và **giữ nguyên khoản `reserved`** để chặn vượt ngân sách. Giao diện tuyệt đối hiển thị `UNKNOWN` (không bao giờ hiển thị `0 USD`).
3. **Quy trình đối chiếu hóa đơn:**
   - Mở trang billing của nhà cung cấp (OpenAI Usage / Google Cloud Billing).
   - Tra cứu đúng khung giờ & model của `attempt_id` đang ở trạng thái `unknown`.
   - Tại trang **Chi phí & Ngân sách** (`CostBudgetPage`) hoặc **Nhà cung cấp AI** (`ProvidersPage`), bấm nút **Đối soát** → nhập chi phí thực tế (USD, tối đa 6 chữ số thập phân) → xác nhận gửi `POST /api/v1/usage/reconcile`.
   - Backend cập nhật `cost_microusd`, giải phóng `reserved = 0`, chuyển trạng thái `reconciled:*` và cập nhật lại số dư ngân sách thực.
4. **Dọn dẹp khóa sau kiểm thử (nếu không dùng tiếp):** Bấm **Xóa khóa** (`POST /api/v1/providers/delete-key`) để xóa credential khỏi Windows Credential Manager và tự động tắt provider.

---

## 4. Kế hoạch đánh giá 15 truyện thật (`ASF-027`)

Thực hiện theo đúng quy trình đã đóng gói bởi Agent A tại `tests/story_evaluation.py` và `docs/agents/STORY_QUALITY_INTEGRATION_HANDOFF.md`:
1. Chạy lệnh tạo phiếu dữ liệu ngoài Git:
   ```powershell
   .\.venv\Scripts\python.exe -m tests.story_evaluation prepare
   ```
   Tệp sinh ra tại `outputs/ASF-027/readers.json` (bị `.gitignore` bỏ qua).
2. Điền đủ 15 vị trí thuộc 5 nhóm (**Trọng sinh, Xuyên không, Linh dị/quy tắc, Tu tiên, Mạt thế**), mỗi nhóm gồm:
   - `A`: Bản gốc.
   - `B`: Cùng thể loại & trope nhưng cốt truyện khác (`distinct`).
   - `C`: Diễn đạt lại từ `A` (`duplicate`).
3. Che vai trò A/B/C và điểm máy; 2 người đọc độc lập gắn nhãn `duplicate` hoặc `distinct` cho 15 cặp (chỉ ghi `adjudication` khi bất đồng).
4. Chạy chấm điểm độ chính xác bộ so trùng hiện hành:
   ```powershell
   .\.venv\Scripts\python.exe -m tests.story_evaluation score
   ```
   Đo `TP, TN, FP, FN, FPR, FNR` tách riêng khỏi 10 đối chứng chép nguyên/chuẩn hóa. Chỉ điều chỉnh ngưỡng khi có bằng chứng thống kê từ dữ liệu thật.
