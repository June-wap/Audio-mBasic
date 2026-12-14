# V1.2 SCRIPT ONLY · Offline Verified / HOLD LIVE Release Candidate

## Wave 2 · 14/12/2026 · `76a976e` (QA `a91796d`)

**HOLD (OFFLINE_VERIFIED / BLOCKED_NEEDS_OWNER_ACTION cho LIVE)**. Căn cứ [QA độc lập Wave 2](INDEPENDENT_QA_REPORT.md), [báo cáo preflight LOCAL](REAL_LOCAL_STORY_REPORT.md) và [hướng dẫn tiếng Việt](USER_GUIDE_V1_2_VI.md). Toàn bộ gói mã tích hợp `76a976e` đã đóng `V12-033..035`, `V12-E01` và `V12-E02` ở mức OFFLINE/MOCK với `npm --prefix frontend run build` (**0 lỗi**, `2.04s`) và single-pass full regression **351 passed, 1 warning in 893.43s (0:14:53)**.

| Gate | Trạng thái Wave 2 | Bằng chứng & Điều kiện còn lại |
|---|---|---|
| 1 · Tích hợp | **VERIFIED_OFFLINE** | Đóng `V12-E01` (B14 export), `V12-E02` (Account/Hybrid/Batch/Queue/UI), `009_script_queue.py`, bảo mật OAuth/localhost/path-traversal/zero-billing, frontend build `0` lỗi và single-pass **351/351 PASSED**. Còn chờ Windows CI trên SHA tích hợp. |
| 2 · Truyện thật | **BLOCKED_NEEDS_OWNER_ACTION** | Theo `8e914b2` (`REAL_LOCAL_STORY_REPORT.md`), `ollama.exe` tại `127.0.0.1:11434` chưa chạy với `OLLAMA_NO_CLOUD=1`. Cần Owner bật Ollama đúng cấu hình và chạy `--run-one` 30 phút (QC ≥85, không lỗi High/Critical, đủ gói B14, Owner đọc duyệt) trước khi mở 45/60 phút. |
| 3 · Năng suất | **BLOCKED** | Chờ Gate 2 đạt; sau đó đo batch 5/10/20, scheduler, phục hồi và tỷ lệ đạt QC/ngày. |
| 4 · RC | **HOLD** | Đã đóng `V12-E01`/`V12-E02` ở OFFLINE/MOCK; còn chờ Gate 2–3, thử `INSTALL.bat` trên Windows sạch, Windows CI xanh và nghiệm thu của Owner. |

---

## Wave 1 · 14/12/2026 · 63d78e2

**HOLD**. Căn cứ [QA độc lập](INDEPENDENT_QA_REPORT.md) và [hướng dẫn tiếng Việt](USER_GUIDE_V1_2_VI.md). Lượt 15 test offline đạt chỉ xác nhận các chức năng được nêu trong báo cáo. Bản V1.1 ở dưới là hồ sơ lịch sử riêng.

| Gate | Kết luận ở Wave 1 | Bằng chứng cần bổ sung |
|---|---|---|
| 1 · Tích hợp | PARTIAL | Account toàn tuyến, hồi quy một lượt và Windows CI đúng SHA tích hợp. Đã thử migration, lease và định tuyến offline. |
| 2 · Truyện thật | BLOCKED | Truyện 30 phút, QC ≥85, không lỗi High/Critical hay thiếu/cắt chương, đủ gói B14 và Owner đọc duyệt. Chỉ sau đó thử 45/60 phút. Ghi thời lượng ước tính theo tốc độ đọc. |
| 3 · Năng suất | BLOCKED | Sau Gate 2, đo batch 5, 10, 20, scheduler, phục hồi, số job trùng và số bản thật đạt QC/ngày. |
| 4 · RC | BLOCKED | Đóng V12-E01/E02, cài Windows sạch, build, Playwright, hồi quy cuối, CI và nghiệm thu của Owner. |

Không merge, phát hành hoặc dùng hạn mức tài khoản trong lượt QA này. Không chuyển kết quả 285 test trên mã trước sang HEAD hiện tại.

---

