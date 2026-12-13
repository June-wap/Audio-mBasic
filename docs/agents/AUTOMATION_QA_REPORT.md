# AI Story Factory — Phase 7 Automation & QA Hardening Report (Agent D)

- **Agent:** Agent D — Automation, Integration & QA
- **Branch:** `feature/automation-qa`
- **Previous Reviewed Commit:** `5e952069cdc52c967d4a49ab8fefda739bf35967`
- **Integration Reference Inspected:** `55f5b437f0273f7fd6b6dafc9dc02a4c5ee6b15c` (Integration Milestone 01 — Audio-Only V1.1)
- **Worktree:** `D:/ASF-Worktrees/agent-d-automation`
- **Isolated Runtime:** `ASF_DATA=D:/ASF-Worktrees/agent-d-automation/.runtime/data`, `ASF_PORT=8003` (`127.0.0.1:8003`)
- **Phạm vi:** Audio-Only V1.1 (`Phase 6 Video Render = REMOVED_FROM_SCOPE`)
- **Chế độ thực thi:** 100% Local / Offline / MOCK (0 API cost, 0 secrets, 0 video, 0 migration mới)

---

## 1. Trạng thái Xử lý Review Findings (`ASF-043` → `ASF-051`)

| Mã Finding | Hạng mục | Triển khai thực tế của Agent D | Trạng thái | Phụ thuộc tích hợp |
|---|---|---|---|---|
| **ASF-043** | Runtime Audio Integration | Tạo `backend/app/automation/audio_adapter.py` (`AudioServiceAdapter`, `RuntimeAudioAdapter` bám sát chữ ký `55f5b43:backend/app/audio/service.py`: `AudioRunRequest`, `enqueue_audio_run`, `resume`, `get_audio_run`, `get_export_file`, `list_tts_usage`). `BatchOrchestrator` mặc định dùng `RuntimeAudioAdapter` — tuyệt đối không dùng `MockAudioEngineFixture` trong production runtime. | `RESOLVED_OFFLINE` | Agent C hợp nhất `55f5b43` vào nhánh tích hợp |
| **ASF-044** | Persistent Budget | Tạo `PersistentBudgetGuard` (SQLite WAL tại `DATA/automation/limits.sqlite`) đồng bộ với `backend/app/ai/accounting.balance` và TTS ledger. Bắt buộc giữ nguyên `reserved` khi chi phí chưa xác định (`unknown:<reason>`), `recover_pending()` khi restart, `reconcile()` khi có số liệu thực, chặn khi `overrun > 0` và an toàn đa luồng (`BEGIN IMMEDIATE`). | `RESOLVED` | Agent C gắn `recover_pending()` lúc startup |
| **ASF-045** | Rate Limit | Tạo `PersistentRateLimiter` (SQLite WAL dùng chung đa tiến trình) đồng bộ `providers.rpm` & bảng `usage` của AI Gateway. **Fail-closed:** mọi provider `LIVE` chưa cấu hình quota bị chặn (`RateLimitConfigError`) trừ khi bật tường minh `allow_safe_live_default=True` (`APPROVED_SAFE_LIVE_DEFAULT`: 5 RPM / 10,000 units/min). | `RESOLVED` | — |
| **ASF-046** | Unified Approval Gate | Cập nhật `verify_audio_entry_gate` trong `backend/app/automation/state_machine.py` để ủy quyền về `backend.app.audio.service.verify_approval_gate` khi module Audio đã tích hợp (Single Source of Truth), kiểm tra đủ 3 điểm (`enqueue`, `claim`, `pre_publish`), chặn `MOCK -> LIVE` (`mode_mismatch`) và chặn publish nếu script thay đổi. | `RESOLVED_OFFLINE` | Agent C kiểm chứng sau khi merge `55f5b43` |
| **ASF-047** | Scheduler Runtime | Nâng cấp `ProductionScheduler` + `SchedulerRuntime` (`start/stop/restart/tick_once/status`): hỗ trợ múi giờ `Asia/Ho_Chi_Minh` (UTC+7 fallback an toàn trên Windows), `misfire_grace_seconds` (`SKIPPED_MISSED`), lease đơn tiến trình (`scheduler_leases`) chống trùng lặp nhiều process, và `reconcile_reserved_triggers()` khôi phục gián đoạn giữa `RESERVED` và enqueue batch bằng đúng `idempotency_key`. | `RESOLVED_OFFLINE` | Agent C mount `automation/api.py` & vòng đời `SchedulerRuntime` |
| **ASF-048** | Duration 30–60 phút | Đồng bộ `duration: 30..60` (mặc định 45) trên `BatchProductionSpec`, `ScheduleSpec`, `benchmark.py`, khớp `55f5b43:backend/app/mock.py`. Bổ sung boundary test `29/30/45/60/61`. | `RESOLVED` | — |
| **ASF-049** | SQLite WAL & Concurrency | Tạo `backend/app/automation/db_utils.py` (`ensure_wal_once`, `connect_automation_sqlite`, `automation_tx`, `retry_sqlite_locked`) thiết lập WAL 1 lần duy nhất và retry có giới hạn khi `SQLITE_BUSY`. Không sửa `backend/app/db.py`. Đề xuất patch 3 dòng cho Agent C tại mục §5. | `RESOLVED_IN_SCOPE` | Agent C áp dụng khuyến nghị trên `backend/app/db.py` |
| **ASF-050** | Real FFmpeg Benchmark | Giữ nguyên fixture benchmark (`tests/benchmarks/test_batch_benchmark.py`) và bổ sung `run_ffmpeg_audio_benchmark` (`tests/benchmarks/test_ffmpeg_runtime_benchmark.py`) chạy `MockTTSProvider` + `ffmpeg` + `ffprobe` thật (`shell=False`), đo batch `5/10/20`, thời gian, CPU, RAM (RSS & Python alloc), dung lượng, cache hit rate và lỗi. Gắn cờ `live_extrapolation_prohibited: true` (không ngoại suy sang LIVE). | `RESOLVED` | — |
| **ASF-051** | Corpus MOCK | Giữ nguyên 100% ngưỡng Quality Gate và `similarity.py`. Xác nhận truyện MOCK trùng lặp giữ trạng thái `NEEDS_REVIEW` và bị Approval Gate chặn. Ghi đề xuất đa dạng hóa fixture cho Agent A tại mục §5. | `COORDINATED` | Agent A đa dạng hóa template trong `story/simulation.py` |

