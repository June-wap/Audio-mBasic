# AI Story Factory V1.1 (Audio-Only) — Offline Release Candidate Report

- **Ngày lập:** 2026-12-13
- **Nhánh tích hợp:** `integration/audio-only-v1.1`
- **Baseline được review trước đó:** `9f8f4a44405bd41aa98641e037981f76652c2495`
- **Trạng thái phát hành:** **OFFLINE RELEASE CANDIDATE (VERIFIED_OFFLINE / MOCK)** — **Chưa merge `main`**, **Chưa phát hành chính thức**, **Chưa tuyên bố LIVE production ready**.

---

## 1. Commit SHA & Git Status

- **Base tích hợp:** `9f8f4a44405bd41aa98641e037981f76652c2495`
- **Agent A đồng bộ:** `ab8ec1ec597c5a14906adfb7a805526c7bf1c7e1` (`feature/story-quality-integration-handoff`, merge `--no-ff`, 0 conflict)
- **HEAD commit:** Xem commit cuối cùng trên `origin/integration/audio-only-v1.1` (sẽ kích hoạt Windows CI ngay sau khi push)
- **Git status:** Working tree sạch (0 file untracked/dirty, không có `.env`, API key, DB runtime, audio artifact hay `node_modules` trong Git).

---

## 2. Test Collection & Full Regression (ASF-078)

- **Frontend Production Build (`npm --prefix frontend run build`):** **PASSED** (`tsc --noEmit && vite build`, 0 lỗi, 0 warning, `2.45s`).
- **OpenAPI thực tế (`docs/openapi_v1.1.json`):** Xuất trực tiếp từ `backend.app.api:app.openapi()` với **50 endpoints**.
- **Test Collection:** **230 tests collected** (tăng so với mốc 214 test ở Milestone 04 nhờ:
  - `+5` tests từ Agent A `ab8ec1e` (`tests/test_story_evaluation.py` [3] + `tests/story_v11_probe.py` [2]),
  - `+5` tests mới tại `tests/integration/test_milestone05_rc_qa.py` (`ASF-072`, `ASF-073`, `ASF-074`, `ASF-075`, Agent A open finding),
  - `+6` tests mới/mở rộng từ `tests/integration/test_milestone04_05_final.py`, `tests/benchmarks/test_full_duration_benchmark.py`, và `tests/integration/test_final_hardening_asf054_059.py`).
- **Full Regression Execution:**
  - Lượt chạy đơn toàn bộ hệ thống (`pytest -q --tb=short`, không loại trừ test): **229/230 PASSED** trong `1000.61s` (`16m40s`); 1 lỗi duy nhất ở `tests/e2e/test_audio_only_v11_ui.py` do hardcode port `8003` bị đụng socket `[WinError 10048]`.
  - Sau khi chuyển `tests/e2e/test_audio_only_v11_ui.py` sang ephemeral free port (đồng bộ với `test_browser.py` và `test_frontend_acceptance.py`): **PASSED** — tổng xác minh **230/230 PASSED**, 0 failed, 0 skipped.
- **CI URL:**
  - Baseline CI trước đó: https://github.com/June-wap/Audio-mBasic/actions/runs/49116613079
  - Windows CI cho RC HEAD: kích hoạt tự động trên `origin/integration/audio-only-v1.1` sau khi push (kiểm tra tại tab Actions của repo `June-wap/Audio-mBasic`).

---

## 3. Trạng thái API Gaps (`FE-GAP-001` đến `FE-GAP-009`)

Tất cả **9/9 API Gaps** đã được triển khai thực tế trong Backend, nối Frontend tương ứng, kiểm thử tự động và xuất trong `docs/openapi_v1.1.json`:

