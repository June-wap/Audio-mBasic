# AI Story Factory V1.1 (Audio-Only) — Final Offline Release Candidate Report

- **Ngày lập:** 2026-12-14
- **Nhánh tích hợp:** `integration/audio-only-v1.1` (**FEATURE FREEZE**)
- **Baseline RC được kiểm chứng:** `ccfe3e8834ac45779b809097cd2b5f0bb16da5e9`
- **Windows CI Final RC:** https://github.com/June-wap/Audio-mBasic/actions/runs/49185562323 — **PASSED (`completed / success` lúc `2026-12-14T00:49:08Z` trên đúng SHA `ccfe3e8834ac45779b809097cd2b5f0bb16da5e9`)**
- **Trạng thái phát hành:** **FINAL OFFLINE RELEASE CANDIDATE (VERIFIED_OFFLINE / MOCK)** — **Chưa merge `main`**, **Chưa phát hành chính thức**, **Chưa tuyên bố LIVE production ready**.

---

## 1. Commit SHA, Git Status & Windows CI

- **Baseline RC:** `ccfe3e8834ac45779b809097cd2b5f0bb16da5e9`
- **Windows CI lịch sử:** 4 lượt Windows CI liên tiếp trên `integration/audio-only-v1.1` đều **PASSED**, bao gồm lượt Final RC [run 49185562323](https://github.com/June-wap/Audio-mBasic/actions/runs/49185562323) (`completed / success`, `2026-12-14T00:49:08Z`) trên đúng SHA `ccfe3e8834ac45779b809097cd2b5f0bb16da5e9`.
- **Git status:** Working tree sạch (`nothing to commit, working tree clean`; không có `.env`, API key, DB runtime, audio artifact hay `node_modules` trong Git).

---

## 2. Single-Pass Full Regression (`ASF-078` — ĐẠT CHUẨN 1 LƯỢT DUY NHẤT)

- **Frontend Production Build (`npm --prefix frontend run build`):** **PASSED** (`tsc --noEmit && vite build`, `3.08s`, 0 lỗi, 0 warning).
- **OpenAPI thực tế (`docs/openapi_v1.1.json`):** Xuất trực tiếp từ FastAPI với **50 endpoints**.
- **Test Collection (`pytest --collect-only -q`):** **230 tests collected** trong `1.16s`.
- **Single-Pass Execution (`pytest -q --tb=short`, 1 lượt chạy đơn duy nhất không loại trừ test, KHÔNG cộng dồn):**
  - **Kết quả:** **`230 passed, 1 warning in 1368.87s (0:22:48)`** (`0` failed, `0` error, `0` skipped).
  - Cảnh báo duy nhất: `StarletteDeprecationWarning` từ `fastapi.testclient` (đã ghi nhận từ Phase 1).

---

## 3. Bảo toàn chính xác Findings (`ASF-072`, `ASF-080`, `ASF-081`) & Bằng chứng khắc phục

### `ASF-072` — Phân biệt hành vi nghiệp vụ thực tế `Manual / Semi / Auto`
- **Vấn đề:** Ở bản tích hợp đầu, `manual` và `semi` đều chạy giống hệt nhau qua `P01..EXPORT`, chỉ khác tên enum trong `config_snapshot`.
- **Khắc phục (`backend/app/worker.py:_post_export_mode_hook`):**
  - **`manual`:** Tự động tạm dừng (`queue.control(job_id, "pause")` → `PAUSED`) ngay sau khi hoàn tất `P04` (Story Bible & Dàn ý) để người dùng chủ động rà soát và bấm `Resume` viết chương `P06..EXPORT`; sau `EXPORT` dừng tại `NEEDS_QUALITY_CHECK` (`UNCHECKED`, không tự QC, không tự duyệt, không tự Audio).
  - **`semi`** *(mặc định)*: Tự động chạy liền mạch `P01 → P08 → EXPORT` không dừng giữa chừng (bảo toàn 100% contract `5 + 3 * chapters` calls & `ASF-079`), dừng tại điểm người dùng kiểm duyệt & phê duyệt trước khi tạo Audio.
  - **`auto` (MOCK-only):** Tự động chạy `P01 → P08 → EXPORT → Quality Gate (<=2 rewrites, bắt buộc vượt đủ 11 điều kiện quality.gate()) → Approval → Audio MOCK (live_approved=False)`. Khi trùng lặp (`NEEDS_REVIEW`), `auto` dừng an toàn và không bỏ qua Quality Gate.
- **Bằng chứng:** `test_asf072_production_business_modes_manual_semi_auto` + `test_asf079_*` (4/4) + `test_story.py` đều **PASSED** trong lượt single-pass `230/230`.

### `ASF-080` — Scheduler dư trigger giữa các phiên / test
- **Nguyên nhân gốc:** Dữ liệu `DATA/automation/scheduler.sqlite` còn tồn dư lịch cũ giữa các phiên chạy test hoặc không giải phóng/cô lập sạch trước khi `SchedulerRuntime` khởi động trong FastAPI lifespan, dẫn đến dư trigger không mong muốn.
- **Khắc phục:** Dọn sạch `DATA/automation/` trong `tests/conftest.py` giữa các test (`90e70cf`) kết hợp single-instance lease + trigger idempotency/dedup trong `ProductionScheduler` và `SchedulerRuntime`.
- **Bằng chứng:** `test_asf068_scheduler_runtime_automatic_queue_dispatch_and_restart_dedup` và `test_asf073_scheduler_real_start_bat_lifespan_and_restart_dedup` (khởi động lại `STOP.bat` → `START.bat` xác nhận `len(triggers) == 1`, 0 duplicate) **PASSED** trong lượt single-pass `230/230`.

### `ASF-081` — Playwright dư job / xung đột port cố định `8003`
- **Nguyên nhân gốc:** Fixture `server_8003` trong `tests/e2e/test_audio_only_v11_ui.py` gán cứng `port = "8003"`. Khi có tiến trình cũ còn giữ port `8003` (`[WinError 10048]`), Playwright kết nối vào server/DB cũ có sẵn job và truyện dư, gây lỗi trùng lặp similarity và vô hiệu nút `Duyệt bản MOCK`.
- **Khắc phục:** Chuyển `server_8003` sang ephemeral free port (`socket.bind(("127.0.0.1", 0))`, đồng bộ với `test_browser.py` và `test_frontend_acceptance.py`) kết hợp `tmp_path` sạch tại `484835b`.
- **Bằng chứng:** `test_e2e_audio_only_v11_story_quality_approve_and_mock_labels` **PASSED** trong lượt single-pass `230/230`.

---

## 4. Bảng đối chiếu Findings (`ASF-060` đến `ASF-081`)

| Finding ID | Nội dung & Bằng chứng nghiệm thu | Trạng thái |
|---|---|---|
| `ASF-060`..`ASF-066` | Tích hợp Frontend V1.1 (`2585652`), đồng bộ OpenAPI 50 endpoints, thống nhất Scheduler `/api/v1/automation/schedules*`, bảo toàn frontend legacy đến sau QA, Playwright E2E trên UI mới (`6/6` PASS) | **VERIFIED_OFFLINE** |
| `ASF-067` | Test collection audit (`230` tests collected, bảo toàn 100% test từ các phase trước) | **VERIFIED_OFFLINE** |
| `ASF-068` | `SchedulerRuntime` gắn FastAPI lifespan, auto-dispatch vào queue thật + single-instance lease (`test_asf068`) | **VERIFIED_OFFLINE** |
| `ASF-069` | Unified Accounting & persistent budget/rate-limit guard (`test_final_hardening_asf054_059.py`) | **VERIFIED_OFFLINE** |
| `ASF-070` | Clean-room build & verification (`uv sync --frozen`, `npm ci`, `npm run build`) | **VERIFIED_OFFLINE** |
| `ASF-071` | Đồng bộ 6 tài liệu quản trị dự án & kế hoạch LIVE validation | **DONE** |
| `ASF-072` | Hành vi nghiệp vụ thực tế của `Manual / Semi / Auto` (`manual` pause sau `P04`, `semi` dừng trước QC/Approval, `auto` MOCK-only qua 11 điều kiện Quality Gate — `test_asf072`) | **VERIFIED_OFFLINE** |
| `ASF-073` | Scheduler runtime thực tế qua `START.bat` & lifespan + `STOP.bat` restart không trùng (`test_asf073`) | **VERIFIED_OFFLINE** |
| `ASF-074` | Offline Backup & Restore đa DB (`asf.sqlite`, `scheduler.sqlite`, `limits.sqlite`) + artifacts + `integrity_check=ok` + `foreign_key_check=[]` + không lộ secret + khóa HTTP Restore `409` (`test_asf074`) | **VERIFIED_OFFLINE** |
| `ASF-075` | Production Package ZIP qua pipeline thật (`Story -> Quality -> Approval -> Audio -> Subtitle -> Metadata -> ZIP`) + `ffprobe` + `checksums.json` + chặn corrupt/path-traversal/stale `409` + 0 MP4 (`test_asf075`) | **VERIFIED_OFFLINE** |
| `ASF-076` / `ASF-077` | Đồng bộ chi tiết `FRONTEND_API_GAPS.md` với bảng tổng hợp & bảo toàn mã finding `ASF-060..081` | **DONE** |
| `ASF-078` | Single-pass full regression **230/230 PASSED** trong 1 lượt chạy duy nhất (`1368.87s`, 0 fail, 0 skip) | **DONE** |
| `ASF-079` | Ánh xạ `WAITING_APPROVAL` & `LIVE_CHECK` trong `backend/app/audio/service.py` (`test_asf079_*` 4/4 PASS) | **VERIFIED_OFFLINE** |
| `ASF-080` | Khắc phục Scheduler dư trigger (`DATA/automation/` isolation trong `conftest.py` + lease/dedup) | **RESOLVED** |
| `ASF-081` | Khắc phục Playwright dư job / đụng port `8003` (ephemeral free port + `tmp_path` sạch trong `test_audio_only_v11_ui.py`) | **RESOLVED** |

---

## 5. Xác nhận 9/9 API Gaps đã đóng cả Backend và Frontend

| Gap ID | Backend Endpoint | Frontend Integration | Trạng thái |
|---|---|---|---|
| `FE-GAP-001` | `/api/v1/automation/schedules*`, `/automation/scheduler/status` | `SchedulerPage.tsx`, `DashboardPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-002` | `GET /api/v1/system/diagnostics` | `SettingsPage.tsx`, `DashboardPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-003` | `GET /system/backups`, `POST /system/backup`, `POST /system/restore` (`409`) | `SettingsPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-004` | `StoryBatch.mode ∈ {manual, semi, auto}` + `worker.py` | `ProductionStudioPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-005` | `GET /story-settings`, `POST /story-prompts` (P01–P13) | `PromptLibraryPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-006` | `POST /voices/{id}/preview`, `POST /audio/estimate` | `VoicesPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-007` | `/stories/{sid}/export/metadata.json`, `/package`, `/package.zip` | `ExportLibraryPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-008` | `GET /api/v1/system/logs?limit=` | `SystemLogsPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-009` | `GET /api/v1/stories?limit=&offset=` | `StoryLibraryPage.tsx` | **CLOSED (BE + FE)** |

---

## 6. Bảng số liệu Benchmark thực tế (Offline MOCK · `0 USD`)

> **Phân loại trung thực & Giới hạn bắt buộc:**
> 1. Các benchmark dưới đây chạy ở chế độ `MOCK` (`0 USD`, `live_extrapolation_prohibited: true`); **không được dùng để ngoại suy tốc độ hay chi phí LIVE**.
> 2. **Full-Duration Benchmark (30/45/60 phút) là `FFmpeg Silent Audio Encoding Benchmark`** (sử dụng nguồn `anullsrc` để đo tốc độ mã hóa MP3 và xác minh `ffprobe` ở thời lượng thật), **KHÔNG phải benchmark toàn tuyến TTS Production Runtime**.
> 3. **Batch 5/10/20 (`FIXTURE_BENCHMARK`) hiện có `NEEDS_REVIEW` = 5/10/20 (`independent_stories_approved = 0`)** do bộ so trùng phát hiện trùng cốt truyện MOCK — chỉ đo áp lực điều phối queue/export stress, **chưa chứng minh throughput sản xuất 5–20 truyện độc lập hoàn chỉnh**.

### 6.1. Batch Orchestration Fixture Benchmark (`FIXTURE_BENCHMARK`, 30 phút target, concurrency ≤ 4)

| Batch | Truyện độc lập được duyệt | Export stress units (`COMPLETED`) | `NEEDS_REVIEW` (dedup) | `FAILED` | Thời gian (s) | Dung lượng xuất | Chi phí MOCK |
|---|---|---|---|---|---|---|---|
| **5** | **0** *(chưa chứng minh throughput truyện độc lập)* | 5 | **5** | 0 | `7.53s` | `0.88 MB` (`917,695 B`) | `$0.00` |
| **10** | **0** *(chưa chứng minh throughput truyện độc lập)* | 10 | **10** | 0 | `13.75s` | `1.74 MB` (`1,828,573 B`) | `$0.00` |
| **20** | **0** *(chưa chứng minh throughput truyện độc lập)* | 20 | **20** | 0 | `28.32s` | `3.50 MB` (`3,669,351 B`) | `$0.00` |

### 6.2. Short Audio FFmpeg Runtime Benchmark (`SHORT_AUDIO_FFMPEG_BENCHMARK`, FFmpeg + FFprobe thật)

| Batch | Truyện độc lập | `COMPLETED` / `FAILED` | Target / Actual (FFprobe) | Thời gian (s) | CPU (s) | Peak RSS (MB) | Dung lượng xuất | Cache Hit | Chi phí MOCK |
|---|---|---|---|---|---|---|---|---|---|
| **5** | 1 | 5 / 0 | `2700s` / `2.50s` | `1.11s` | `0.50s` | `105.35 MB` | `1.50 MB` | `60%` (`30/50`) | `$0.00` |
| **10** | 1 | 10 / 0 | `2700s` / `2.50s` | `1.61s` | `1.00s` | `105.60 MB` | `3.00 MB` | `80%` (`80/100`) | `$0.00` |
| **20** | 1 | 20 / 0 | `2700s` / `2.50s` | `2.87s` | `1.63s` | `105.30 MB` | `6.00 MB` | `90%` (`180/200`) | `$0.00` |

### 6.3. FFmpeg Silent Audio Encoding Benchmark — `anullsrc` (KHÔNG phải toàn tuyến TTS Production Runtime)

| Target Duration | Actual Duration (FFprobe) | Drift | Thời gian encode (s) | CPU (s) | Peak RSS (MB) | Dung lượng MP3 | FFprobe Verified | Chi phí MOCK |
|---|---|---|---|---|---|---|---|---|
| **30 phút** (`1,800,000 ms`) | `1,800,000 ms` | `0 ms` | `2.79s` | `0.031s` | `105.13 MB` | `13.73 MB` (`14,400,620 B`) | `true` | `$0.00` |
| **45 phút** (`2,700,000 ms`) | `2,700,000 ms` | `0 ms` | `3.57s` | `0.016s` | `105.13 MB` | `20.60 MB` (`21,600,620 B`) | `true` | `$0.00` |
| **60 phút** (`3,600,000 ms`) | `3,600,000 ms` | `0 ms` | `4.61s` | `0.016s` | `105.13 MB` | `27.47 MB` (`28,800,620 B`) | `true` | `$0.00` |

### 6.4. Independent Story Production E2E (Pipeline thật: `worker.tick()` → Audio 300 segments → ZIP)
- Đã kiểm chứng độc lập trên 1 truyện 30 phút (7 chương, 300 segments MockTTSProvider) tại `test_asf072`, `test_asf075`, và `test_fe_t02..t07`: hoàn tất toàn tuyến Story → Quality Gate → Approval → Audio → Subtitle → Metadata P13 → `package.zip` + `ffprobe` hợp lệ với chi phí `$0.00` (MOCK).

---

## 7. Tài liệu chuẩn bị Milestone 06 & Bàn giao Windows RC cho Project Owner

- **Kế hoạch Milestone 06 LIVE Validation (đã rà soát số request & ngân sách theo pipeline thực tế):** `docs/LIVE_VALIDATION_PLAN.md`.
- **Hướng dẫn Project Owner cài đặt & vận hành bản Windows RC:** `docs/RC_WINDOWS_INSTALL_GUIDE.md`.

---

## 8. Remaining Blockers & Đề xuất Nghiệm thu Phase 8

- **Remaining Blockers cho LIVE Production:**
  1. LIVE Smoke Test có phê duyệt với API key thật (OpenAI, Gemini, OpenAI TTS, Google Cloud TTS — Milestone 06).
  2. `ASF-027` (`PENDING_LIVE_VALIDATION`): Đánh giá bộ so trùng trên 15 truyện thật có độc giả gán nhãn.
  3. Throughput thực tế cho 5–20 truyện độc lập hoàn chỉnh (không trùng lặp) cần đo trên corpus độc lập / LIVE Validation.
  4. Dọn file frontend legacy (`Audio.tsx`, `Stories.tsx`, `Quality.tsx`, `Providers.tsx`) sau khi Project Owner chốt RC.
- **Đề xuất:** Windows CI Final RC [run 49185562323](https://github.com/June-wap/Audio-mBasic/actions/runs/49185562323) đã **PASSED (`success`)** cùng single-pass local **230/230 PASSED**. Đề xuất Project Owner **chính thức nghiệm thu Phase 8 (Offline Release Candidate V1.1)** trên `integration/audio-only-v1.1` và chuyển sang **Milestone 06 LIVE Validation** theo `docs/LIVE_VALIDATION_PLAN.md`. Giữ nguyên **FEATURE FREEZE**, không merge `main`, không phát hành chính thức, không tuyên bố LIVE production ready.
