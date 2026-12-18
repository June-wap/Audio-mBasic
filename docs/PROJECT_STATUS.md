## 18/12/2026 · Kết quả kiểm thử Xưởng Local

CHECK_LOCAL.bat đã build 1.688 module và chạy 497/497 ca đạt trong 980,89 giây, gồm 10 ca Playwright. Hai ca mới cho công cụ thử giọng chạy riêng đạt 2/2. Tổng cộng 499 ca khác nhau, Ruff và git diff --check đạt. Không chạy Git CI. Đã thử cài ZIP Windows vào thư mục riêng. Chưa có giọng Piper, Whisper hoặc model viết đã xác minh, chưa nghiệm thu sản lượng. [Báo cáo chi tiết](STUDIO_ACCEPTANCE_2026-12-18.md).

## 18/12/2026 · Khôi phục dữ liệu và bộ cài Windows

Đã thử giải nén, SETUP_KIT, mở giao diện, kiểm tra API 200, hàng đợi trống, schema 009 và dừng dịch vụ trên bản riêng. Bổ sung sao lưu trước nâng cấp và lệnh restore-copy có kiểm tra checksum, không ghi đè dữ liệu đang dùng. Ca thử nâng cấp 006 → 009, khôi phục và chặn bản sao hỏng đã đạt. 31/31 ca kiểm tra lại sau lỗi sao lưu đã đạt. 2/2 ca CHECK_VOICE với MOCK đạt. Kiểm tra tại máy chưa thấy model đủ điều kiện, Piper và Whisper. Xem [hướng dẫn](LOCAL_STUDIO.md).

## 18/12/2026 · Xưởng Local · kiểm tra tích hợp

Đã chạy lại build 1.688 module và đạt 9/9 ca Studio cùng giao diện trên Edge. Bao gồm kế hoạch nhập P01–P05, lịch chạy, kiểm tra model phụ, duyệt thủ công và một luồng MOCK thay hai model, dùng bộ ghép audio thật. Lần chạy đầu định vị sai ô chọn trong Playwright, đã chuyển sang vai trò combobox và kiểm tra ở 390 px. Chưa đủ tài nguyên chạy giọng thật. Đang kiểm tra hồi quy, chưa xác nhận sản lượng.

## 18/12/2026 · Xưởng Local · tích hợp bộ viết truyện

Đã ghép chọn lọc mô-đun truyện và kiểm duyệt có sẵn từ 786824b, mở rộng schema đến 009, giữ phê duyệt thủ công và chặn chuyển sang dịch vụ trả phí. 192 bài về kiểm duyệt, hàng đợi, checkpoint và GPU đạt, 80 bài kiểm tra tương thích đạt. Đang tích hợp UI và kiểm tra audio. Chưa nghiệm thu truyện thật.

## 18/12/2026 · Hoàn tất hồi quy offline V1.2

Đạt kiểm thử offline V1.2. Chưa nghiệm thu LIVE hoặc sản lượng và chất lượng giọng thật. Giữ duyệt thủ công.

[Kết quả khắc phục V1.2](V12_REMEDIATION_2026-12-18.md)

## 18/12/2026 · API V1.2 và audio local

OpenAPI 66 đường dẫn, 6 API trạng thái đã trả 200 qua Playwright. Gắn Piper cho nghe thử và Audio Service, thêm phép đo xuất 24 giờ. 50/50 test tập trung đạt, build và Ruff đạt. Còn thiếu binary và giọng thật trong dự án. Chờ hồi quy đầy đủ.

## 18/12/2026 · Xác minh OIDC và kiểm thử ASGI

Tái sử dụng xác minh OIDC của dự án tại 786824b. Kiểm tra quyền sau xác minh danh tính. Chuyển test sang HTTPX ASGITransport và AnyIO. 109/109 đạt, không cảnh báo. Chưa xác minh LIVE.

## 18/12/2026 · Tích hợp Local LLM

