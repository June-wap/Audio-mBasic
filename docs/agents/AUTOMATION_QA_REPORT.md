# AI Story Factory — Phase 7 Automation Final Hardening & Integration Support Report (Agent D)

- **Agent:** Agent D — Automation, Integration & QA
- **Branch:** `feature/automation-qa`
- **Previous Reviewed Commit:** `139af8c45780d172e4f8ea21f6772f920a9294fe`
- **Target Integration Baseline:** `26826b4ab6ed915910f39bea6105a0b24e11b486` (`integration/audio-only-v1.1`, Milestone 02 — không quay lại `55f5b43`)
- **Worktree:** `D:/ASF-Worktrees/agent-d-automation`
- **Isolated Runtime:** `ASF_DATA=D:/ASF-Worktrees/agent-d-automation/.runtime/data`, `ASF_PORT=8003` (`127.0.0.1:8003`)
- **Phạm vi:** Audio-Only V1.1 (`Phase 6 Video Render = REMOVED_FROM_SCOPE`)
- **Chế độ thực thi:** 100% Local / Offline / MOCK (0 API cost, 0 secrets, 0 video, 0 migration mới, không merge `main`)

---

## 1. Bảng Trạng thái Findings (`ASF-043` → `ASF-059`)

Quy ước trạng thái:
- `FIXED`: Đã sửa hoàn chỉnh mã nguồn trong phạm vi Agent D.
- `VERIFIED_OFFLINE`: Đã kiểm thử thực tế đạt 100% trên môi trường offline/MOCK.
- `PENDING_INTEGRATION`: Chờ Agent C hợp nhất vào nhánh tích hợp `26826b4+` để kiểm chứng runtime liên module.
- `PENDING_LIVE_VALIDATION`: Chờ Project Owner cho phép chạy kiểm chứng với API LIVE thật (có ngân sách & consent).

