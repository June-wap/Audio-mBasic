# AI Story Factory — Phase 7 Automation & QA Report (Agent D)

- **Agent:** Agent D — Automation, Integration & QA
- **Branch:** `feature/automation-qa`
- **Contract Baseline SHA:** `5cdc5d60b58bb824773518361401fd013a0dd566` (`origin/feature/core-integration`)
- **Worktree:** `D:/ASF-Worktrees/agent-d-automation`
- **Isolated Runtime:** `ASF_DATA=D:/ASF-Worktrees/agent-d-automation/.runtime/data`, `ASF_PORT=8003` (`127.0.0.1:8003`)
- **Phạm vi:** Audio-Only V1.1 (`Phase 6 Video Render = REMOVED_FROM_SCOPE`)
- **Chế độ thực thi:** 100% Local / Offline / MOCK (không gọi API trả phí, không chứa secret/key)

---

## 1. Tổng hợp 10 Hạng mục Bàn giao

| # | Nhiệm vụ | Module / Test thực thi | Trạng thái |
|---|---|---|---|
| 1 | Production Scheduler | `backend/app/automation/scheduler.py` (SQLite WAL riêng tại `DATA/automation/scheduler.sqlite`, `UNIQUE(schedule_id, window_key)` chống nhân đôi job khi restart) | `DONE` |
| 2 | Batch production 1–20 truyện | `backend/app/automation/batch.py` (`BatchProductionSpec` `quantity=1..20`, `extra="forbid"`, chặn trường video, idempotency) | `DONE` |
| 3 | Production State Machine | `backend/app/automation/state_machine.py` (16 trạng thái thống nhất theo Contract V1.1 §6, kiểm tra chuyển trạng thái, Tier-2 Approval Gate 3 điểm, `audio_stale`) | `DONE` |
| 4 | Worker pool & giới hạn concurrency | `backend/app/automation/pool.py` (`WorkerPool` + `ConcurrencyLimits` giới hạn tổng và theo từng stage `story/quality/audio/export`, đo peak concurrency) | `DONE` |
| 5 | Rate limit & budget interface | `backend/app/automation/limits.py` (`RateLimiter` sliding-window RPM + units/min; `BudgetGuard` reserve/settle/release micro-USD khớp `accounting.py`) | `DONE` |
| 6 | Recovery & retry orchestration | `backend/app/automation/recovery.py` (phân loại lỗi retryable/non-retryable, exponential backoff + deterministic jitter, `RecoveryOrchestrator`) | `DONE` |
| 7 | Metadata & production export | `backend/app/automation/exporter.py` (sinh `metadata.json` P13 audio-only, đóng gói bất biến đủ 8 tệp audio-only + `production_package.json`, chặn `.mp4`, kiểm tra SHA-256, chống path traversal, quét secret) | `DONE` |
| 8 | Integration test fixtures | `tests/fixtures/production_fixtures.py` (`MockAudioEngineFixture` tuân thủ 100% `AudioManifestV11`, cache theo `cache_key`, chunk resume, `make_fault`) | `DONE` |
| 9 | Benchmark batch 5/10/20 jobs | `backend/app/automation/benchmark.py` & `tests/benchmarks/test_batch_benchmark.py` (deterministic seed 5001/5010/5020) | `DONE` |
| 10 | Security, backup/restore & failure injection tests | `tests/integration/test_fault_injection_and_recovery.py`, `tests/integration/test_security_and_backup_restore.py`, `tests/e2e/test_audio_only_v11_ui.py` | `DONE` |

---

## 2. Kết quả Kiểm thử (Test Execution Results)

### 2.1. Pytest (Contract + Integration + Benchmarks + Playwright E2E)
Lệnh chạy:
```powershell
uv run pytest tests/contract/ tests/integration/ tests/benchmarks/ tests/e2e/ -v
```

| Bộ kiểm thử | Số test | Kết quả | Ghi chú |
|---|---:|---|---|
| `tests/contract/test_story_quality_audio_contract.py` | 24 | **24/24 PASSED** | Baseline Contract V1.1 không bị hồi quy |
| `tests/integration/test_automation_core.py` | 8 | **8/8 PASSED** | Scheduler dedup, Batch 1–20, State Machine, WorkerPool, RateLimiter, BudgetGuard, Export Packager |
| `tests/integration/test_fault_injection_and_recovery.py` | 11 | **11/11 PASSED** | 401/429/timeout/invalid_json/out_of_budget/disk_full/worker_kill, mid-story & mid-TTS chunk resume, edit-during-TTS `audio_stale: true` |
| `tests/integration/test_pipeline_e2e_mock.py` | 3 | **3/3 PASSED** | Tách rõ runtime (`Story + Quality`) và `@pytest.mark.integration_audio` (`Story + Quality + Approval Gate + Audio MOCK + Export`) |
| `tests/integration/test_security_and_backup_restore.py` | 4 | **4/4 PASSED** | Host/Origin/CSRF/Session, chống leo thang `MOCK -> LIVE` (`mode_mismatch`), zero secret leakage, backup/restore Core DB + Scheduler DB |
| `tests/benchmarks/test_batch_benchmark.py` | 3 | **3/3 PASSED** | Benchmark deterministic batch 5, 10, 20 jobs |
| `tests/e2e/test_audio_only_v11_ui.py` | 1 | **1/1 PASSED** | Playwright Edge headless trên `http://127.0.0.1:8003`, xác minh nhãn `MOCK`, tải `full_script.json`, sửa chương làm mất hiệu lực duyệt, 0 link `.mp4`, 0 page error |
| **Tổng cộng** | **54** | **54/54 PASSED (100%)** | Thời gian chạy tổng: 156.42s |