# AI Story Factory V1.1 (Audio-Only) — Final Offline Release Candidate Report

- **Ngày lập:** 2026-12-14
- **Nhánh tích hợp:** `integration/audio-only-v1.1` (FEATURE FREEZE)
- **Baseline được review trước đó:** `ddb2bedc1d0d2ec73623541cd7f74817e3fdc2c6`
- **CI Baseline trước đó:** https://github.com/June-wap/Audio-mBasic/actions/runs/49180240936
- **Trạng thái phát hành:** **FINAL OFFLINE RELEASE CANDIDATE (VERIFIED_OFFLINE / MOCK)** — **Chưa merge `main`**, **Chưa phát hành chính thức**, **Chưa tuyên bố LIVE production ready**.

---

## 1. Commit SHA, Git Status & Windows CI

- **Baseline:** `ddb2bedc1d0d2ec73623541cd7f74817e3fdc2c6`
- **HEAD Commit:** Commit mới nhất trên `origin/integration/audio-only-v1.1` sau lượt push nghiệm thu Final RC (kích hoạt Windows GitHub Actions CI tự động trên đúng HEAD SHA).
- **Git status:** Working tree sạch (`nothing to commit, working tree clean`; không có `.env`, API key, DB runtime, audio artifact hay `node_modules` trong Git).

---

## 2. Single-Pass Full Regression (`ASF-078` — ĐẠT CHUẨN 1 LƯỢT DUY NHẤT)

- **Frontend Production Build (`npm --prefix frontend run build`):** **PASSED** (`tsc --noEmit && vite build`, `3.08s`, 0 lỗi, 0 warning).
- **OpenAPI thực tế (`docs/openapi_v1.1.json`):** Xuất trực tiếp từ FastAPI với **50 endpoints**.
- **Test Collection (`pytest --collect-only -q`):** **230 tests collected** trong `1.16s`.
- **Single-Pass Execution (`pytest -q --tb=short`, không loại trừ test, KHÔNG cộng dồn kết quả):**
  - **Kết quả:** **`230 passed, 1 warning in 1368.87s (0:22:48)`** (`0` failed, `0` error, `0` skipped).
  - Cảnh báo duy nhất là `StarletteDeprecationWarning` từ `fastapi.testclient` (đã biết từ Phase 1).

---

## 3. Nguyên nhân gốc & Bằng chứng khắc phục `ASF-080` và `ASF-081`

### `ASF-080` — Lỗi tranh chấp port cố định `8003` (`[WinError 10048]`) trên `test_audio_only_v11_ui.py`
- **Nguyên nhân gốc:** Fixture `server_8003` trong `tests/e2e/test_audio_only_v11_ui.py` gán cứng `port = "8003"`. Khi có tiến trình trước hoặc chạy song song/khởi động lại dịch vụ giữ port `8003`, Uvicorn báo `[WinError 10048]` và trình duyệt kết nối nhầm sang DB cũ có truyện trùng, khiến nút `Duyệt bản MOCK` bị vô hiệu.
- **Khắc phục:** Chuyển `server_8003` sang cấp phát ephemeral free port qua `socket.bind(("127.0.0.1", 0))` (đồng bộ với `test_browser.py` và `test_frontend_acceptance.py`).
- **Bằng chứng:** `test_e2e_audio_only_v11_story_quality_approve_and_mock_labels` **PASSED** ngay trong lượt single-pass `230/230`.

