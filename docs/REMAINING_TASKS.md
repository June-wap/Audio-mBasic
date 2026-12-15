## 15/12/2026 · P07 Story Memory và accounting P08

P07 và accounting P08 đã qua kiểm thử MOCK. Chưa có phê duyệt Run 3. Khi có lượt LIVE được duyệt, kiểm tra bộ nhớ, hai dòng usage nếu có phân xử, đối chiếu quota và giữ nguyên các điều kiện nghiệm thu. [Báo cáo bản vá](P07_P08_FIX_REPORT.md)

## 15/12/2026 · Sau First Gemini Free 30m LIVE Benchmark (`d0fd6761...`, `BLOCKED` ở `P08-01`)

- **CR-GEM-01 (Critical):** Mở Bounded Semantic Adjudication (`gates.adjudicate_findings`) cho tuyến `HYBRID` (`gemini_free`) tại `backend/app/story/local.py:317` (hiện chỉ bật cho `executor.mode == "LOCAL"`), tránh khóa `BLOCKED` oan khi P08 trả finding `UNVERIFIED`.
- **CR-GEM-02 (High):** Hỗ trợ trích xuất rule ID có tiền tố `!` (ví dụ `!U08`, `!C02`) trong `evidence.py` để không fallback sai sang `U04`.
- **CR-GEM-03 (Medium):** Gia cố ràng buộc `ordinal` và bắt buộc tách đoạn `\n\n` (6–8 đoạn) trong prompt/schema `P06` cho `gemini-3.1-flash-lite`.
- **Sau khi vá CR-GEM-01..03 + CI PASS:** Xin Owner phê duyệt 1 lượt đối chứng Gemini Free 30m mới cho *Biên bản chuông thứ ba* (`WAITING_APPROVAL`, `7/7` chương, `QC >= 85`).
- **Phase E & F:** Giữ nguyên điều kiện chặn (Owner duyệt screenshot UI restoration; 45m/60m/Batch/RC chỉ mở sau khi 30m đạt nghiệm thu).

## 15/12/2026 · Sau Phase A Local Integration (`codex/integration-v12-script-only` @ `67af0007`)

- **Windows CI (Chờ Owner cho phép push):** Đã tích hợp `aeafb95` → `67af0007` và pass `558/558` backend + `2/2` Playwright V1.2 + `npm run build` cục bộ; chờ Owner cho phép push `codex/integration-v12-script-only` để xác minh Windows CI đúng SHA tích hợp.
- **Owner Action bắt buộc cho Phase C/D (Gemini Free LIVE — `BLOCKED_NEEDS_OWNER_ACTION`):** Xác nhận trên Google Cloud Console rằng project Free Tier (`gen-lang-client-0176379389`) đã tắt billing, lưu API key qua Windows Credential Manager, live discovery model `gemini-3.1-flash-lite`, đặt trần RPM/TPM/RPD + `request_cap` và bấm duyệt hồ sơ mới cho 1 truyện 30 phút (*Biên bản chuông thứ ba*) trong UI.
- **Phase E (UI Acceptance):** `frontend/index.html` đã nạp đúng `/src/script.tsx` (cách ly TTS/Audio/Video) và bảo toàn V1.1; còn chờ hoàn tất UI restoration thừa kế thiết kế V1.1 và Owner duyệt screenshot.
- **Phase F (NOT_EXERCISED):** 45/60 phút, batch 5/10/20, clean install RC chỉ mở sau khi truyện 30 phút đạt `7/7` chương, `QC >= 85` và Owner duyệt.

## 15/12/2026 · Final Integration & Gemini Free Acceptance (`BLOCKED_NEEDS_OWNER_ACTION`)

