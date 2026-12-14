# AI Story Factory V1.1 — Kế hoạch Nghiệm thu LIVE (`LIVE_VALIDATION_PLAN`)

- **Phiên bản áp dụng:** V1.1 Audio-Only (Milestone 06 — sau khi nghiệm thu Offline Release Candidate Phase 8)
- **Nguyên tắc bắt buộc:** Chỉ thực hiện khi **Project Owner trực tiếp phê duyệt** và tự nhập API key vào **Windows Credential Manager** qua giao diện LocalWeb (`http://127.0.0.1:<port>`). Không lưu key trong Git, `.env`, SQLite, log hoặc trình duyệt.

---

## 1. Phân tích số lượng Request theo Pipeline thực tế (từ mã nguồn V1.1)

Khác với ước lượng sơ bộ, pipeline thực tế trong `backend/app/story/` và `backend/app/audio/` tiêu thụ số lượng request xác định theo số chương (`N_ch`) và số segment TTS (`N_seg`):

| Giai đoạn | Công thức request thực tế | Truyện 30 phút (`7` chương) | Truyện 45 phút (`10` chương) | Truyện 60 phút (`14` chương) |
|---|---|---|---|---|
| **Story Engine (P01–P08)** | `5 + 3 × N_ch` (P01..P05 = 5; mỗi chương P06+P07+P08 = 3) | **26 requests** | **35 requests** | **47 requests** |
| **Quality Check (P09–P10)** | `N_ch + 2` (mỗi chương + tổng thể) | **9 requests** | **12 requests** | **16 requests** |
| **Rewrite có giới hạn (P11, tối đa 2 vòng)** | `0` (nếu đạt ngay) đến `~10–20` (sửa 1–2 chương + re-check × 2 vòng) | **0 – 20 requests** | **0 – 24 requests** | **0 – 30 requests** |
| **Tổng AI LLM Requests / 1 truyện** | `(5 + 3×N_ch) + (N_ch + 2) + rewrite` | **35 – 55 requests** | **47 – 71 requests** | **63 – 93 requests** |
| **Audio / TTS Segments** | ~`230` đơn vị/phút (~`35k–45k` ký tự cho 30p), chia chunk an toàn | **~250 – 320 segments** *(đo thật: 300)* | **~380 – 480 segments** | **~500 – 640 segments** |

---

## 2. Đơn giá tham khảo & Ước tính chi phí theo Model (1 truyện 30 phút LIVE)

*(Đơn giá tham khảo theo bảng giá công bố; Project Owner nhập đơn giá chính xác hiện hành tại `ProvidersPage` trước khi chạy LIVE để AI Gateway tính dự trù sát thực tế)*

| Loại | Provider / Model | Đơn giá tham khảo | Khối lượng ước tính (1 truyện 30p, kể cả rewrite) | Chi phí ước tính / 1 truyện 30p |
|---|---|---|---|---|
| **LLM** | **OpenAI `gpt-4o-mini`** | `$0.15` / 1M in · `$0.60` / 1M out | ~100k–160k in · ~20k–35k out | **`$0.03 – $0.06`** |
| **LLM** | **OpenAI `gpt-4o`** | `$2.50` / 1M in · `$10.00` / 1M out | ~100k–160k in · ~20k–35k out | **`$0.45 – $0.75`** |
| **LLM** | **Google Gemini `2.5 Flash`** | `$0.15–$0.30` / 1M in · `$0.60–$2.50` / 1M out | ~100k–160k in · ~20k–35k out | **`$0.04 – $0.14`** |
| **TTS** | **OpenAI `tts-1`** | `$15.00` / 1M ký tự | ~35k–45k ký tự tiếng Việt | **`$0.53 – $0.68`** |
| **TTS** | **OpenAI `gpt-4o-mini-tts`** | ~$0.015 / phút audio output | 30 phút audio | **`$0.45 – $0.60`** |
| **TTS** | **Google Cloud `vi-VN-Neural2` / `Wavenet`** | `$16.00` / 1M UTF-8 bytes | ~50k–60k UTF-8 bytes (tiếng Việt có dấu ~1.4x) | **`$0.80 – $0.96`** |

---

## 3. Lộ trình Milestone 06 & Ngân sách trần đề xuất

| Giai đoạn | Provider | Phạm vi thực thi | Số request thực tế dự kiến | Ngân sách trần tối đa |
|---|---|---|---|---|
| **L1 — OpenAI Smoke** | **OpenAI** (`gpt-4o-mini`) | `/providers/test` + 1 lượt text (`max_tokens=64`, `single_attempt=true`) + 1 lượt JSON schema | 3 requests | **$0.10** |
| **L2 — Gemini Smoke** | **Google Gemini** (`gemini-2.5-flash`) | `/providers/test` (≤10 trang) + 1 lượt text + 1 lượt JSON schema | 3 requests | **$0.10** |
| **L3 — 1 Truyện LIVE 30p** | OpenAI (`gpt-4o-mini`) hoặc Gemini (`2.5 Flash`) | Toàn tuyến P01–P08 + P09–P11 (tối đa 2 vòng rewrite) + Approval Gate với consent tường minh | **35 – 55 requests** | **$0.50** *(hoặc **$1.50** nếu dùng `gpt-4o`)* |
| **L4 — OpenAI TTS LIVE** | **OpenAI TTS** (`tts-1` hoặc `gpt-4o-mini-tts`) | Tổng hợp 1 truyện LIVE 30p đã duyệt ở L3 (kiểm tra MP3 + SRT/ASS + FFprobe + cache v2) | **~250 – 320 segments** | **$1.00** |
| **L5 — Google Cloud TTS LIVE** | **Google Cloud TTS** (`vi-VN-Neural2`) | Tổng hợp 1 truyện LIVE 30p (hoặc 2 chương mẫu nếu PO muốn tiết kiệm: ~60 segments / ~$0.25) | **~60 – 320 segments** | **$1.20** *(full 30p)* / **$0.35** *(2 chương mẫu)* |
| **L6 — ASF-027 (15 truyện thật)** | OpenAI (`gpt-4o-mini`) hoặc Gemini (`2.5 Flash`) | 15 kịch bản thật 30p thuộc 5 nhóm thể loại (không cần chạy TTS cho 15 truyện này) | **525 – 825 requests** | **$2.50** *(Flash/mini)* / **$15.00** *(`gpt-4o`, duyệt riêng)* |