### `ASF-081` — Phân biệt hành vi nghiệp vụ thực tế giữa `manual`, `semi`, và `auto` (`ASF-072`)
- **Nguyên nhân gốc:** Ở bản trước, `manual` và `semi` đều chạy giống hệt nhau qua `P01..EXPORT` và cùng dừng tại `NEEDS_QUALITY_CHECK`, chỉ khác tên enum trong `config_snapshot`.
- **Khắc phục (`backend/app/worker.py:_post_export_mode_hook`):**
  - **`manual`:** Tự động tạm dừng (`queue.control(job_id, "pause")` → `PAUSED`) ngay sau khi hoàn tất `P04` (Story Bible & Dàn ý) để người dùng chủ động kiểm tra và bấm `Resume` viết chương `P06..EXPORT`; sau `EXPORT` dừng ở `NEEDS_QUALITY_CHECK` (`UNCHECKED`, không tự QC, không tự duyệt, không tự Audio).
  - **`semi`** *(mặc định)*: Tự động chạy liền mạch `P01 → P08 → EXPORT` không dừng giữa chừng (bảo toàn 100% contract số lượt AI calls `5 + 3 * chapters` và trạng thái `NEEDS_QUALITY_CHECK` của Phase 3/4 & `ASF-079`), dừng tại điểm người dùng kiểm duyệt & phê duyệt trước khi tạo Audio.
  - **`auto` (MOCK-only):** Tự động chạy `P01 → P08 → EXPORT → Quality Gate (<=2 rewrites, bắt buộc vượt đủ 11 điều kiện quality.gate()) → Approval → Audio MOCK (live_approved=False)`. Khi trùng lặp (`NEEDS_REVIEW`), `auto` dừng an toàn và không bỏ qua Quality Gate.
- **Bằng chứng:** `test_asf072_production_business_modes_manual_semi_auto` + `test_asf079_*` (4/4) + `test_story.py` đều **PASSED** trong lượt single-pass `230/230`.

---

## 4. Bảng đối chiếu Findings (`ASF-060` đến `ASF-081`)

| Finding ID | Nội dung & Bằng chứng nghiệm thu | Trạng thái |
|---|---|---|
| `ASF-060`..`ASF-066` | Tích hợp Frontend V1.1 (`2585652`), đồng bộ OpenAPI 50 endpoints, thống nhất Scheduler `/api/v1/automation/schedules*`, bảo toàn frontend legacy đến sau QA, Playwright E2E trên giao diện mới (`6/6` PASS) | **VERIFIED_OFFLINE** |
| `ASF-067` | Test collection audit (230 tests collected, không thất lạc test từ các phase trước) | **VERIFIED_OFFLINE** |
| `ASF-068` | `SchedulerRuntime` gắn FastAPI lifespan, auto-dispatch vào queue thật + single-instance lease (`test_asf068`) | **VERIFIED_OFFLINE** |
| `ASF-069` | Unified Accounting & persistent budget/rate-limit guard (`test_final_hardening_asf054_059.py`) | **VERIFIED_OFFLINE** |
| `ASF-070` | Clean-room build & verification (`uv sync --frozen`, `npm ci`, `npm run build`) | **VERIFIED_OFFLINE** |
| `ASF-071` | Đồng bộ 6 tài liệu quản trị dự án & kế hoạch LIVE validation | **DONE** |
| `ASF-072` | Hành vi nghiệp vụ thực tế của `manual / semi / auto` (`test_asf072_production_business_modes_manual_semi_auto`) | **VERIFIED_OFFLINE** |
| `ASF-073` | Scheduler runtime thực tế qua `START.bat` & lifespan + `STOP.bat` restart không trùng (`test_asf073`) | **VERIFIED_OFFLINE** |
| `ASF-074` | Offline Backup & Restore đa DB (`asf.sqlite`, `scheduler.sqlite`, `limits.sqlite`) + artifacts + `integrity_check=ok` + `foreign_key_check=[]` + không lộ secret + khóa HTTP Restore `409` (`test_asf074`) | **VERIFIED_OFFLINE** |
| `ASF-075` | Production Package ZIP qua pipeline thật (`Story -> Quality -> Approval -> Audio -> Subtitle -> Metadata -> ZIP`) + `ffprobe` + `checksums.json` + chặn corrupt/path-traversal/stale `409` + 0 MP4 (`test_asf075`) | **VERIFIED_OFFLINE** |
| `ASF-076` / `ASF-077` | Đồng bộ chi tiết `FRONTEND_API_GAPS.md` với bảng tổng hợp & bảo toàn mã finding `ASF-060..081` | **DONE** |
| `ASF-078` | Single-pass full regression **230/230 PASSED** trong 1 lượt chạy duy nhất (`1368.87s`, 0 fail, 0 skip) | **DONE** |
| `ASF-079` | Ánh xạ `WAITING_APPROVAL` & `LIVE_CHECK` trong `backend/app/audio/service.py` (`test_asf079_*` 4/4 PASS) | **VERIFIED_OFFLINE** |
| `ASF-080` | Khắc phục đụng port `8003` (`[WinError 10048]`) bằng ephemeral port trong `test_audio_only_v11_ui.py` | **RESOLVED** |
| `ASF-081` | Phân biệt hành vi nghiệp vụ thực tế `manual` (pause sau `P04`) vs `semi` (chạy liền mạch đến `EXPORT`) vs `auto` | **RESOLVED** |