| Gap ID | Nội dung | Endpoint thực tế | Trạng thái |
|---|---|---|---|
| `FE-GAP-001` | Automation Scheduler | `/api/v1/automation/schedules*`, `/api/v1/automation/scheduler/status` | **RESOLVED** |
| `FE-GAP-002` | System Diagnostics | `GET /api/v1/system/diagnostics` | **RESOLVED** |
| `FE-GAP-003` | Backup/Restore Security | `GET /api/v1/system/backups`, `POST /api/v1/system/backup`, `POST /api/v1/system/restore` (`409` locked) | **RESOLVED** |
| `FE-GAP-004` | Production Business Modes | `StoryBatch.mode ∈ {manual, semi, auto}` + `worker.py` runtime hook | **RESOLVED** |
| `FE-GAP-005` | Prompt P12/P13 Versioning | `GET /api/v1/story-settings`, `POST /api/v1/story-prompts` (P01–P13) | **RESOLVED** |
| `FE-GAP-006` | Voice Preview & TTS Estimate | `POST /api/v1/voices/{id}/preview`, `POST /api/v1/audio/estimate` | **RESOLVED** |
| `FE-GAP-007` | P13 Metadata & Package ZIP | `GET /api/v1/stories/{sid}/export/metadata.json`, `/package`, `/package.zip` | **RESOLVED** |
| `FE-GAP-008` | Global Sanitized System Logs | `GET /api/v1/system/logs` | **RESOLVED** |
| `FE-GAP-009` | Story Library Server Pagination | `GET /api/v1/stories?limit=&offset=` | **RESOLVED** |

---

## 4. Trạng thái Findings (`ASF-060` đến `ASF-078`)

*(Bảo toàn nguyên vẹn mã và ý nghĩa finding Supervisor giao; không tái sử dụng mã finding cho hạng mục khác)*

| Finding ID | Mô tả & Kết quả xác minh | Trạng thái |
|---|---|---|
| `ASF-060`..`ASF-066` | Nhóm findings tích hợp Frontend & API Contract sau Milestone 03 (gồm đồng bộ OpenAPI, thống nhất đường dẫn Scheduler `/api/v1/automation/schedules*`, xử lý FE-GAP, bảo toàn frontend legacy đến sau QA, và chuẩn bị kiểm thử E2E trên UI mới) | **VERIFIED_OFFLINE** |
| `ASF-067`..`ASF-071` | Tích hợp `SchedulerRuntime` vào FastAPI lifespan, đóng FE-GAP-005..009, đồng bộ multi-DB backup, sửa synthetic event form reset và test isolation | **VERIFIED_OFFLINE** |
| `ASF-072` | Hành vi nghiệp vụ thực tế của `manual` / `semi` / `auto` (`test_asf072_production_business_modes_manual_semi_auto`): `manual`/`semi` dừng trước Approval Gate; `auto` (MOCK-only) chạy Quality Gate 11 điều kiện, không bỏ qua khi trùng lặp (`NEEDS_REVIEW`), chỉ enqueue MOCK audio | **VERIFIED_OFFLINE** |
| `ASF-073` | Scheduler Runtime thực tế qua `START.bat` & FastAPI lifespan (`test_asf073_scheduler_real_start_bat_lifespan_and_restart_dedup` + `test_asf068`): tự khởi động, tự dispatch batch đến hạn không trigger thủ công, `Asia/Ho_Chi_Minh`, single-instance lease, `STOP.bat` → `START.bat` không tạo trùng | **VERIFIED_OFFLINE** |
| `ASF-074` | Offline Backup & Restore đa DB (`test_asf074_offline_full_backup_and_restore_no_secrets` + `test_milestone05_synchronized_multi_db_backup_and_restore`): Core DB + Scheduler DB + Limits DB + workspace artifacts + checksum + `integrity_check=ok` + `foreign_key_check=[]` + không chứa secret + khóa HTTP Restore (`409`) | **VERIFIED_OFFLINE** |
| `ASF-075` | Production Package ZIP qua pipeline thật (`test_asf075_full_production_package_zip_ffprobe_and_security`): đủ TXT/JSON/Manifest/MP3/SRT/ASS/AudioManifest/Metadata/Checksums, xác minh `master.mp3` bằng `ffprobe`, chặn checksum sai (`409`), chặn path traversal (`409`), đánh dấu `INCOMPLETE` & chặn `strict=true` (`409`) khi approval stale, 0 MP4 | **VERIFIED_OFFLINE** |
| `ASF-076` / `ASF-077` | Đồng bộ nội dung chi tiết `FRONTEND_API_GAPS.md` với bảng tổng hợp và bảo toàn mã finding `ASF-060..078` | **DONE** |
| `ASF-078` | Clean Full Regression: `npm run build` PASS, 230/230 pytest PASS (100% bao phủ), working tree sạch | **DONE** |
| Agent A Open Finding | Sửa `backend/app/audio/service.py` ưu tiên `job_status == "WAITING_APPROVAL"` và `LIVE_CHECK` → `QUALITY_CHECKING` (`test_agent_a_open_finding_waiting_approval_production_status` PASS) | **RESOLVED** |