| Mã | Hạng mục | Trạng thái chi tiết | Mô tả triển khai & bằng chứng |
|---|---|---|---|
| **ASF-043** | Runtime Audio Integration | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_INTEGRATION` | `backend/app/automation/audio_adapter.py` (`RuntimeAudioAdapter`) bám sát `26826b4:backend/app/audio/service.py`. `BatchOrchestrator` mặc định dùng `RuntimeAudioAdapter`, không fallback `MockAudioEngineFixture`. |
| **ASF-044** | Persistent Budget | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_LIVE_VALIDATION` | `PersistentBudgetGuard` (SQLite WAL `DATA/automation/limits.sqlite`) đồng bộ Core accounting, giữ hold `unknown:*` khi chưa biết chi phí, hỗ trợ `reconcile()` và chặn overrun. |
| **ASF-045** | Rate Limit | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_LIVE_VALIDATION` | `PersistentRateLimiter` dùng chung đa tiến trình qua SQLite WAL + Core `providers.rpm` / `usage`. |
| **ASF-046** | Unified Approval Gate | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_INTEGRATION` | `verify_audio_entry_gate()` ủy quyền về `backend.app.audio.service.verify_approval_gate` (gọi `approved_binding()` trên `26826b4`) tại đủ 3 điểm `enqueue`, `claim`, `pre_publish`. |
| **ASF-047** | Scheduler Runtime | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_INTEGRATION` | `ProductionScheduler` + `SchedulerRuntime`: `Asia/Ho_Chi_Minh`, `misfire_grace_seconds`, single-instance `scheduler_leases`, `reconcile_reserved_triggers()` khôi phục gián đoạn giữa `RESERVED` và enqueue. |
| **ASF-048** | Duration 30–60 phút | `FIXED` · `VERIFIED_OFFLINE` | Đồng bộ `30..60` (mặc định 45) + boundary tests `29/30/45/60/61`. |
| **ASF-049** | SQLite WAL & Concurrency | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_INTEGRATION` | `db_utils.py` (`ensure_wal_once`, `automation_tx`, `retry_sqlite_locked`) không sửa `backend/app/db.py`. Đề xuất patch Core WAL cho Agent C tại mục §4.7. |
| **ASF-050** | Real FFmpeg Benchmark | `FIXED` · `VERIFIED_OFFLINE` | Tách biệt benchmark fixture và benchmark FFmpeg/FFprobe thật, đo thời gian/CPU/RSS/disk/cache hit/lỗi, gắn `live_extrapolation_prohibited: true`. |
| **ASF-051** | Corpus MOCK | `VERIFIED_OFFLINE` · `PENDING_INTEGRATION` | Giữ nguyên 100% ngưỡng Quality Gate & `similarity.py`; truyện MOCK trùng giữ `NEEDS_REVIEW`. Chờ Agent A đa dạng hóa fixture nếu cần batch MOCK đa truyện. |
| **ASF-054** | Benchmark Classification & 30/45/60m | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_INTEGRATION` | Phân loại tường minh 3 nhóm: `FIXTURE_BENCHMARK`, `SHORT_AUDIO_FFMPEG_BENCHMARK` (250ms/chunk, `is_full_duration_production=false`), `FULL_DURATION_RUNTIME_BENCHMARK` (30/45/60 phút FFprobe-verified, `drift=0ms`). Báo cáo minh bạch `independent_stories_approved` vs `needs_review_count`. Chờ Agent B/C chạy full-duration qua `RuntimeAudioAdapter` trên `26826b4+`. |
| **ASF-055** | Missing Budget Scope (Fail-Closed) | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_LIVE_VALIDATION` | LIVE chặn cứng (`BudgetConfigError` / `BudgetExceededError` / `ProviderDisabledError`) khi thiếu scope, budget=0, provider không hợp lệ/tắt, chi phí `None`, hết ngân sách hoặc còn overrun. |
| **ASF-056** | Accounting Failure (No Silent Catch) | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_LIVE_VALIDATION` | Thay `except Exception: return` bằng `AccountingVerificationError` (`db_locked`, `db_unavailable`, `accounting_query_error`); chặn provider call khi không xác minh được ngân sách. |
| **ASF-057** | Unified Persistent Accounting | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_INTEGRATION` | Reservation nguyên tử kết hợp Core `usage` + Automation holds trong `BEGIN IMMEDIATE`, loại trừ `core_attempt_id` đã mirror để chống tính trùng, kiểm thử 9 luồng AI+TTS+Automation đồng thời không vượt ngân sách. |
| **ASF-058** | Unified Rate Limit | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_INTEGRATION` | Đếm đủ cả `story_id IS NOT NULL` (không bỏ sót story-scoped usage), chặn provider disabled (`ProviderDisabledError`), chặn LIVE default chưa được Project Owner phê duyệt (`approved_by_owner=True`), kiểm thử đồng thời. |
| **ASF-059** | Lease-Aware Reservation Recovery | `FIXED` · `VERIFIED_OFFLINE` · `PENDING_INTEGRATION` | Thêm `owner_id`, `fencing_token`, `lease_until` trên `budget_reservations`; phân biệt 5 trạng thái (`ACTIVE_LEASE`, `EXPIRED_LEASE`, `INTERRUPTED`, `UNKNOWN_PROVIDER_RESULT`, `SETTLED`). `recover_pending()` chỉ thu hồi lease đã hết hạn, bảo vệ worker đang hoạt động khi startup đồng thời. |

*(Ghi chú: `ASF-052`, `ASF-053` không thuộc phạm vi Automation Agent D — `ASF-052` đã được xử lý tại `2801448` trên nhánh tích hợp `26826b4`.)*

---

## 2. Kết quả Kiểm thử Thực tế (**80/80 PASSED — 100%**)

Lệnh chạy:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/contract/ tests/integration/ tests/benchmarks/ tests/e2e/ -v
```

| Bộ kiểm thử | Số test | Kết quả |
|---|---:|---|
| `tests/contract/test_story_quality_audio_contract.py` | 24 | **24/24 PASS** |
| `tests/integration/test_automation_core.py` | 8 | **8/8 PASS** |
| `tests/integration/test_fault_injection_and_recovery.py` | 11 | **11/11 PASS** |
| `tests/integration/test_phase7_hardening.py` (`ASF-043..049`) | 13 | **13/13 PASS** |
| `tests/integration/test_final_hardening_asf054_059.py` (`ASF-055..059`) | 7 | **7/7 PASS** |
| `tests/integration/test_pipeline_e2e_mock.py` | 3 | **3/3 PASS** |
| `tests/integration/test_security_and_backup_restore.py` | 4 | **4/4 PASS** |
| `tests/benchmarks/test_batch_benchmark.py` (`FIXTURE_BENCHMARK`) | 3 | **3/3 PASS** |
| `tests/benchmarks/test_ffmpeg_runtime_benchmark.py` (`SHORT_AUDIO_FFMPEG_BENCHMARK`) | 3 | **3/3 PASS** |
| `tests/benchmarks/test_full_duration_benchmark.py` (`FULL_DURATION_RUNTIME_BENCHMARK`) | 3 | **3/3 PASS** |
| `tests/e2e/test_audio_only_v11_ui.py` (Playwright Edge `127.0.0.1:8003`) | 1 | **1/1 PASS** |
| **Tổng cộng** | **80** | **80/80 PASS (149.20s)** |

