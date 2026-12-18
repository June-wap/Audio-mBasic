## 18/12/2026 · Xưởng Local

- [x] Hàng đợi thủ công và bán tự động, duyệt kịch bản, nghe soát và đóng gói Windows.
- [x] Kiểm thử cục bộ, kiểm tra nâng cấp và khôi phục không ghi đè.
- [ ] Xác minh Ollama đã tắt Cloud, model viết và giọng Piper. Nghe bản thật 30 phút trước khi nâng quy mô lên 5, 10 rồi 20 truyện mỗi ngày.
- [ ] Thử nhận dạng Whisper với tài nguyên thật. F5-TTS và VietTTS chưa có bộ chạy được tích hợp.

## 18/12/2026 · Hoàn tất hồi quy offline V1.2

- [x] Gộp 5 commit, đóng các lỗi lọc Cloud, OIDC, 6 API, kiểm thử giao diện chính và cảnh báo Starlette.
- [x] Bổ sung phép đo bản xuất local 24 giờ và kiểm tra MOCK 5/10/20.
- [ ] Nghiệm thu chất lượng giọng Piper thật và sản lượng 5 rồi 20 truyện độc lập trong 24 giờ khi có tài nguyên trong dự án.

[Kết quả khắc phục V1.2](V12_REMEDIATION_2026-12-18.md)

## 18/12/2026 · Kiểm tra V1.2 offline trên codex/audit-local-v12-no-ci

- [x] Kiểm tra offline và gỡ workflow GitHub Actions trên nhánh kiểm tra.
- [ ] Hoàn tất ba mục ưu tiên cao trong báo cáo trước khi chuyển phase.

[Báo cáo kiểm tra hệ thống](SYSTEM_AUDIT_2026-12-18.md)

# Lộ trình và điều kiện nghiệm thu
Ngày 13/12/2026 đã kiểm thử nội bộ mốc 0–1. Phase 2 được chấp thuận offline. Phase 3 được review tại 2b300f8. Chủ dự án cho phép Phase 4 MOCK.

- [x] Workflow Windows, thử phục hồi, ghi nhận cảnh báo TestClient.
- [x] Gateway, hai adapter LIVE và MOCK, vault, ngân sách, định tuyến, UI, hồi quy.
- [x] Đối chiếu CI Windows và kết quả review commit 797eba1.
- [x] Bổ sung hạch toán vượt dự trù, cảnh báo, kiểm thử đồng thời và đối soát.
- [x] Gemini tối đa 10 trang, chống lặp, loại trùng. Fixture MOCK theo task và schema. Kiểm tra thay, tắt và xóa khóa.
- [x] Giao diện mẫu LIVE một lượt và hướng dẫn Project Owner.
- [x] Review e41e8a0 và chấp thuận Phase 2 ở phạm vi MOCK. Không merge.
- [ ] Mở PR Phase 2 cho Project Owner. Trình duyệt từ chối quyền vào github.com.
- [x] Danh mục có trọng số, prompt theo phiên bản, ba ý tưởng, xếp hạng, hồ sơ, dàn ý, hook, chương, context và memory MOCK.
- [x] Kho truyện, chỉnh sửa, duyệt và xuất phiên bản TXT/JSON, lưu manifest và chi phí từng truyện.
- [x] ASF-015 đến ASF-020 theo yêu cầu review. Tách Execution, kiểm tra state, manifest theo usage, dọn tệp khi rollback và giữ lịch sử phiên bản.
- [x] P08–P11, kiểm tra trạng thái, so trùng đa tầng trong kho, chấm điểm, tối đa hai vòng sửa và duyệt có điều kiện.
- [x] Màn hình kiểm duyệt MOCK, bộ đánh giá 10 truyện thuộc 5 nhóm và bản nháp hai PR phụ thuộc.
- [x] Integration Milestone 01 (`integration/audio-only-v1.1`): hợp nhất Phase 4 + Contract V1.1 + Phase 5 Audio Engine, migration `006_audio.py`, Audio API/Worker/Ledger/Vault, SCOPE-001 (Phase 6 `REMOVED_FROM_SCOPE`), UI Audio tối thiểu, E2E MOCK toàn tuyến, CI Windows có FFmpeg/FFprobe.
- [x] Integration Milestone 02 (`integration/audio-only-v1.1`): hoàn tất ASF-037 (merge Story & Quality LIVE `4a05a6a`), ASF-038 (TTS cache key v2 + model), ASF-039 (Audio Idempotency theo `story_id + payload`), ASF-040 (Unified Approval Gate qua `approved_binding()`), ASF-041 (Windows CI `GITHUB_PATH` + `ffmpeg 7.1.1`), ASF-042 (Full regression **152/152 PASSED** không loại trừ test).
- [x] Integration Milestone 03 (`integration/audio-only-v1.1`): hoàn tất ASF-043–051 (hợp nhất Phase 7 Automation & QA hardening `139af8c`, mount `/api/v1/automation/*`, `RuntimeAudioAdapter` gọi Audio Service thực tế, không dùng fixture ở runtime, không tạo migration 006 thứ hai), ASF-052 (clean baseline `2801448`), ASF-053 (full collection & run **199/199 PASSED** không loại trừ), và bàn giao Frontend Agent E (`docs/agents/AGENT_E_FRONTEND_HANDOFF.md`).
- [x] Integration Milestone 04 (`integration/audio-only-v1.1`): hợp nhất Agent D `b4940f5` (ASF-054..059) & Agent E Frontend V1.1 `2585652`; đóng `FE-GAP-001/002/003/004/007`; xuất `docs/openapi_v1.1.json` (50 endpoints); chạy toàn hệ thống **214/214 PASSED** (208 Python + 6 Playwright E2E) và `npm run build` PASS.
- [x] Integration Milestone 04 & 05 Final (`integration/audio-only-v1.1`): đóng `FE-GAP-005/006/008/009`, hoàn tất `ASF-067` (220 tests collected), `ASF-068` (`SchedulerRuntime` lifespan auto-dispatch), `ASF-069` (Unified Accounting 7/7 PASS), `ASF-070` (clean-room verification `90e70cf`), kiểm thử đồng bộ Multi-DB Backup/Restore (`asf.sqlite` + `scheduler.sqlite` + `limits.sqlite`), và `ASF-071` (6 tài liệu + LIVE Smoke Test Plan).
- [x] Milestone 05 — Final Offline Release Candidate V1.1 (`integration/audio-only-v1.1`, FEATURE FREEZE): đồng bộ Agent A `ab8ec1e`, đóng 9/9 `FE-GAP-001..009` cả BE & FE, khắc phục `ASF-080` & `ASF-081`, hoàn tất `ASF-078` single-pass **230/230 PASSED** (`1368.87s`) + `npm run build` PASS, ban hành `docs/RELEASE_CANDIDATE_REPORT.md`, `docs/LIVE_VALIDATION_PLAN.md`, `docs/RC_WINDOWS_INSTALL_GUIDE.md`.
- [ ] Mở PR tích hợp `integration/audio-only-v1.1` chờ Project Owner phê duyệt trước khi merge `main`.
- [ ] Thử kết nối LIVE và kiểm tra usage thực tế khi chủ máy cho phép. Không cần khóa để chạy test.