- **Codex Lead:** Audit & tích hợp nhánh `antigravity/wave-semantic-verification` vào `codex/integration-v12-script-only` (hiện ở `3f3f487`), chạy full regression toàn repo và Windows CI.
- **Owner Action bắt buộc cho Gemini Free LIVE:** Xác nhận trên Google Cloud Console rằng project Free Tier đã tắt billing, lưu API key qua Windows Credential Manager, chọn model Standard Free Tier hợp lệ, đặt trần RPM/TPM/RPD + `request_cap` và bấm duyệt hồ sơ mới cho 1 truyện 30 phút (*Biên bản chuông thứ ba*) trong UI.
- **Chặn mở (NOT_EXERCISED):** 45/60 phút, batch 5/10/20, clean install RC chỉ mở sau khi truyện 30 phút đạt `7/7` chương, `QC >= 85` và Owner duyệt.

## 15/12/2026 · Sau Wave Chapter 2 Recovery (`antigravity/wave-semantic-verification`)

- Chờ Codex Lead review & tích hợp nhánh `antigravity/wave-semantic-verification` (từ base `3f3f487`), chạy full regression và Windows CI.
- Local 4B/7B dừng ở Gate H4 PASSED (`1/7` chương, `P07-01` committed; nếu muốn thử tiếp Local cần Codex cân nhắc thêm `repeat_penalty=1.15` cho `P06` trong `local_llm.py` và CR hỗ trợ resume/regenerate 1 chương từ `BLOCKED`).
- Ưu tiên sản xuất chính: **GPT Manual (P01–P05) + Gemini Free Tier (P06–P10)** — hiện ở trạng thái `BLOCKED_NEEDS_OWNER_ACTION` chờ Owner cấu hình & xác nhận hồ sơ Gemini Free Tier trong UI.

## 14/12/2026 · Hybrid LIVE readiness

Owner xác nhận project, model, billing, hạn mức và quyền chia sẻ trước khi duyệt riêng benchmark. P09 cần người xem và nhập review. P13 cần Owner duyệt bản đủ điều kiện. Chờ kết quả LIVE và nghiệm thu RC.

## 14/12/2026 · V1.2 Hybrid và Antigravity

V12-038 vẫn BLOCKED_AT_QC. V12-039 cần CI đúng SHA mới. V12-040 BLOCKED_ACCOUNT_AUTHORIZATION. Chờ xác minh project và model Free Tier hợp lệ, xác nhận dữ liệu, hạn mức, Owner duyệt riêng mẫu 30 phút và nghiệm thu. Đối chiếu phục hồi ledger trên máy sạch, quyền cấp lại cho checkpoint khi thay khóa và kiểm thử cài mới trước RC. Không bắt đầu batch.

# V1.2 SCOPE-002 · Audit sau Wave 3 & Wave 5A (14/12/2026)
- DONE_VERIFIED · Wave 1–2 (`351/351` single-pass, `npm run build` PASS, Playwright PASS). Wave 5A push `codex/integration-v12-script-only` và Windows CI (`49218297389` trên `10d2678`) **SUCCESS**. Wave 3 `V12-037` (`OLLAMA_NO_CLOUD=1`, `cloud.disabled=true`) **CLOSED**. Chạy thật 1 truyện 30 phút bằng Gemma 3 4B (*Gốm Vong Sinh*, 7 chương, `6.545` từ, `28,46` phút ước tính, `45,9` tok/s, `$0`), dừng trung thực tại Quality Gate `67/100 < 85` (`BLOCKED`).
- BLOCKED_NEEDS_OWNER_ACTION · (1) Owner đọc thử bản thảo 30 phút tại `.runtime/local-story-30/sample_preview/gom_vong_sinh_30m_draft.txt` và `quality_report.json` để quyết định nghiệm thu hoặc cho phép điều chỉnh P08/P10. (2) Account LIVE (`V12-040`) chờ Owner đăng nhập & duyệt hạn mức.
- NOT_STARTED · Wave 4 (45/60 phút, batch 5/10/20 thật — chờ Owner duyệt sau Wave 3) và Wave 5B (clean Windows `INSTALL.bat`, full regression cuối nếu đổi code, Owner acceptance).
- OUT_OF_SCOPE · Mọi phương tiện nghe nhìn (TTS, Piper, F5-TTS, Audio, Subtitle, Video, ElevenLabs, Vbee). Baseline V1.1 giữ nguyên `18e57d4`.
