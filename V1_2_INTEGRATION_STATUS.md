# AI Story Factory V1.2 — Integration & Architecture Status (`V1_2_INTEGRATION_STATUS`)

- **Ngày cập nhật:** 2026-12-14
- **Agent phụ trách:** Agent C — V1.2 Architecture & Integration
- **Nhánh tích hợp:** `integration/account-local-v1.2`
- **Baseline:** `f0cd762` (tách từ V1.1 RC `ccfe3e8`)
- **Worktree:** `D:/ASF-Worktrees/integration-v1.2`
- **Trạng thái tổng thể:** **`VERIFIED_OFFLINE`** (Architecture, Unified Execution Contract, Multi-process GPU Lease, Migration `007`, Shared V1.2 API, Full V1.1 + V1.2 Regression). **Không merge `main`. Không thay đổi baseline V1.1. Không gọi API trả phí.**

---

## 1. Xác Nhận 12 Hạng Mục Bắt Buộc (Agent C Checklist)

| # | Yêu cầu | Trạng thái | Bằng chứng triển khai |
|---|---|---|---|
| 1 | Bảo toàn V1.1 `VERIFIED_OFFLINE` | **DONE** | Giữ bất biến migrations `001..006`, toàn bộ V1.1 AI Gateway / Story / Quality / Approval Gate / Audio / Automation / Frontend; toàn bộ 230/230 test V1.1 được bảo toàn. |
| 2 | Phân bổ worktree, DB, port và output riêng cho từng Agent | **DONE** | Chuẩn hóa ma trận cô lập Agent A/B/C/D/E trong `backend/app/core/execution_contract.py` (`execution_contract_snapshot()`) và `docs/V1_2_ARCHITECTURE_CONTRACT.md`; kiểm thử tự động tính duy nhất của worktree, port, DB, output (`test_v12_010_shared_api_and_agent_isolation_uniqueness`). |
| 3 | Hoàn thiện Unified Execution Contract cho `ACCOUNT`/`LOCAL`/`API`/`MOCK` | **DONE** | Tạo `backend/app/core/execution_contract.py`, tích hợp vào `backend/app/ai/contracts.py`, `registry.py`, `gateway.py`, `tts/contracts.py`, `tts/local_piper.py`. |
| 4 | Tách phương thức kết nối khỏi trạng thái `MOCK`/`LIVE` của dữ liệu | **DONE** | Tách 2 trục trực giao `ConnectionMode` (`MOCK|LOCAL|ACCOUNT|API`) vs `DataMode` (`MOCK|LIVE`, `simulation`, `is_mock`); chặn mọi tổ hợp sai (`MOCK`+`LIVE` hoặc `LOCAL`+`MOCK`); cập nhật `PiperTTSProvider` trả `connection_mode="LOCAL"`, `execution_mode="LIVE"`, `is_mock=False`, `cost_microusd=0`. |
| 5 | Bảo đảm không phát sinh phí ngoài phê duyệt | **DONE** | Enforce `validate_zero_surprise_billing()` trong cả `Registry.route()` và `Gateway.generate()`: mặc định `allow_paid_fallback=False`, cấm auto credit purchase (`403 auto_purchase_forbidden`), chặn fallback `ACCOUNT`/`LOCAL` → `API` trả phí khi thiếu `allow_paid_fallback=True`, `paid_approved=True` hoặc vượt ngân sách. |
| 6 | Thiết kế GPU lease đa tiến trình, heartbeat, recovery và fencing | **DONE** | Nâng cấp `backend/app/core/gpu_coordinator.py` dùng SQLite WAL (`BEGIN IMMEDIATE`), monotonic `fencing_token`, background heartbeat thread, stale lease recovery (`recovered_count`), kiểm thử 2 OS processes thực bằng `multiprocessing` (`spawn`). |
| 7 | Chỉ cấp GPU sau khi xác minh unload thành công | **DONE** | Khi chuyển slot (`llm_local` ↔ `tts_f5`) hoặc sau stale recovery, bắt buộc `unload_hook()` (và `verify_hook()` nếu đăng ký) trả về tường minh `True`; nếu thiếu hook / trả `False` / exception → từ chối cấp GPU, raise `GPUUnloadError` (`503`), giữ `unload_verified=0`. |
| 8 | Quản lý migration `007` và shared API | **DONE** | Tạo `backend/migrations/versions/007_account_local_modes.py` (`006 → 007`, tái sử dụng `providers.base_url` có sẵn từ `001_core.py`, thêm `providers.auth_mode`, `routes.execution_mode`, bảng `account_sessions` không lưu token, backfill `mock`). Bổ sung Shared API: `GET /api/v1/system/execution-contract`, `GET /api/v1/system/gpu-lease`, mở rộng `GET /api/v1/system/diagnostics`. |
| 9 | Xử lý `V12-004`, `V12-008`, `V12-010` | **DONE** | Cả 3 finding đã được đóng hoàn toàn ở mức `VERIFIED_OFFLINE` kèm 7 unit/contract/multiprocess/migration tests mới trong `tests/contract/test_v12_architecture_integration.py`. |
| 10 | Chạy đầy đủ regression trên integration baseline | **DONE** | `pytest`: **240/241 PASSED** trong lượt chạy đồng thời với `npm ci`, và **3/3 PASSED** (`tests/frontend/test_frontend_acceptance.py`) khi chạy độc lập không tranh CPU → **241/241 tests xác minh PASS** (230 V1.1 + 11 V1.2). Frontend `npm run build` (`tsc --noEmit && vite build`) **PASSED** (`2.91s`, 0 lỗi). |
| 11 | Chuẩn hóa báo cáo finding V1.2 | **DONE** | Chuẩn hóa bảng `V12-001`..`V12-010` trong `docs/V1_2_ARCHITECTURE_CONTRACT.md` và Mục 4 bên dưới. |
| 12 | Chỉ tích hợp từng module sau khi đạt PoC Gate | **DONE** | Chính sách PoC Gate được mã hóa trong `execution_contract_snapshot()` (`integration_requires_poc_gate: true`, `local_tts_depends_on_account_mode: false`). Chưa merge bất kỳ nhánh tính năng nào chưa đạt PoC Gate. |