|Phase|Bàn giao|Kiểm thử để chuyển mốc|
|---|---|---|
|0|Kiểm kê tài liệu, máy, repo|Xác nhận Python 3.12 và thử H264 thực|
|1|Migration WAL, API lô, worker độc lập, mock, dashboard, SSE, backup|Kiểm tra submit lặp, lease, phục hồi, checksum, pause/resume/retry/cancel, build và E2E|
|2|FR01/12, vault, HTTPX OpenAI/Gemini, route và sổ chi phí|Đọc tài liệu chính thức, test 401/429/timeout/JSON, giới hạn ngân sách và quyền fallback|
|3|FR02–05/07, quản lý thể loại, mô típ, prompt, kho và editor|Seed lặp lại được, 3 ý tưởng, Bible, P01–08, state có bằng chứng, sửa mất duyệt|
|4|FR06, P09–11, kiểm duyệt và so trùng|Chặn high/critical, tối đa hai vòng, rà lại state, ngưỡng 85, đánh giá 10–20 mẫu ≥5 nhóm|
|5|FR08–09, P12, hồ sơ giọng, MP3/WAV/SRT/ASS, Audio Manifest|Chọn TTS được phép, cache theo giọng, ngắt đoạn, đối chiếu thời gian thật, E2E MOCK|
|6|REMOVED_FROM_SCOPE (V1.1 Audio-Only)|Loại bỏ hoàn toàn video render khỏi phạm vi V1.1 (`docs/SCOPE_V1_1.md`)|
|7|FR11/13/14, lịch, P13, export, quản trị chi phí, cài đặt|Chống nhân đôi, manifest đủ tệp, chạy lại sau mất điện|
|8|Báo cáo tích hợp và tải|Mock toàn tuyến, lỗi đầy đĩa, tắt worker, một truyện 30 phút có phép, đo 5 rồi 20 job/24h|
|9|Bộ cài Windows, hướng dẫn và phục hồi|Cài sạch Windows 10/11, start/stop/backup/restore và hồi quy|
Mỗi mốc ghi bằng chứng vào TEST_REPORT.md. Không đăng video.