Đã gộp 5 commit đến ffe8ceb. Giữ kiểm tra digest và trạng thái Cloud. Sau khi bổ sung scope cho tài khoản MOCK, 36/36 test Local LLM và chống fallback đạt. Tiếp tục xác minh OIDC và 6 API.

## 18/12/2026 · Kiểm tra V1.2 offline trên codex/audit-local-v12-no-ci

V1.2 tạm dừng chuyển phase. Sáu API trạng thái chưa tích hợp, còn rủi ro lọc model và xác minh danh tính OAuth.

[Báo cáo kiểm tra hệ thống](SYSTEM_AUDIT_2026-12-18.md)

# Trạng thái ngày 13/12/2026

## Milestone 05 · Final Offline Release Candidate V1.1 (`integration/audio-only-v1.1`, `ASF-072` → `ASF-081`, FEATURE FREEZE)

Hoàn tất nghiệm thu **Phase 8 — Final Offline Release Candidate V1.1 (Audio-Only)** trên nhánh `integration/audio-only-v1.1` (**chưa merge `main`**, **chưa phát hành chính thức**, **chưa tuyên bố LIVE production ready**). Báo cáo đầy đủ tại `docs/RELEASE_CANDIDATE_REPORT.md`:

- **Single-Pass Full Regression (`ASF-078`):** **`230/230 PASSED`** trong **1 lượt chạy đơn duy nhất** (`1368.87s`, 0 fail, 0 skipped, không cộng dồn); `npm run build` **PASSED** (`3.08s`, 0 lỗi, 0 warning).
- **Khắc phục `ASF-080` & `ASF-081`:** Chuyển `test_audio_only_v11_ui.py` sang ephemeral port (hết lỗi đụng port `8003`); phân biệt hành vi nghiệp vụ thực tế `manual` (pause sau `P04` Dàn ý chờ người dùng `resume`) vs `semi` (chạy liền mạch đến `EXPORT`, dừng trước Quality/Approval Gate) vs `auto` (MOCK-only, qua đủ 11 điều kiện Quality Gate).
- **Đóng 9/9 API Gaps (Backend + Frontend):** Hoàn tất nối `SystemLogsPage` (`/api/v1/system/logs`) và `DashboardPage` (`/api/v1/system/diagnostics`, `/api/v1/automation/schedules`).
- **Tài liệu Milestone 06 & Cài đặt RC:** Ban hành `docs/LIVE_VALIDATION_PLAN.md` và `docs/RC_WINDOWS_INSTALL_GUIDE.md`.

---

## Integration Milestone 04 & 05 Final · ASF-067 đến ASF-071 (`integration/audio-only-v1.1`)

Hoàn tất **Milestone 04 & 05 Final Integration** trên nhánh tích hợp chính thức `integration/audio-only-v1.1` (xác nhận `b4940f5` và `2585652` đã là ancestor của `20f6a59`, không merge lặp; **không merge `main`**, **không gọi API trả phí**, **không tạo video**):