---

## 5. Xác nhận 9/9 API Gaps đã đóng cả Backend và Frontend

| Gap ID | Backend Endpoint | Frontend Integration | Trạng thái |
|---|---|---|---|
| `FE-GAP-001` | `/api/v1/automation/schedules*`, `/automation/scheduler/status` | `SchedulerPage.tsx`, `DashboardPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-002` | `GET /api/v1/system/diagnostics` | `SettingsPage.tsx`, `DashboardPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-003` | `GET /system/backups`, `POST /system/backup`, `POST /system/restore` (`409`) | `SettingsPage.tsx` (Backup + cảnh báo Restore offline) | **CLOSED (BE + FE)** |
| `FE-GAP-004` | `StoryBatch.mode ∈ {manual, semi, auto}` + `worker.py` | `ProductionStudioPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-005` | `GET /story-settings`, `POST /story-prompts` (P01–P13) | `PromptLibraryPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-006` | `POST /voices/{id}/preview`, `POST /audio/estimate` | `VoicesPage.tsx` (nghe thử MOCK 0 USD, khóa LIVE) | **CLOSED (BE + FE)** |
| `FE-GAP-007` | `/stories/{sid}/export/metadata.json`, `/package`, `/package.zip` | `ExportLibraryPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-008` | `GET /api/v1/system/logs?limit=` | `SystemLogsPage.tsx` | **CLOSED (BE + FE)** |
| `FE-GAP-009` | `GET /api/v1/stories?limit=&offset=` | `StoryLibraryPage.tsx` | **CLOSED (BE + FE)** |

---

## 6. Bảng số liệu Benchmark thực tế (Offline MOCK · `0 USD`)

*(Đo trực tiếp từ `.runtime/outputs/benchmark_*.json` trên Windows 11, Python 3.12, FFmpeg/FFprobe thật; **cấm ngoại suy sang tốc độ hay chi phí LIVE** — `live_extrapolation_prohibited: true`)*

### 6.1. Batch Orchestration Fixture Benchmark (`FIXTURE_BENCHMARK`, 30 phút target, concurrency ≤ 4)

| Batch | Truyện độc lập được duyệt | `COMPLETED` (stress units) | `NEEDS_REVIEW` (dedup) | `FAILED` | Thời gian (s) | Dung lượng xuất | Chi phí MOCK |
|---|---|---|---|---|---|---|---|
| **5** | 0 *(dedup phát hiện trùng MOCK)* | 5 | 5 | 0 | `7.53s` | `0.88 MB` (`917,695 B`) | `$0.00` |
| **10** | 0 *(dedup phát hiện trùng MOCK)* | 10 | 10 | 0 | `13.75s` | `1.74 MB` (`1,828,573 B`) | `$0.00` |
| **20** | 0 *(dedup phát hiện trùng MOCK)* | 20 | 20 | 0 | `28.32s` | `3.50 MB` (`3,669,351 B`) | `$0.00` |

### 6.2. Short Audio FFmpeg Runtime Benchmark (`SHORT_AUDIO_FFMPEG_BENCHMARK`, FFmpeg + FFprobe thật)

