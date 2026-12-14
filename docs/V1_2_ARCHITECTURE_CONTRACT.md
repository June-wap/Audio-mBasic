# AI Story Factory V1.2 — Kiến Trúc & Hợp Đồng `Account & Local AI Edition`

- **Phiên bản:** `V1.2-account-local` (Audio-Only; Phase 6 Video Render giữ nguyên `REMOVED_FROM_SCOPE`)
- **Nhánh tích hợp V1.2:** `integration/account-local-v1.2` (baseline PoC `f0cd762`, tách từ V1.1 RC `ccfe3e8834ac45779b809097cd2b5f0bb16da5e9`)
- **Nguyên tắc bất biến:** Bảo toàn 100% V1.1 `VERIFIED_OFFLINE` (`AI Gateway`, `Story Engine`, `Quality Engine`, `Approval Gate 3 điểm`, `Audio Engine`, `migrations 001..006`). Không merge `main`, không tự ý thay đổi baseline V1.1, không gọi API trả phí.

---

## 1. Unified Execution Contract (Tách Độc Lập 2 Trục — Đóng `V12-004`)

Module chuẩn: `backend/app/core/execution_contract.py`.

Mọi công đoạn (`P01`–`P13` và `TTS`) tách biệt hoàn toàn **2 trục độc lập**:
1. **Trục 1 — Phương thức kết nối (`ConnectionMode`):** `MOCK | LOCAL | ACCOUNT | API` (ánh xạ 1–1 tới `AuthMode`: `MOCK | LOCAL_LOOPBACK | OAUTH_SIWC | API_KEY`).
2. **Trục 2 — Trạng thái dữ liệu (`DataMode`):** `MOCK` (`simulation=true`, `is_mock=true`) vs `LIVE` (`simulation=false`, `is_mock=false`).

| `ConnectionMode` | `AuthMode` | `DataMode` | `simulation` / `is_mock` | Chi phí API phát sinh | Nguồn xác thực |
|---|---|---|---|---|---|
| `MOCK` | `MOCK` | `MOCK` | `true` | `$0` | Không cần |
| `LOCAL` | `LOCAL_LOOPBACK` | `LIVE` | `false` | `$0` | Loopback `127.0.0.1` / `localhost` |
| `ACCOUNT` | `OAUTH_SIWC` | `LIVE` | `false` | `$0` ngoài gói Plus/Pro | OAuth Token trong `WindowsVault` (`ASF:oauth:openai`) |
| `API` | `API_KEY` | `LIVE` | `false` | Theo đơn giá (hoặc `$0` Gemini Free Tier) | API Key trong `WindowsVault` (`ASF:ai:*`, `ASF:tts:*`) |

### Quy tắc bất biến chống phát sinh phí ngoài phê duyệt (`ZERO-SURPRISE-BILLING`)
1. **No Unapproved Paid Fallback:** Khi `ACCOUNT` hết hạn mức (`429` / weekly cap) hoặc `LOCAL` lỗi kết nối, hệ thống **tuyệt đối không tự chuyển sang `API` trả phí** trừ khi đồng thời thỏa mãn: `allow_fallback === true`, `allow_paid_fallback === true`, `paid_approved === true` (model nằm trong `approved_models`), và ngân sách phê duyệt còn đủ (`validate_zero_surprise_billing()`).
2. **No Auto Credit Purchase:** Cấm tuyệt đối tự mua thêm credit hoặc bật overage billing (`auto_purchase_credits_allowed === false`).
3. **No Mode Contamination:** Cấm gán `DataMode="LIVE"` cho `ConnectionMode="MOCK"` và ngược lại; cấm trộn `MOCK` với chế độ thực trong cấu hình fallback.
4. **No Cookie / Undocumented API:** Cấm tuyệt đối đọc cookie trình duyệt, `edge-tts`, hay gọi endpoint nội bộ không công bố.
5. **Approval Gate giữ nguyên:** Kịch bản `MOCK` không bao giờ kích hoạt Audio ở `LOCAL`/`API`/`ACCOUNT` nếu chưa qua Quality Gate & Approval hợp lệ.

---

## 2. Hợp Đồng OAuth 2.0 + PKCE cho `ACCOUNT` (OpenAI SIWC)

- **Endpoint chính thức:** `https://auth.openai.com/oauth/authorize`, `https://auth.openai.com/oauth/token`, `https://auth.openai.com/oauth/revoke`, resource `https://api.openai.com/v1`.
- **Client & PKCE:** `client_id = "dynamic_agent_client"`, `code_challenge_method = "S256"`, random `state` chống CSRF, loopback redirect `http://127.0.0.1:<port>/api/v1/auth/openai/callback`.
- **Scopes:** `openid profile email offline_access chatgpt.tokens.use.direct`.
- **Vòng đời Credential (`WindowsVault`):** Token JSON lưu độc quyền tại `ASF:oauth:openai`; tuyệt đối không lưu `access_token` / `refresh_token` vào SQLite (`account_sessions` chỉ lưu metadata phiên), log, manifest hay API response.
- **Quota Control:** Khi gặp `429` / `quota_exceeded`: chuyển trạng thái `QUOTA_EXHAUSTED` kèm `retry_after`, dừng worker lịch sự (`WAITING_RETRY` / `PAUSED`), không fallback ngầm sang API trả phí.