- **Tổng trần pha Smoke + 1 truyện Full E2E (L1–L5):** **`$2.90 USD`** (với `gpt-4o-mini` / `Gemini 2.5 Flash` + full 30p cả 2 TTS provider), hoặc **`$2.05 USD`** nếu L5 chỉ chạy 2 chương mẫu Google Cloud TTS.
- **Trần riêng cho L6 (`ASF-027` 15 truyện thật):** Duyệt ngân sách tách biệt sau khi L1–L5 PASS 100%.

---

## 4. Điều kiện dừng bắt buộc (Hard Stop Conditions)

Dừng ngay lập tức phiên LIVE Validation nếu xảy ra bất kỳ điều kiện nào:
1. **Vượt ngân sách (`overrun > 0` hoặc `exposure > budget`):** Backend tự chặn lượt gửi mới; không nới hạn mức trước khi kiểm tra hóa đơn.
2. **Phát sinh `unknown` usage chưa đối soát (`unresolved > 0`):** Dừng mọi lượt gửi LIVE mới trên provider đó cho đến khi hoàn tất đối soát hóa đơn thật.
3. **Lỗi xác thực (`401`/`403`) hoặc `429` liên tiếp:** Không tăng retry; kiểm tra khóa và quota tại trang quản trị nhà cung cấp.
4. **Phát hiện rò rỉ secret:** Thấy bất kỳ chuỗi `sk-`, `AIza`, hoặc header xác thực trong log, manifest, DB hay UI → dừng ngay và thu hồi khóa tại nhà cung cấp.
5. **Vi phạm `mode_mismatch`:** Kịch bản `MOCK` phải luôn bị chặn `409 mode_mismatch` khi cố gửi Audio `LIVE`.

---

## 5. Kiểm soát `unknown` usage & Quy trình đối chiếu hóa đơn

1. **Reservation Hold:** Trước mọi request LIVE, AI Gateway & `PersistentBudgetGuard` giữ chỗ khoản chi phí dự trù (`initial_hold` / `reserved`) trong giao dịch ngắn `BEGIN IMMEDIATE` (không giữ khóa SQLite khi gọi mạng).
2. **Trạng thái `unknown`:** Khi timeout hoặc mất kết nối giữa chừng, bản ghi giữ nguyên `status = "unknown:*"` và khoản `reserved`; UI hiển thị rõ **`UNKNOWN`** (không bao giờ quy đổi thành `0 USD`).
3. **Đối chiếu hóa đơn:**
   - Kiểm tra hóa đơn thực tế trên trang OpenAI / Google Cloud Billing theo khung giờ và model của `attempt_id`.
   - Mở **Chi phí & Ngân sách** (`CostBudgetPage`) hoặc **Nhà cung cấp AI** (`ProvidersPage`) → bấm **Đối soát** → nhập chi phí thực tế (USD, tối đa 6 chữ số thập phân) → xác nhận gửi `POST /api/v1/usage/reconcile`.
   - Backend cập nhật `cost_microusd`, giải phóng `reserved = 0`, đánh dấu `reconciled:*` và cập nhật số dư thực.
4. **Dọn dẹp khóa sau kiểm thử:** Bấm **Xóa khóa** (`POST /api/v1/providers/delete-key`) để xóa credential khỏi Windows Credential Manager và tắt provider.

---

## 6. Quy trình đánh giá 15 truyện thật (`ASF-027`)

Sử dụng bộ công cụ đã tích hợp từ Agent A (`tests/story_evaluation.py`, chi tiết tại `docs/agents/STORY_QUALITY_INTEGRATION_HANDOFF.md`):
1. Tạo phiếu ngoài Git (`outputs/ASF-027/readers.json`):
   ```powershell
   .\.venv\Scripts\python.exe -m tests.story_evaluation prepare
   ```
2. Điền đủ 15 vị trí thuộc 5 nhóm (**Trọng sinh, Xuyên không, Linh dị/quy tắc, Tu tiên, Mạt thế**), mỗi nhóm gồm `A` (gốc), `B` (cùng thể loại/trope, khác cốt truyện), `C` (diễn đạt lại `A`).
3. Che vai trò A/B/C và điểm máy; 2 độc giả gán nhãn độc lập `duplicate` hoặc `distinct` cho 15 cặp (chỉ thêm `adjudication` khi bất đồng).
4. Chạy chấm điểm `TP, TN, FP, FN, FPR, FNR` (tách riêng 10 đối chứng chép nguyên/chuẩn hóa):
   ```powershell
   .\.venv\Scripts\python.exe -m tests.story_evaluation score
   ```