---

## 2. Kết quả Kiểm thử (70/70 Tests PASSED)

Lệnh chạy:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/contract/ tests/integration/ tests/benchmarks/ tests/e2e/ -q
```

| Bộ kiểm thử | Số test | Kết quả | Nội dung kiểm chứng |
|---|---:|---|---|
| `tests/contract/test_story_quality_audio_contract.py` | 24 | **24/24 PASS** | Contract V1.1 baseline không hồi quy |
| `tests/integration/test_automation_core.py` | 8 | **8/8 PASS** | Scheduler dedup, Batch 1–20, State Machine, WorkerPool, Limits, Export Packager |
| `tests/integration/test_phase7_hardening.py` | 13 | **13/13 PASS** | `ASF-043` adapter & fail-explicit, `ASF-044` persistent budget/restart/concurrency/unknown/overrun/reconcile, `ASF-045` fail-closed LIVE & Core sync, `ASF-047` `Asia/Ho_Chi_Minh`/missed/crash recovery/multi-process lease, `ASF-048` duration 29/30/45/60/61, `ASF-049` WAL-once concurrent writes |
| `tests/integration/test_fault_injection_and_recovery.py` | 11 | **11/11 PASS** | 401/429/timeout/invalid_json/out_of_budget/disk_full/worker_kill, mid-story & mid-TTS chunk resume, edit-during-TTS `audio_stale: true` |
| `tests/integration/test_pipeline_e2e_mock.py` | 3 | **3/3 PASS** | Runtime Story+Quality, `@pytest.mark.integration_audio` full V1.1, edit-after-audio invalidation, `ASF-051` dedup keeps `NEEDS_REVIEW` |
| `tests/integration/test_security_and_backup_restore.py` | 4 | **4/4 PASS** | Host/Origin/CSRF/Session, `MOCK -> LIVE` block, zero secret leak, Backup/Restore Core DB + Scheduler DB |
| `tests/benchmarks/test_batch_benchmark.py` | 3 | **3/3 PASS** | Fixture benchmark batch 5/10/20 (`live_extrapolation_prohibited: true`) |
| `tests/benchmarks/test_ffmpeg_runtime_benchmark.py` | 3 | **3/3 PASS** | Real FFmpeg + FFprobe + MockTTS benchmark batch 5/10/20 (`ASF-050`) |
| `tests/e2e/test_audio_only_v11_ui.py` | 1 | **1/1 PASS** | Playwright Edge headless trên `127.0.0.1:8003`, nhãn `MOCK`, 0 link `.mp4`, 0 page error |
| **Tổng cộng** | **70** | **70/70 PASS (100%)** | `frontend` `npm run build`: PASS (0 lỗi) |

---

## 3. Số liệu Benchmark Thực tế (`ASF-050` — Không ngoại suy sang LIVE)

> **Cảnh báo:** Số liệu dưới đây đo trên chế độ **offline MOCK** (`simulation: true`, `mode: "MOCK"`, `live_extrapolation_prohibited: true`) nhằm đánh giá tải cục bộ (SQLite WAL, WorkerPool, FFmpeg/FFprobe, disk I/O, chunk cache). **Không dùng để ngoại suy năng suất API LIVE.**

### 3.1. Real FFmpeg + FFprobe + MockTTSProvider Runtime Benchmark (`duration=45`, `max_concurrency=4`)
File kết quả: `.runtime/outputs/benchmark_ffmpeg_q{5,10,20}.json`

| Batch | Seed | Elapsed (s) | CPU (s) | Peak RSS (MB) | Peak Py Alloc (MB) | Chunks / Cache Hit | Dung lượng Export (B) | Avg/Job (B) | Lỗi | FFmpeg/FFprobe |
|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| **5** | 7005 | 1.2934 | 1.1094 | 92.78 | 1.27 | 50 / 30 (**60.0%**) | 1,563,752 | 312,750 | 0 | Verified |
| **10** | 7010 | 1.4516 | 1.4844 | 93.54 | 1.27 | 100 / 80 (**80.0%**) | 3,125,365 | 312,536 | 0 | Verified |
| **20** | 7020 | 2.0186 | 2.0469 | 94.04 | 1.24 | 200 / 180 (**90.0%**) | 6,250,889 | 312,544 | 0 | Verified |

### 3.2. Offline Fixture Benchmark (Core Story+Quality + Fixture Export, `duration=30`, `max_concurrency=4`)
- `q=5`: 19.00s (Core batch 15.59s), 907 KB, 0 lỗi, `peak_concurrency=4`.
- `q=10`: 26.38s (Core batch 22.15s), 1.81 MB, 0 lỗi, `peak_concurrency=4`.
- `q=20`: 52.19s (Core batch 48.02s), 3.63 MB, 0 lỗi, `peak_concurrency=4`.

---

## 4. Hướng dẫn Tích hợp cho Agent C (Architect / Core Integration)

### 4.1. Dependencies
- **0 package mới** cần thêm vào `pyproject.toml` hoặc `frontend/package.json`.
- Sử dụng `ffmpeg` & `ffprobe` đã có trong CI (`.github/workflows/checks.yml` từ `55f5b43`).

### 4.2. Adapter & API Contract
1. **Mount Automation Router trong `backend/app/api.py`:**
   ```python
   from .automation.api import router as automation_router
   app.include_router(automation_router, prefix=prefix)
   ```
   Endpoints sẵn sàng dưới `/api/v1/automation`:
   - `GET /api/v1/automation/schedules`
   - `POST /api/v1/automation/schedules` (`ScheduleSpec`, `duration: 30..60`, `timezone: "Asia/Ho_Chi_Minh"`)
   - `POST /api/v1/automation/schedules/{schedule_id}/{pause|resume|cancel}`
   - `GET /api/v1/automation/schedules/{schedule_id}/triggers`
2. **Runtime Audio Integration (`ASF-043`):**
   Khi nhánh tích hợp đã có `backend/app/audio/service.py` (từ `55f5b43`), `BatchOrchestrator()` tự động khởi tạo `RuntimeAudioAdapter()` trỏ thẳng sang `backend.app.audio.service` (dùng persistent `audio_runs` & `worker_id`) và `verify_audio_entry_gate()` tự động ủy quyền về `backend.app.audio.service.verify_approval_gate` (`ASF-046`).
3. **Startup / Shutdown Lifecycle (`ASF-044`, `ASF-047`):**
   - Khi khởi động launcher/worker: gọi `PersistentBudgetGuard().recover_pending()` để chuyển mọi reservation `pending` bị gián đoạn thành `unknown:interrupted` (giữ nguyên hold).
   - Khởi động một `SchedulerRuntime(ProductionScheduler(), dispatcher=...).start()` (được bảo vệ bằng `scheduler_leases` chống chạy trùng nhiều process) và gọi `.stop()` khi shutdown.

### 4.3. Khuyến nghị cho Agent C (`ASF-049`) & Agent A (`ASF-051`)
- **Agent C (`backend/app/db.py`):** Chuyển `PRAGMA journal_mode=WAL` ra khỏi `@event.listens_for(engine, "connect")` để chỉ chạy 1 lần lúc khởi tạo DB, tránh contention giữa nhiều kết nối `NullPool` đồng thời.
- **Agent A (`backend/app/story/simulation.py`):** Đa dạng hóa template theo `seed` để lô MOCK 2–20 truyện không trùng 5-gram (hiện `similarity.py` giữ đúng hành vi gắn `NEEDS_REVIEW` và chặn Approval Gate).

---

## 5. Blockers & Ràng buộc Nghiệm thu
- **Không có blocker nội bộ Agent D.**
- **Phụ thuộc bên ngoài trước khi nghiệm thu Runtime Integration:**
  1. Agent C hợp nhất nhánh `feature/automation-qa` với Integration Milestone 01 (`55f5b43`) và mount `automation_router` + `SchedulerRuntime`.
  2. Chạy GitHub Actions CI trên nhánh `feature/automation-qa` sau khi push để xác nhận CI xanh.
- **Tuân thủ tuyệt đối:** 0 file ngoài quyền sở hữu Agent D bị sửa đổi; 0 migration `006` riêng; 0 gọi API trả phí; 0 video/MP4; không merge `main`.