---

## 3. Phân loại Benchmark Minh bạch (`ASF-054`)

> **Ràng buộc:** Mọi benchmark bên dưới chạy `simulation: true`, `mode: "MOCK"`, `live_extrapolation_prohibited: true`. Không ngoại suy sang năng suất LIVE.

### 3.1. `FULL_DURATION_RUNTIME_BENCHMARK` (MP3 30 / 45 / 60 phút thật + FFprobe)
File: `.runtime/outputs/benchmark_full_{30,45,60}m.json`

| Thời lượng | `target_duration_ms` | `actual_duration_ms` (FFprobe) | Drift (ms) | Elapsed (s) | Peak RSS (MB) | Dung lượng MP3 (B) | Codec / SR / Ch |
|---|---:|---:|---:|---:|---:|---:|---|
| **30 phút** | 1,800,000 | **1,800,000** | 0 | 2.3566 | 105.70 | 14,400,620 (~14.4 MB) | mp3 / 24kHz / mono |
| **45 phút** | 2,700,000 | **2,700,000** | 0 | 4.7351 | 105.69 | 21,600,620 (~21.6 MB) | mp3 / 24kHz / mono |
| **60 phút** | 3,600,000 | **3,600,000** | 0 | 6.7612 | 103.31 | 28,800,620 (~28.8 MB) | mp3 / 24kHz / mono |

### 3.2. `SHORT_AUDIO_FFMPEG_BENCHMARK` (250ms/chunk FFmpeg/FFprobe Pool Stress — KHÔNG phải audio 45 phút)
- `is_full_duration_production: false`, `chunk_duration_ms: 250`, `target_duration_ms: 2,700,000`, `actual_duration_ms: 2,500` (FFprobe).
- `q=20`: `elapsed=1.9938s`, `cpu=2.0312s`, `peak_rss=105.96 MB`, `cache_hit_rate=90%` (180/200), `export_stress_units_completed=20`, `independent_stories_approved=1` (tái sử dụng 1 truyện đã duyệt để stress pool, không tuyên bố là 20 truyện độc lập), `error_count=0`.

### 3.3. `FIXTURE_BENCHMARK` (Unit/Integration Stress Harness)
- Báo cáo rõ `independent_stories_approved` và `needs_review_count` thực tế của lô Core MOCK (với template MOCK hiện tại của Agent A, lô `q=5/10/20` có `independent_stories_approved=0`, `needs_review_count=5/10/20` — Quality Gate & `similarity.py` không bị hạ ngưỡng).

---

## 4. Hướng dẫn Tích hợp cho Agent C (Baseline `26826b4ab6ed915910f39bea6105a0b24e11b486`+)

*(Áp dụng trực tiếp trên `integration/audio-only-v1.1` từ commit `26826b4` trở lên; không quay lại `55f5b43`.)*

### 4.1. `RuntimeAudioAdapter`
- Khi `backend/app/audio/service.py` có mặt trên nhánh tích hợp `26826b4`, `BatchOrchestrator()` tự động khởi tạo `RuntimeAudioAdapter()`.
- Luồng thực thi: `enqueue_audio_run(story_id, AudioRunRequest(...), idempotency_key)` → vòng `resume(worker_id)` trên persistent `audio_runs` → `get_export_file(audio_run_id, fname)` → `assemble_production_package(...)`.

### 4.2. `SchedulerRuntime` Lifecycle
- Khởi tạo duy nhất trong launcher/worker process:
  ```python
  from backend.app.automation import ProductionScheduler, SchedulerRuntime
  scheduler = ProductionScheduler(owner_id=WORKER_ID)
  runtime = SchedulerRuntime(scheduler, dispatcher=dispatch_batch_fn, poll_interval_s=5.0)
  runtime.start()  # tự giữ single-instance lease trong `scheduler_leases`
  ```
