# Finding V1.2
Bằng chứng gốc ở `V1_2_INTEGRATION_STATUS.md` và `docs/INDEPENDENT_QA_REPORT.md`.
- `V12-033` (HIGH), `V12-034` (MEDIUM), `V12-035` (HIGH): **CLOSED_OFFLINE** (xác nhận lại trên `76a976e` / `6f69af4`).
- `V12-E01` (HIGH — thiếu gói xuất B14): **CLOSED_OFFLINE** (`backend/app/story/script_export.py` nối vào `local.py:final_step()`, `tests/test_script_export_b14.py` PASS).
- `V12-E02` (HIGH — thiếu UI/Queue/Account route cho Batch/Hybrid): **CLOSED_OFFLINE** (`backend/app/script_queue.py`, `009_script_queue.py`, `route.py`, `script_api.py`, `frontend/src/script.tsx`, `tests/test_script_queue.py` & `test_script_only.py` PASS).
- `V12-037` (Ollama Cloud / `unverified_server`): **BLOCKED_NEEDS_OWNER_ACTION** (cần Owner bật Ollama với `OLLAMA_NO_CLOUD=1`).
- `V12-038` (Truyện thật 30/45/60 phút): **BLOCKED** (chờ `V12-037`).
- `V12-039` (Windows CI trên SHA tích hợp cuối): **PENDING_PUSH** (chờ Owner duyệt push `codex/integration-v12-script-only`).
- `V12-040` (Account LIVE quota): **BLOCKED_NEEDS_OWNER_ACTION** (`LIVE_INFERENCE_ENABLED = False`, chờ Owner đăng nhập & duyệt hạn mức).