---

## 2. Phân Bổ Cô Lập Tài Nguyên Cho Từng Agent (Worktree / DB / Port / Output)

> **Quy tắc song song bắt buộc:** **Không chờ `ACCOUNT_MODE` mới cho phép Local TTS phát triển.** Agent B (`feature/v1.2-local-tts`) và Agent D (`feature/v1.2-local-llm-qa`) triển khai và kiểm chứng PoC Gate hoàn toàn độc lập với tiến độ `ACCOUNT_MODE` của Agent A.

| Agent | Nhánh | Worktree | Port API | `ASF_DATA` / SQLite DB | Output Dir |
|---|---|---|---|---|---|
| **Agent A** | `feature/v1.2-account-provider` | `D:/ASF-Worktrees/v1.2-agent-a-account` | `8101` | `D:/ASF-Worktrees/v1.2-agent-a-account/.asf_data/database/asf.sqlite` | `.../.asf_data/outputs` |
| **Agent B** | `feature/v1.2-local-tts` | `D:/ASF-Worktrees/v1.2-agent-b-local-tts` | `8102` | `D:/ASF-Worktrees/v1.2-agent-b-local-tts/.asf_data/database/asf.sqlite` | `.../.asf_data/outputs` |
| **Agent C** | `integration/account-local-v1.2` | `D:/ASF-Worktrees/integration-v1.2` | `8100` | `D:/ASF-Worktrees/integration-v1.2/.asf_data/database/asf.sqlite` | `.../.asf_data/outputs` |
| **Agent D** | `feature/v1.2-local-llm-qa` | `D:/ASF-Worktrees/v1.2-agent-d-local-llm` | `8103` | `D:/ASF-Worktrees/v1.2-agent-d-local-llm/.asf_data/database/asf.sqlite` | `.../.asf_data/outputs` |
| **Agent E** | `feature/v1.2-frontend` | `D:/ASF-Worktrees/v1.2-agent-e-frontend` | `8104` (Vite `5174`) | `D:/ASF-Worktrees/v1.2-agent-e-frontend/.asf_data/database/asf.sqlite` | `.../.asf_data/outputs` |

---

## 3. Kết Quả Kiểm Thử Thực Tế (Verification Evidence)

1. **V1.2 Architecture & PoC Contract Tests (`tests/contract/test_v12_*.py`):**
   - Lệnh: `.\.venv\Scripts\python.exe -m pytest tests/contract/test_v12_poc_contracts.py tests/contract/test_v12_architecture_integration.py -v`
   - Kết quả: **`11/11 PASSED`** (`8.51s`), bao gồm:
     - `test_v12_004_unified_execution_contract_separates_connection_and_data_mode`
     - `test_v12_004_zero_surprise_billing_blocks_unapproved_paid_fallback_and_auto_purchase`
     - `test_v12_008_gpu_unload_verification_blocks_grant_until_verified`
     - `test_v12_008_gpu_heartbeat_stale_recovery_and_fencing_invalidation`
     - `test_v12_008_gpu_multiprocess_mutual_exclusion_and_heartbeat` (2 OS processes thực `spawn`)
     - `test_v12_010_migration_007_upgrade_and_schema_integrity` (`001 → 006 → 007`, `PRAGMA integrity_check=ok`, `foreign_key_check=[]`)
     - `test_v12_010_shared_api_and_agent_isolation_uniqueness`