### 2.2. Frontend Build Verification
- `npm run build` (`tsc --noEmit && vite build`) trong `frontend/`: **PASS (0 lỗi)**.

---

## 3. Kết quả Benchmark Batch 5 / 10 / 20 Jobs (Offline MOCK)

Đo trên worktree cách ly (`duration=30`, `max_concurrency=4`, `mode=MOCK`, `simulation=true`), lưu chi tiết tại `.runtime/outputs/benchmark_q{5,10,20}.json`:

| Quantity | Seed | Tổng thời gian (s) | Core Story+Quality Batch (s) | Audio+Export Pool (s) | Hoàn tất / Lỗi | Peak Concurrency | Dung lượng Export (bytes) | Throughput (jobs/phút) | Dự phóng 24h (jobs/24h) |
|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| **5** | 5001 | 18.9963 | 15.5935 | 0.3018 | 5 / 0 | 4 | 907,409 (~181 KB/job) | 15.79 | 22,741.3 |
| **10** | 5010 | 26.3769 | 22.1549 | 0.3476 | 10 / 0 | 4 | 1,808,003 (~181 KB/job) | 22.75 | 32,755.9 |
| **20** | 5020 | 52.1887 | 48.0186 | 2.3076 | 20 / 0 | 4 | 3,628,203 (~181 KB/job) | 22.99 | 33,110.6 |

---

## 4. Tuân thủ Quyền Sở Hữu Module & Ràng buộc An toàn

- **Chỉ ghi trong phạm vi Agent D:**
  - `backend/app/automation/*`
  - `tests/fixtures/*`
  - `tests/integration/*`
  - `tests/benchmarks/*`
  - `tests/e2e/*`
  - `docs/agents/AUTOMATION_QA_REPORT.md`
- **Không sửa bất kỳ file nào thuộc Agent A, B, C hoặc vùng đóng băng:**
  - Không sửa `backend/app/story/`, `backend/app/ai/`, `backend/app/audio/`, `backend/app/api.py`, `db.py`, `queue.py`, `worker.py`, `mock.py`.
  - Không tạo migration `006` riêng; không sửa `001..005`.
  - Không sửa `docs/API_CONTRACT.md`, `SCOPE_V1_1.md`, `MODULE_OWNERSHIP.md`, `INTEGRATION_PLAN.md`, `PROJECT_STATUS.md`, `TASKS.md`, `DECISIONS.md` hay 3 tài liệu gốc.
  - Không tự merge vào `main`.

---

## 5. Điểm Phối hợp & Đề xuất cho Agent C (Integration) và Agent A (Story LIVE)

1. **Mount Automation Router (Agent C):** `backend/app/automation/api.py` cung cấp sẵn `router` (`/automation/schedules*`) để Agent C gắn vào `backend/app/api.py` ở bước Integration.
2. **SQLite WAL Connect Listener (Agent C):** `backend/app/db.py` hiện chạy `PRAGMA journal_mode=WAL` trong SQLAlchemy `@event.listens_for(engine, "connect")`. Khi nhiều luồng đồng thời mở kết nối mới trên `NullPool`, hai lời gọi `PRAGMA journal_mode=WAL` song song có thể gây contention ngắn. Khuyến nghị Agent C thiết lập WAL một lần lúc khởi tạo DB thay vì mỗi lần `connect`.
3. **Corpus Dedup trên MOCK Story Batch (Agent A):** `backend/app/story/simulation.py` sinh văn bản mẫu gần giống nhau giữa các truyện trong cùng một lô (`overlap >= 0.8`), khiến `similarity.py` gắn `NEEDS_REVIEW` cho lô `quantity >= 2`. Điều này xác nhận Approval Gate hoạt động đúng; khi Agent A tích hợp Story LIVE (hoặc đa dạng hóa seed template MOCK), luồng duyệt hàng loạt sẽ tự động mở khóa cho toàn lô 1–20 truyện.
4. **Hợp nhất Audio Engine (Agent B + Agent C):** Toàn bộ test integration đầy đủ đã được đánh dấu `@pytest.mark.integration_audio` và dùng `MockAudioEngineFixture` tuân thủ `AudioManifestV11`; sẵn sàng trỏ thẳng sang `backend/app/audio/` ngay khi Agent C hợp nhất nhánh tích hợp.