- Khi shutdown: gọi `runtime.stop()` để nhả lease sạch. Nhiều process cùng gọi `start()` sẽ chỉ có đúng 1 process giữ lease; nếu process chính chết đột ngột, trigger `RESERVED` quá hạn sẽ được khôi phục với đúng `idempotency_key` gốc.

### 4.3. Router Mounting (`backend/app/api.py`)
```python
from .automation.api import router as automation_router
app.include_router(automation_router, prefix=prefix)
```
Mọi route `/api/v1/automation/schedules*` tự động được middleware `guard` bảo vệ (Host `127.0.0.1`, Origin, cookie `asf`, `X-CSRF`, `no-store`, CSP).

### 4.4. Persistent Queue
- `BatchOrchestrator.submit_story_batch()` gọi `queue.submit(StoryBatch(...), idempotency_key)` trên bảng `batches/jobs/steps` hiện có; không tạo hàng đợi song song và không tạo migration mới.

### 4.5. Accounting & Rate Limit Integration (`ASF-055..059`)
- Khi khởi động process: gọi `PersistentBudgetGuard(owner_id=WORKER_ID).recover_pending()` — **chỉ thu hồi lease đã hết hạn** (`lease_until <= now`), không ảnh hưởng worker đang chạy song song.
- Truyền `core_attempt_id` khi mirror bản ghi từ Core `usage` để tránh tính trùng (`ASF-057`).
- Mọi gọi `LIVE` bắt buộc đi qua `PersistentBudgetGuard.reserve(..., mode="LIVE")` và `PersistentRateLimiter.acquire(..., mode="LIVE")` (fail-closed khi thiếu scope/quota, provider tắt, hoặc lỗi Core DB).

### 4.6. Approval Gate (`ASF-046`)
- `verify_audio_entry_gate()` trên `26826b4+` tự động ủy quyền về `backend.app.audio.service.verify_approval_gate()` (gọi `approved_binding()`) tại cả 3 điểm `enqueue`, `claim`, `pre_publish`.

### 4.7. SQLite WAL (`ASF-049`)
- Toàn bộ DB của Automation (`scheduler.sqlite`, `limits.sqlite`) khởi tạo WAL đúng 1 lần qua `ensure_wal_once()`.
- Khuyến nghị Agent C trên `backend/app/db.py`: chỉ chạy `PRAGMA journal_mode=WAL` một lần lúc khởi tạo engine thay vì trong `@event.listens_for(engine, "connect")` để tránh lock contention dưới `NullPool` đa luồng.

### 4.8. Backup & Restore (Core DB + Scheduler DB + Limits DB)
Trong `manage.py backup` / quy trình restore, sao lưu đồng bộ cả 3 SQLite DB bằng **SQLite Online Backup API** (`src.backup(dst)` — tuyệt đối không copy thô file `.sqlite` khi đang ghi WAL):
1. `DATA/database/asf.sqlite` (Core: Story, Quality, AI Gateway, Audio 006)
2. `DATA/automation/scheduler.sqlite` (Schedules, Triggers dedup, Leases)
3. `DATA/automation/limits.sqlite` (Unified Budget Scopes/Reservations, Rate Limit Policies/Events)
- Sau restore: chạy `PRAGMA integrity_check` & `PRAGMA foreign_key_check` trên cả 3 DB, chạy `alembic upgrade head` trên `asf.sqlite`, và gọi `PersistentBudgetGuard().recover_pending()` trước khi mở worker/scheduler.

---

## 5. Blockers & Phạm vi Sở hữu
- **Blocker nội bộ Agent D:** Không có.
- **Phụ thuộc tích hợp:**
  1. Agent C hợp nhất `feature/automation-qa` vào nhánh tích hợp từ baseline `26826b4+`, mount `automation_router`, gắn `SchedulerRuntime` và mở rộng `manage.py backup` cho `scheduler.sqlite` + `limits.sqlite`.
  2. Chạy `FULL_DURATION_RUNTIME_BENCHMARK` tích hợp qua `RuntimeAudioAdapter` (`backend.app.audio.service`) trên nhánh tích hợp `26826b4+` sau khi merge.
  3. Kiểm tra GitHub Actions CI trên nhánh `feature/automation-qa` sau push (máy local không cài `gh` CLI).
- **Tuân thủ sở hữu:** 0 file ngoài vùng sở hữu Agent D bị sửa đổi; 0 migration mới; 0 gọi API trả phí; 0 video/MP4; không merge `main`.