---

## 3. Hợp Đồng Điều Phối GPU / VRAM Đa Tiến Trình (`RTX 4050 6 GB` — Đóng `V12-008`)

Module chuẩn: `backend/app/core/gpu_coordinator.py`.

Trên máy đích `RTX 4050 Laptop (6 GB VRAM)`, `Ollama` (LLM ~4.7 GB VRAM) và `F5-TTS` (TTS ~3.5 GB VRAM) **không thể chiếm GPU đồng thời**. `GPUCoordinator` triển khai:
- **Multi-process SQLite WAL Lease:** Lưu trạng thái tại `DATA/automation/gpu_lease.sqlite` (hoặc `ASF_GPU_LEASE_DB`), giao dịch `BEGIN IMMEDIATE`, `PRAGMA journal_mode=WAL`, `busy_timeout=5000`.
- **Monotonic Fencing Token:** Mỗi lần cấp lease mới hoặc thu hồi lease hết hạn đều tăng `fencing_token` đơn điệu (`+1`). Mọi thao tác `renew()`, `verify_fencing()`, `release()` bắt buộc khớp `(owner_id, fencing_token)`.
- **Background Heartbeat:** Luồng nền định kỳ gia hạn `lease_until = now + lease_ttl_s` và cập nhật `heartbeat_at`.
- **Stale Lease Recovery:** Khi tiến trình giữ GPU crash/treo vượt quá `lease_until`, tiến trình kế tiếp tự động thu hồi lease, tăng `fencing_token`, tăng `recovered_count`, và đánh dấu `unload_verified = 0`.
- **Strict Unload Verification (Bắt buộc trước khi cấp GPU):**
  - Khi chuyển slot (`llm_local` ↔ `tts_f5`) hoặc sau khi phục hồi lease hết hạn: **chỉ cấp GPU sau khi `unload_hook()` (và `verify_hook()` nếu đăng ký) đều trả về tường minh `True`**.
  - Nếu thiếu hook, hook trả về `False`/`None`, hoặc ném ngoại lệ: **từ chối cấp GPU**, trả `GPUUnloadError` (HTTP `503`), giữ `last_slot` và `unload_verified = 0` để lượt sau bắt buộc xác minh lại.
- **`PiperTTSProvider` (CPU ONNX):** Không cần khóa GPU (`uses_gpu = False`), chạy độc lập trên CPU.

---

## 4. Migration `007_account_local_modes.py` & Shared API (Đóng `V12-010`)

- **Migration `007` (`backend/migrations/versions/007_account_local_modes.py`, `down_revision = "006"`):**
  - Bảo toàn bất biến `001..006`.
  - Tái sử dụng cột `providers.base_url` đã có sẵn từ `001_core.py` (tránh lỗi duplicate column).
  - Thêm `providers.auth_mode TEXT NOT NULL DEFAULT 'API_KEY'`.
  - Thêm `routes.execution_mode TEXT NOT NULL DEFAULT 'API'`.
  - Tạo bảng `account_sessions(provider, auth_mode, account_id, email, scope, status, quota_reset_at, updated_at)` — **không chứa cột token**.
  - Backfill an toàn cho bản ghi `mock` của V1.1 (`auth_mode='MOCK'`, `execution_mode='MOCK'`).
- **Shared API V1.2 (`backend/app/api.py`, tương thích ngược 100% V1.1):**
  - `GET /api/v1/system/execution-contract` — trả Unified Execution Contract, chính sách Zero-Surprise-Billing, và ma trận cô lập Agent.
  - `GET /api/v1/system/gpu-lease` — trả trạng thái `GPUCoordinator` đa tiến trình (`active_slot`, `fencing_token`, `lease_until`, `unload_verified`, `recovered_count`).
  - `GET /api/v1/system/diagnostics` — giữ nguyên schema V1.1, bổ sung `gpu_lease` và `v12_contract_version: "1.2.0"`.

---

## 5. Phân Bổ Worktree, Database, Port & Output Riêng Cho Từng Agent

Mỗi Agent chạy độc lập hoàn toàn qua biến môi trường `ASF_DATA`, không dùng chung DB, port, hay thư mục output:

| Agent | Nhánh | Worktree | Port API (UI) | `ASF_DATA` / Database | Output Dir | Quyền sở hữu độc quyền |
|---|---|---|---|---|---|---|
| **Agent A** | `feature/v1.2-account-provider` | `D:/ASF-Worktrees/v1.2-agent-a-account` | `8101` | `.asf_data/database/asf.sqlite` | `.asf_data/outputs` | `backend/app/ai/oauth_openai.py`, `tests/test_account_oauth.py` |
| **Agent B** | `feature/v1.2-local-tts` | `D:/ASF-Worktrees/v1.2-agent-b-local-tts` | `8102` | `.asf_data/database/asf.sqlite` | `.asf_data/outputs` | `backend/app/tts/local_piper.py`, `backend/app/tts/local_f5tts.py`, `tests/test_local_tts.py` |
| **Agent C** | `integration/account-local-v1.2` | `D:/ASF-Worktrees/integration-v1.2` | `8100` | `.asf_data/database/asf.sqlite` | `.asf_data/outputs` | `docs/V1_2_ARCHITECTURE_CONTRACT.md`, `backend/app/core/*`, `migrations/versions/007_*`, `api.py`, `worker.py`, `tests/contract/test_v12_*` |
| **Agent D** | `feature/v1.2-local-llm-qa` | `D:/ASF-Worktrees/v1.2-agent-d-local-llm` | `8103` | `.asf_data/database/asf.sqlite` | `.asf_data/outputs` | `backend/app/ai/local_llm.py`, `tests/test_local_llm.py`, benchmark 5/10/20 Local/Hybrid |
| **Agent E** | `feature/v1.2-frontend` | `D:/ASF-Worktrees/v1.2-agent-e-frontend` | `8104` (Vite `5174`) | `.asf_data/database/asf.sqlite` | `.asf_data/outputs` | `frontend/src/pages/*` (UI ChatGPT OAuth, Ollama, Local TTS, routing P01–P13) |

### Quy tắc Phát Triển Song Song & PoC Gate
1. **Không chờ `ACCOUNT_MODE` mới cho phép Local TTS phát triển:** Agent B (`feature/v1.2-local-tts`) và Agent D (`feature/v1.2-local-llm-qa`) được phép phát triển và nghiệm thu PoC Gate hoàn toàn độc lập với tiến độ `ACCOUNT_MODE` của Agent A.
2. **Chỉ tích hợp từng module sau khi đạt PoC Gate:** Agent C chỉ merge một module vào `integration/account-local-v1.2` sau khi module đó có bằng chứng đạt PoC Gate (unit + contract + offline/local verification + không hồi quy V1.1).

---

## 6. Chuẩn Hóa Bảng Finding V1.2

| Finding ID | Phạm vi | Mô tả | Chủ sở hữu | Trạng thái |
|---|---|---|---|---|
| `V12-001` | `ACCOUNT_MODE` | Xác minh thực tế `dynamic_agent_client` / OAuth PKCE trên tài khoản ChatGPT (hoặc đánh dấu `BLOCKED` nếu OpenAI không mở) | Agent A | `PENDING_POC_GATE` |
| `V12-002` | `ACCOUNT_MODE` | Xử lý 429 rolling 5h / weekly cap, lưu `account_sessions` + `QUOTA_EXHAUSTED` cooldown & UI | Agent A | `PENDING_POC_GATE` |
| `V12-003` | `LOCAL_LLM` | Kiểm chứng JSON Schema tiếng Việt & benchmark `Ollama` / `llama.cpp` trên RTX 4050 | Agent D | `PENDING_POC_GATE` |
| `V12-004` | `CONTRACT` | Hoàn thiện Unified Execution Contract (`ACCOUNT`/`LOCAL`/`API`/`MOCK`), tách `ConnectionMode` khỏi `DataMode` (`MOCK`/`LIVE`), enforce `ZERO-SURPRISE-BILLING` | Agent C | `VERIFIED_OFFLINE` |
| `V12-005` | `LOCAL_TTS` | Piper TTS ONNX tiếng Việt thực tế + FFprobe + benchmark 30/45/60p (độc lập với Account Mode) | Agent B | `PENDING_POC_GATE` |
| `V12-006` | `LOCAL_TTS` | F5-TTS Vietnamese GPU driver tích hợp `GPUCoordinator` + unload verification | Agent B | `PENDING_POC_GATE` |
| `V12-007` | `FRONTEND` | UI V1.2 cấu hình ChatGPT OAuth, Ollama loopback, Piper/F5-TTS, per-stage routing P01–P13 | Agent E | `PENDING_POC_GATE` |
| `V12-008` | `GPU_LEASE` | Thiết kế `GPUCoordinator` đa tiến trình (SQLite WAL), heartbeat, stale recovery, monotonic fencing token, và chỉ cấp GPU sau khi xác minh unload thành công | Agent C | `VERIFIED_OFFLINE` |
| `V12-009` | `QA_BENCHMARK` | Full-duration Hybrid/Local benchmark 5/10/20 truyện/ngày & fault injection | Agent D | `PENDING_POC_GATE` |
| `V12-010` | `INTEGRATION` | Migration `007_account_local_modes.py` (không duplicate `base_url`), Shared V1.2 API, Agent Isolation Matrix, PoC Gate governance & regression baseline | Agent C | `VERIFIED_OFFLINE` |