| Nhóm Finding | Trạng thái | Bằng chứng thực tế |
|---|---|---|
| `ASF-037` → `ASF-042` | `VERIFIED_OFFLINE` | Story/Quality LIVE (`4a05a6a`), TTS cache v2 + model, Audio idempotency `(story_id, payload)`, Unified Approval Gate, Windows CI `ffmpeg 7.1.1`, full regression. |
| `ASF-043` → `ASF-059` | `VERIFIED_OFFLINE` | Automation hardening (`139af8c` + `b4940f5`): `RuntimeAudioAdapter` gọi Audio Service thực, Persistent Budget/RateLimit fail-closed, Scheduler WAL + lease + `Asia/Ho_Chi_Minh`, full-duration 30/45/60p benchmark. |
| `ASF-060` → `ASF-066` | `VERIFIED_OFFLINE` | Đóng toàn bộ `FE-GAP-001`..`FE-GAP-009` trên backend thực (`docs/openapi_v1.1.json`, 50 endpoints) + Frontend V1.1 (`2585652`). |
| `ASF-067` (Collection Audit) | `VERIFIED_OFFLINE` | Clean-room `90e70cf`: **220 tests collected** (≥ 212 dự kiến, bảo toàn 100% tên test). |
| `ASF-068` (Scheduler Lifecycle) | `VERIFIED_OFFLINE` | `SchedulerRuntime` gắn FastAPI `lifespan` tự động dispatch batch vào `queue` thật không cần trigger thủ công (`test_asf068_*` PASS). |
| `ASF-069` (Unified Accounting) | `VERIFIED_OFFLINE` | Cross-module fail-closed, unknown usage, active/expired lease, concurrent workers (`test_final_hardening_asf054_059.py` 7/7 PASS); giữ LIVE bị khóa. |
| `ASF-070` (Clean Baseline) | `VERIFIED_OFFLINE` | Clean-room worktree `90e70cf` (0 dirty): `uv sync --frozen`, `npm ci`, `npm run build` (`3.17s`), `219/220` trong lượt tải nặng + `1/1` (`test_audio_only_v11_ui.py` PASS `12.85s`, đã gia cố wait button). |
| `ASF-071` (Docs & LIVE Gate) | `VERIFIED_OFFLINE` / `PENDING_LIVE_VALIDATION` | Đã cập nhật đủ 6 tài liệu quản trị + LIVE Smoke Test Plan; LIVE API/TTS giữ trạng thái **`PENDING_LIVE_VALIDATION`**. |

---

## Hotfix ASF-079 · Story LIVE Production Status (`integration/audio-only-v1.1`)

Đã sửa lỗi ánh xạ `production_status` khi Story LIVE đang dừng ở `WAITING_APPROVAL` chờ xác nhận chi phí AI (ví dụ bước `SELECTION` hoặc `P01`):
- Ưu tiên `job_status == "WAITING_APPROVAL"` trong cả `backend/app/audio/service.py:resolve_production_status()` và `backend/app/automation/state_machine.py:resolve_production_status()`, tuân thủ Contract V1.1 (không thêm trạng thái mới ngoài Contract).
- Bổ sung `resolve_production_action()` trả metadata `production_stage`, `waiting_reason`, `next_action`, `action_label` trên `GET /api/v1/stories/{story_id}/audio` và `docs/openapi_v1.1.json`, phân biệt rõ: chờ xác nhận chi phí AI (`AI_COST_CONSENT` / `CONFIRM_AI_COST`), chờ Quality Review (`QUALITY_REVIEW_REQUIRED` / `RUN_QUALITY_CHECK`), và chờ duyệt kịch bản cuối (`FINAL_SCRIPT_APPROVAL` / `APPROVE_FINAL_SCRIPT`).
- Cập nhật UI (`AudioStudioPage.tsx`, `StoryLibraryPage.tsx`, `types/api.ts`) hiển thị đúng bước và hành động cần thực hiện.
- Không hạ Approval Gate, không tự chuyển job chờ consent sang `QUEUED`, không gửi request LIVE khi thiếu consent.

---

## Integration Milestone 04 · Agent D Final Hardening + Agent E Frontend V1.1 (`integration/audio-only-v1.1`)

Hoàn tất **Integration Milestone 03 & 04** trên nhánh tích hợp `integration/audio-only-v1.1` (**chưa merge `main`**, **chưa tuyên bố LIVE production ready**):