| Batch | Truyện độc lập | `COMPLETED` / `FAILED` | Target / Actual (FFprobe) | Thời gian (s) | CPU (s) | Peak RSS (MB) | Dung lượng xuất | Cache Hit | Chi phí MOCK |
|---|---|---|---|---|---|---|---|---|---|
| **5** | 1 | 5 / 0 | `2700s` / `2.50s` | `1.11s` | `0.50s` | `105.35 MB` | `1.50 MB` | `60%` (`30/50`) | `$0.00` |
| **10** | 1 | 10 / 0 | `2700s` / `2.50s` | `1.61s` | `1.00s` | `105.60 MB` | `3.00 MB` | `80%` (`80/100`) | `$0.00` |
| **20** | 1 | 20 / 0 | `2700s` / `2.50s` | `2.87s` | `1.63s` | `105.30 MB` | `6.00 MB` | `90%` (`180/200`) | `$0.00` |

### 6.3. Full-Duration Audio Runtime Benchmark (`FULL_DURATION_RUNTIME_BENCHMARK`, 24kHz mono MP3 + FFprobe thật)

| Target Duration | Actual Duration (FFprobe) | Drift | Thời gian (s) | CPU (s) | Peak RSS (MB) | Dung lượng MP3 | FFprobe Verified | Chi phí MOCK |
|---|---|---|---|---|---|---|---|---|
| **30 phút** (`1,800,000 ms`) | `1,800,000 ms` | `0 ms` | `2.79s` | `0.031s` | `105.13 MB` | `13.73 MB` (`14,400,620 B`) | `true` | `$0.00` |
| **45 phút** (`2,700,000 ms`) | `2,700,000 ms` | `0 ms` | `3.57s` | `0.016s` | `105.13 MB` | `20.60 MB` (`21,600,620 B`) | `true` | `$0.00` |
| **60 phút** (`3,600,000 ms`) | `3,600,000 ms` | `0 ms` | `4.61s` | `0.016s` | `105.13 MB` | `27.47 MB` (`28,800,620 B`) | `true` | `$0.00` |

### 6.4. Independent Story Production E2E (Full Pipeline `worker.tick()` → Audio 300 segments → ZIP)
- Kiểm chứng độc lập tại `test_asf072`, `test_asf075`, và `test_fe_t02..t07`: 1 truyện độc lập 30 phút (7 chương, 300 segments TTS) hoàn tất từ đầu đến cuối qua Quality Gate + Approval + MP3/SRT/ASS + `metadata.json` + `package.zip` với `ffprobe` hợp lệ và chi phí `$0.00` (MOCK).

---

## 7. Tài liệu chuẩn bị Milestone 06 & Cài đặt Windows RC

- Kế hoạch nghiệm thu LIVE (`OpenAI`, `Gemini`, `OpenAI TTS`, `Google Cloud TTS`, ngân sách trần, điều kiện dừng, kiểm soát `unknown` usage, đối chiếu hóa đơn, đánh giá 15 truyện thật `ASF-027`): **`docs/LIVE_VALIDATION_PLAN.md`**.
- Hướng dẫn Project Owner cài đặt, chạy và kiểm tra bản Offline RC trên Windows 10/11: **`docs/RC_WINDOWS_INSTALL_GUIDE.md`**.

---

## 8. Remaining Blockers & Đề xuất Nghiệm thu Phase 8

- **Remaining Blockers cho phát hành chính thức LIVE:**
  1. Chưa thực hiện LIVE Smoke Test có phê duyệt với API key thật (Milestone 06 — `docs/LIVE_VALIDATION_PLAN.md`).
  2. `ASF-027` (`PENDING_LIVE_VALIDATION`): Đánh giá độ chính xác bộ so trùng trên 15 truyện thật có độc giả gán nhãn.
  3. Xác minh Windows GitHub Actions CI xanh trên commit HEAD mới nhất của `integration/audio-only-v1.1`.
  4. Dọn file frontend legacy (`Audio.tsx`, `Stories.tsx`, `Quality.tsx`, `Providers.tsx`) sau khi Project Owner chốt RC.
- **Đề xuất:** **CHẤP THUẬN NGHIỆM THU PHASE 8 (OFFLINE RELEASE CANDIDATE V1.1 — AUDIO-ONLY)** trên `integration/audio-only-v1.1` sau khi Windows CI xanh trên HEAD mới nhất, và chuyển sang **Milestone 06 LIVE Validation** theo phê duyệt của Project Owner. Không merge `main`, không phát hành chính thức, không tuyên bố LIVE production ready.