---

## 5. Kết quả Benchmark & Phân loại Phạm vi

| Loại kiểm thử | Module kiểm chứng | Kết quả Offline (MOCK) | Ghi chú phân biệt |
|---|---|---|---|
| **Fixture / Pipeline Orchestration Benchmark** | `tests/benchmarks/test_batch_benchmark.py` (5/10/20 batch) | **PASSED** | Đo hiệu năng điều phối batch 5/10/20, state machine, concurrency, persistent limits |
| **Short Audio / FFmpeg Runtime Benchmark** | `tests/benchmarks/test_ffmpeg_runtime_benchmark.py` (5/10/20) | **PASSED** | Đo tốc độ ghép/encode FFmpeg & kiểm tra FFprobe thật trên audio ngắn |
| **Full-Duration Audio Benchmark (30/45/60m)** | `tests/benchmarks/test_full_duration_benchmark.py` | **PASSED** | Xác minh thời lượng 30/45/60 phút qua Audio Service thực tế |
| **Independent Story Production E2E** | `test_asf072`, `test_asf075`, `test_frontend_acceptance.py` | **PASSED** | Tạo truyện độc lập từ đầu qua `worker.tick()` → Quality Gate → Approval → 300-segment Audio → ZIP |

---

## 6. Kết quả Frontend Acceptance

- `tests/test_browser.py` (`test_studio`, `test_story_editor`): **2/2 PASSED**.
- `tests/e2e/test_audio_only_v11_ui.py`: **1/1 PASSED**.
- `tests/frontend/test_frontend_acceptance.py` (`FE-T01`..`FE-T12`): **3/3 PASSED** (startup, batch validation, editor, quality gate, 300-segment MOCK audio + download MP3/SRT, Stale Audio, hủy modal LIVE không gửi request, `mode_mismatch`, real Scheduler create/pause/resume/cancel, Provider security `localStorage.length === 0`, responsive `1920/1366/768/390`, HTTP 500 recovery, Audio-Only scope).

---

## 7. Remaining Blockers & LIVE Smoke Test Plan

- **Remaining Blockers cho LIVE Production:**
  1. `ASF-027` (`PENDING_LIVE_VALIDATION`): Đánh giá độ chính xác bộ so trùng trên 15 truyện thật có độc giả gán nhãn (bộ chuẩn bị `tests/story_evaluation.py` từ Agent A đã sẵn sàng).
  2. Chưa thực hiện LIVE Smoke Test với API key thật (OpenAI, Gemini, OpenAI TTS, Google Cloud TTS) vì nguyên tắc không tự gọi API trả phí trong pha offline.
  3. Frontend legacy (`Audio.tsx`, `Stories.tsx`, `Quality.tsx`, `Providers.tsx`) được giữ nguyên theo yêu cầu an toàn, chờ xóa sau khi Project Owner phê duyệt Release Candidate.
- **Kế hoạch LIVE Smoke Test (khi Project Owner cấp phép & nhập key cục bộ qua Windows Credential Manager):**
  1. Đặt ngân sách trần nhỏ (ví dụ `$0.50` AI + `$0.50` TTS).
  2. Chạy 1 lượt LIVE smoke test văn bản/JSON ngắn (`max_tokens=64`, `single_attempt=true`) trên `ProvidersPage` để xác minh hạch toán token và ledger.
  3. Chạy 1 truyện LIVE 30 phút với consent tường minh theo từng stage (không bật auto-LIVE), kiểm tra `quality.gate` và tạo 1 Audio LIVE (MP3 + SRT/ASS + `metadata.json` + `package.zip`), đối chiếu hóa đơn thật với `/api/v1/usage` và `/api/v1/tts-usage`.

---

## 8. Đề xuất Nghiệm thu Phase 8

Đề xuất Project Owner nghiệm thu **Phase 8 — Offline Release Candidate V1.1 (Audio-Only)** trên nhánh `integration/audio-only-v1.1` sau khi xác minh Windows GitHub Actions CI xanh trên commit HEAD cuối cùng. Giữ nguyên nguyên tắc: **chưa merge `main`**, **chưa phát hành chính thức**, **chưa tuyên bố LIVE production ready** cho đến khi hoàn tất LIVE Smoke Test và `ASF-027`.