- **Agent D (`b4940f5`, ASF-054 → ASF-059):** Đã merge `--no-ff` vào `integration/audio-only-v1.1` (0 conflict), mount `/api/v1/automation/schedules*` và `/api/v1/automation/scheduler/status` vào `backend/app/api.py`, xác minh toàn bộ 21/21 test hardening ASF-043..059 đạt.
- **Agent E Frontend (`feature/frontend-v1.1`, `2585652`):** Đã merge `--no-ff` giữ nguyên lịch sử 6 commits và giữ nguyên file frontend legacy (`Audio.tsx`, `Stories.tsx`, `Quality.tsx`, `Providers.tsx`) chờ xác minh đầy đủ.
- **Đóng API Gaps & Thống nhất Contract:**
  - `FE-GAP-001` (**RESOLVED**): Thống nhất duy nhất đường dẫn `/api/v1/automation/schedules*`; `SchedulerPage.tsx` kết nối thật (create daily/interval, timezone `Asia/Ho_Chi_Minh`, pause/resume/cancel, triggers).
  - `FE-GAP-002` (**RESOLVED**): Bổ sung `GET /api/v1/system/diagnostics` (SQLite integrity/WAL/revision, FFmpeg/FFprobe, dung lượng trống, worker/scheduler status) và nối vào `SettingsPage.tsx`.
  - `FE-GAP-003` (**RESOLVED — Bảo mật Backup/Restore**): Bổ sung `POST /api/v1/system/backup` (SQLite Online Backup API + SHA-256) và `GET /api/v1/system/backups`; khóa `POST /api/v1/system/restore` trả `409 restore_requires_offline_cli` để chống hỏng DB khi worker đang chạy.
  - `FE-GAP-004` (**RESOLVED**): Mở rộng `StoryBatch.mode` hỗ trợ `manual | semi | auto` (giữ `Batch.mode` = `semi` cho hồi quy Phase 1) và mở khóa 3 chế độ nghiệp vụ trong `ProductionStudioPage.tsx`.
  - `FE-GAP-007` (**RESOLVED**): Bổ sung `GET /api/v1/stories/{sid}/export/metadata.json` (P13 Audio-Only) và `GET /api/v1/stories/{sid}/package` (không MP4) nối vào `ExportLibraryPage.tsx`.
  - **OpenAPI thực tế:** Xuất 50 endpoints vào `docs/openapi_v1.1.json` để bàn giao Agent E.
  - **Phân công còn lại (ASF-060..066):** `FE-GAP-005` (P12/P13 editable prompt versioning), `FE-GAP-006` (Voice preview & cost estimate), `FE-GAP-008` (Global logs endpoint), `FE-GAP-009` (Server-side story pagination).
- **Kiểm thử toàn hệ thống:** **208/208** Python tests (unit, contract, integration, ASF-054..059, Milestone 04 APIs, fault/security, benchmarks 5/10/20) + **6/6** Playwright E2E (`test_browser.py`, `test_audio_only_v11_ui.py`, `test_frontend_acceptance.py` FE-T01..FE-T12) = **214/214 PASSED**; `npm run build` (`tsc --noEmit && vite build`) **PASSED**.

---

## Integration Milestone 03 · Full Audio-Only V1.1 & Automation (`integration/audio-only-v1.1`)

Hoàn tất **Integration Milestone 02 & 03** trên nhánh tích hợp chính thức `integration/audio-only-v1.1` (giữ `feature/core-integration` làm nhánh Architecture & Contract; **chưa merge `main`**, **chưa tuyên bố LIVE production ready**):

- **ASF-037 → ASF-042:** Đã xác minh & đóng toàn bộ (Story & Quality LIVE `4a05a6a`, TTS cache key `v2` + `model`, Idempotency theo `story_id + payload`, Unified Approval Gate qua `approved_binding()`, Windows CI `ffmpeg 7.1.1` + `GITHUB_PATH`, full launcher & Playwright regression).
- **ASF-043 → ASF-051 (Automation Integration):** Đã merge `--no-ff` bản hardening của Agent D (`139af8c`, 0 conflict) vào `integration/audio-only-v1.1`, mount `/api/v1/automation/schedules*` vào `backend/app/api.py`, xác minh `RuntimeAudioAdapter` gọi trực tiếp `backend.app.audio.service` (không dùng Audio Fixture trong production runtime), giữ duy nhất một migration `006_audio.py` (Scheduler dùng SQLite WAL riêng tại `DATA/automation/scheduler.sqlite`).
- **ASF-052 (Clean Baseline):** Đã audit và commit sạch 2 thay đổi ASF-038 (`backend/app/tts/contracts.py`, `tests/test_audio_pipeline.py`) tại `2801448`; trạng thái working tree hoàn toàn sạch.
- **ASF-053 (Full Collection & Execution):** `pytest --collect-only -q` thu thập đủ **199 tests** (không mất bất kỳ test nào từ `4a05a6a` hay các phase trước); chạy trọn bộ trong 1 lượt không loại trừ đạt **199/199 PASSED** (`751,61s`). `npm run build` đạt (`5,71s`).
- **Frontend Handoff (Agent E):** Đã ban hành hợp đồng API, schema, state machine và phân định quyền sở hữu Frontend tại `docs/agents/AGENT_E_FRONTEND_HANDOFF.md`.
- **Tuyên bố:** Không gọi API trả phí; không có video (Phase 6 `REMOVED_FROM_SCOPE`); **chưa nghiệm thu LIVE production**.