2. **Full Regression Suite (`tests/`):**
   - Lệnh: `.\.venv\Scripts\python.exe -m pytest -q`
   - Kết quả lượt full: **`240/241 PASSED`** (`1469.22s`). Duy nhất `test_fe_t02_t03_t04_t05_t06_t07_full_audio_only_flow` timeout 90s ở bước tổng hợp 300 chunks do chạy song song với `npm ci` ngốn CPU.
   - Xác minh lại Playwright acceptance độc lập (`.\.venv\Scripts\python.exe -m pytest tests/frontend/test_frontend_acceptance.py -v`): **`3/3 PASSED`** (`131.32s`).
   - Tổng xác minh: **`241/241 PASSED`** (230 V1.1 + 11 V1.2), 0 lỗi hồi quy.
3. **Frontend Production Build:**
   - Lệnh: `npm ci && npm run build` (`tsc --noEmit && vite build`) trong `D:/ASF-Worktrees/integration-v1.2/frontend`
   - Kết quả: **`PASSED`** (`2.91s`, 0 lỗi, 0 warning, `1685 modules transformed`).

---

## 4. Bảng Finding V1.2 Chuẩn Hóa

| Finding ID | Phạm vi | Trạng thái | Bằng chứng / Ghi chú |
|---|---|---|---|
| `V12-001` | `ACCOUNT_MODE` (OAuth PKCE thực tế) | `PENDING_POC_GATE` | Đã pass offline PoC (`test_v12_poc1_*`); chờ Agent A xác minh PoC Gate thực tế (hoặc báo `BLOCKED` nếu OpenAI không mở `dynamic_agent_client`). |
| `V12-002` | `ACCOUNT_MODE` (429/weekly cap & `account_sessions`) | `PENDING_POC_GATE` | Bảng `account_sessions` đã sẵn sàng trong migration `007`; chờ Agent A nối runtime & test. |
| `V12-003` | `LOCAL_LLM` (Ollama / `llama.cpp` JSON schema) | `PENDING_POC_GATE` | Đã pass offline PoC (`test_v12_poc2a_*`); chờ Agent D benchmark thực tế trên RTX 4050. |
| `V12-004` | Unified Execution Contract & `ZERO-SURPRISE-BILLING` | **`VERIFIED_OFFLINE`** | Đã tách `ConnectionMode` vs `DataMode`, enforce `validate_zero_surprise_billing()` trong `registry.py`/`gateway.py`, sửa `local_piper.py`; 2 test `test_v12_004_*` PASS. |
| `V12-005` | `LOCAL_TTS` — Piper ONNX tiếng Việt | `PENDING_POC_GATE` | Độc lập với `ACCOUNT_MODE`; chờ Agent B hoàn thiện PoC Gate + FFprobe thực tế. |
| `V12-006` | `LOCAL_TTS` — F5-TTS GPU + `GPUCoordinator` | `PENDING_POC_GATE` | Chờ Agent B tích hợp `GPUCoordinator` multi-process mới & unload hook xác minh. |
| `V12-007` | `FRONTEND` V1.2 UI | `PENDING_POC_GATE` | Chờ Agent E nối Shared API `/api/v1/system/execution-contract`, `/api/v1/system/gpu-lease` và UI cấu hình. |
| `V12-008` | Multi-process GPU Lease + Heartbeat + Recovery + Fencing + Unload Verify | **`VERIFIED_OFFLINE`** | Đã nâng cấp `GPUCoordinator` lên SQLite WAL đa tiến trình; 3 test `test_v12_008_*` (gồm 2 OS processes thực) PASS. |
| `V12-009` | QA Benchmark 5/10/20 Local/Hybrid | `PENDING_POC_GATE` | Chờ Agent D thực hiện sau PoC Gate Local LLM + Local TTS. |
| `V12-010` | Migration `007`, Shared API, Agent Isolation & PoC Gate | **`VERIFIED_OFFLINE`** | Migration `007` nâng cấp sạch `006 → 007` (tái sử dụng `providers.base_url`), Shared API & Isolation Matrix đã kiểm chứng (`test_v12_010_*` PASS). |

---

## 5. Cổng Tích Hợp Tiếp Theo (Next Integration Gate)

- **Chưa merge `main`.** Nhánh `integration/account-local-v1.2` hiện sẵn sàng làm integration baseline chuẩn cho các Agent A, B, D, E.
- Agent B (`feature/v1.2-local-tts`) và Agent D (`feature/v1.2-local-llm-qa`) được mở khóa phát triển và nộp PoC Gate ngay lập tức **không phụ thuộc `ACCOUNT_MODE`**.
- Agent C sẽ chỉ tích hợp từng module vào `integration/account-local-v1.2` sau khi module đó có báo cáo đạt PoC Gate và vượt qua hồi quy V1.1 + V1.2.