---

## Integration Milestone 02 · Audio-Only V1.1 (`integration/audio-only-v1.1`)

Hoàn tất xử lý toàn bộ review findings **ASF-037 đến ASF-042** trên nhánh tích hợp `integration/audio-only-v1.1` (chưa merge `main`, chờ Project Owner phê duyệt):

- **ASF-037 (Story & Quality LIVE):** Đã merge `--no-ff` commit `4a05a6a` vào `integration/audio-only-v1.1` (0 conflict); 24/24 test Story & Quality LIVE đạt.
- **ASF-038 (TTS Cache Key):** Bổ sung `model` và `cache_key_version = "v2"` vào cả `TTSRequest.canonical_cache_payload()` và `_voice_settings_sha256()`; đã kiểm thử đổi `model` cùng `provider`/`voice_id`/`text` tạo cache miss.
- **ASF-039 (Audio Idempotency):** Ràng buộc `request_hash` theo `(story_id, payload)` và kiểm tra `existing.story_id != story_id` trả `409 conflict` khi hai truyện dùng cùng `Idempotency-Key`.
- **ASF-040 (Unified Approval Gate):** Thống nhất `verify_approval_gate()` ủy quyền trực tiếp cho `backend/app/story/binding.py:approved_binding()` tại cả 3 điểm (enqueue, worker claim, pre-publish); từ chối mọi mode không xác định cho LIVE (`409 mode_mismatch`).
- **ASF-041 (Windows CI):** Cập nhật `.github/workflows/checks.yml` ghim `ffmpeg 7.1.1`, ghi vào `$env:GITHUB_PATH` và có step xác minh `ffmpeg`/`ffprobe` độc lập.
- **ASF-042 (Full Regression):** Đã đồng bộ `.venv` cô lập trong worktree tích hợp (`uv sync --frozen --python 3.12`) và chạy **toàn bộ pytest một lần duy nhất không loại trừ**: **152/152 PASSED** (gồm Windows Launcher, Playwright Edge Browser, Recovery, Story & Quality LIVE, Contract V1.1, Audio/TTS/Subtitle, E2E Integration). Frontend build (`tsc --noEmit && vite build`) **PASSED**.
- **Trạng thái Agent B & Agent D:** Agent B (`feature/phase-5-audio-engine`) dừng tại `62a5cd2` (đã merge, không có commit mới). Agent D (`feature/automation-qa`) dừng tại `5cdc5d6` (chưa có commit Automation/Scheduler có báo cáo test nên chưa tích hợp theo quy tắc).
- **Tuyên bố:** Không gọi API trả phí; **chưa tuyên bố sản phẩm LIVE sẵn sàng**.

---

## Integration Milestone 01 · Audio-Only V1.1 (`integration/audio-only-v1.1`)

Đã hợp nhất Phase 4 Quality (`b3a0b6e`), Architect Contract V1.1 (`docs/API_CONTRACT.md`, `docs/SCOPE_V1_1.md`, `docs/MODULE_OWNERSHIP.md`, `docs/INTEGRATION_PLAN.md`) và Phase 5 Audio Engine (`62a5cd2`) trên nhánh tích hợp riêng `integration/audio-only-v1.1` (chưa merge `main`, chờ Project Owner phê duyệt).

- **DB Migration 006 (`006_audio.py`):** Thống nhất `voice_profiles`, `audio_runs`, `audio_chunks`, `audio_exports` và `tts_usage` ledger; giữ bất biến `001..005`; đã kiểm thử nâng cấp `005 → 006` có backup/restore, `integrity_check=ok`, `foreign_key_check=[]`.
- **Backend & Worker:** Đã mount `/api/v1/voices*`, `/api/v1/stories/{sid}/audio`, `/api/v1/audio/*`, `/api/v1/tts-usage`; nối `WindowsVault`, lease/fencing token, Tier-2 Approval Gate tại 3 điểm (enqueue, claim, pre-publish), chặn MOCK approval chạy LIVE TTS.
- **SCOPE-001:** Loại bỏ yêu cầu video (`16:9`/`9:16`, `template_id`) ở UI/API V1.1; đánh dấu Phase 6 `REMOVED_FROM_SCOPE`; giữ FFmpeg/FFprobe chỉ cho audio.
- **Frontend tối thiểu:** Thêm `frontend/src/Audio.tsx` (Voice Profiles, tạo audio từ kịch bản đã duyệt, tiến độ, pause/resume/retry/cancel, audio player, download MP3/WAV/SRT/ASS/manifest, hiển thị chi phí và nhãn MOCK/LIVE).
- **Kiểm thử:** 124/124 bài Python đạt (73 hồi quy Phase 1–4 + 24 Contract V1.1 + 7 E2E Integration + 20 Phase 5 Audio/TTS/Subtitle); `npm run build` đạt. Không gọi API trả phí; **chưa tuyên bố sản phẩm LIVE sẵn sàng**.

---

Phase 4 Quality Engine MOCK trên feature/phase-4-quality-engine từ 2b300f87356dbaa792ea2fa0ce5c8bd5a57aa1e4, chờ Project Owner review. Phase 2 được duyệt offline. Phase 2 và 3 chưa merge. Bản nháp riêng trong [PR 2](pr/PHASE_2.md) và [PR 3](pr/PHASE_3.md).

Đã bổ sung kiểm tra chương và toàn truyện, đối chiếu kho cục bộ, sửa có giới hạn và duyệt theo phiên bản. DB 005 đã được sao lưu trước nâng cấp. Xem TEST_REPORT.md và HANDOFF.md. Chưa nghiệm thu LIVE, chưa đánh giá sáng tác hay âm thanh. Dừng trước Phase 5.

### V12-011 · Agent D · 14/12/2026
Đã đối chiếu SHA-256 của 7 tệp PoC trong agent-d-v12. Bản thô ở .runtime/V12-011-D (ngoài Git). Bản lưu script .py.txt chỉ dùng để đối chiếu, chưa có kiểm tra Cloud. JSON trong docs/benchmarks/local_llm chỉ giữ số liệu và mã tác vụ. Pytest Local LLM trước sửa đạt 5/5 MOCK. Agent C cần đối chiếu local_llm.py với d8b28d6 trước tích hợp. Không thay đổi thư mục chung.

### Agent D · P1 · 14/12/2026
Gemma mặc định, Qwen tùy chọn. Chỉ chấp nhận Ollama tắt Cloud với digest khớp. 14/14 test MOCK provider và contract đạt, build đạt. Smoke Gemma thật khớp 1/2 câu, hai lần unload thành công. Chưa chứng minh ngắt mạng vật lý. Xem LOCAL_LLM_POC_REPORT.md mục 9.

### Agent D · P2 và GPU · 14/12/2026
P2 có adapter LocalExecution và test MOCK 7 chương. P3 chờ route Local của Agent C. Chưa đánh giá truyện thật hoặc mở batch.

### Agent D · Đồng bộ d8b28d6 · 14/12/2026
Đã giải quyết xung đột local_llm.py với policy Agent C. 76/76 test provider, policy, gateway và contract đạt. Thử thật Gemma P06 bị cắt ở 16 token đã bị từ chối và unload thành công. P3 vẫn chờ tích hợp route.
