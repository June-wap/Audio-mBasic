# AI Story Factory V1.2 — Kiến Trúc & Hợp Đồng `Account & Local AI Edition`

- **Phiên bản:** `V1.2-account-local` (Audio-Only; Phase 6 Video Render giữ nguyên `REMOVED_FROM_SCOPE`)
- **Nhánh tích hợp V1.2:** `integration/account-local-v1.2` (tách từ V1.1 RC baseline `ccfe3e8834ac45779b809097cd2b5f0bb16da5e9`)
- **Nguyên tắc bất biến:** Bảo toàn 100% V1.1 (`230/230` regression tests, `AI Gateway`, `Story Engine`, `Quality Engine`, `Approval Gate 3 điểm`, `Audio Engine`, `migrations 001..006`).

---

## 1. Unified Execution Contract (4 Chế Độ Thực Thi)

Mọi công đoạn (`P01`–`P13` và `TTS`) chọn độc lập 1 trong 4 chế độ thực thi (`ExecutionMode`):

| Chế độ | Mô tả | Nguồn xác thực | Chi phí API phát sinh | Nhãn UI / Manifest |
|---|---|---|---|---|
| `MOCK_MODE` | Mô phỏng cục bộ (mặc định kiểm thử) | Không cần | `$0` | `simulation: true`, `mode: "MOCK"` |
| `LOCAL_MODE` | Ollama / `llama.cpp` (`127.0.0.1`) + Piper / F5-TTS | Không cần (chỉ bind loopback) | `$0` | `simulation: false`, `mode: "LOCAL"` |
| `ACCOUNT_MODE` | **Sign in with ChatGPT** (OAuth 2.0 + OIDC + PKCE chính thức) | OAuth Token trong `WindowsVault` (`ASF:oauth:openai`) | `$0` ngoài gói Plus/Pro | `simulation: false`, `mode: "ACCOUNT"` |
| `API_MODE` | OpenAI / Gemini API Key (giữ nguyên V1.1) | API Key trong `WindowsVault` (`ASF:ai:*`, `ASF:tts:*`) | Theo đơn giá (hoặc `$0` Gemini Free Tier) | `simulation: false`, `mode: "LIVE"` |

### Quy tắc bất biến chống phát sinh phí ngoài ý muốn (`ZERO-SURPRISE-BILLING`)
1. **No Paid Fallback:** Khi `ACCOUNT_MODE` hết hạn mức (`429` / weekly cap) hoặc `LOCAL_MODE` lỗi kết nối, hệ thống **tuyệt đối không tự chuyển sang `API_MODE` trả phí** trừ khi `allow_paid_fallback === true` VÀ đã có ngân sách duyệt tường minh.
2. **No Auto Credit Purchase:** Không bao giờ gửi yêu cầu mua thêm credit hoặc bật overage billing trên tài khoản ChatGPT.
3. **No Cookie / Undocumented API:** Cấm tuyệt đối đọc cookie trình duyệt, `edge-tts`, hay gọi endpoint nội bộ không công bố của OpenAI/Google/Anthropic.
4. **Approval Gate giữ nguyên:** Kịch bản `MOCK_MODE` không bao giờ kích hoạt Audio ở `LOCAL_MODE`/`API_MODE`/`ACCOUNT_MODE` nếu chưa qua Quality Gate & Approval hợp lệ.

---

## 2. Hợp Đồng OAuth 2.0 + PKCE cho `ACCOUNT_MODE` (OpenAI SIWC)

- **Endpoint chính thức:**
  - Authorization: `https://auth.openai.com/oauth/authorize`
  - Token / Refresh: `https://auth.openai.com/oauth/token`
  - Revocation: `https://auth.openai.com/oauth/revoke`
  - Resource: `https://api.openai.com/v1`
- **Client & PKCE:** `client_id = "dynamic_agent_client"` (ứng dụng local/open-source, không cần client secret), `code_challenge_method = "S256"`, random `state` chống CSRF, loopback redirect `http://127.0.0.1:<port>/api/v1/auth/openai/callback`.
- **Scopes:** `openid profile email offline_access chatgpt.tokens.use.direct`.
- **Vòng đời Credential (`WindowsVault`):**
  - Lưu gói JSON `{access_token, refresh_token, expires_at, scope, account_id, email}` duy nhất trong `WindowsVault` tại key `ASF:oauth:openai`.
  - Không bao giờ ghi `access_token` / `refresh_token` vào SQLite, log, manifest hay response API.
  - Refresh tự động trước khi hết hạn (`expires_at - 60s`) bên ngoài giao dịch ghi SQLite.
  - Logout gọi endpoint `/oauth/revoke` (best-effort) rồi **xóa ngay** khỏi `WindowsVault`.
- **Quota Control:**
  - Khi nhận `429` hoặc `quota_exceeded`: đặt trạng thái provider `QUOTA_EXHAUSTED` kèm `retry_after` (lưu trong `account_quotas`), dừng worker lịch sự (`WAITING_RETRY` / `PAUSED`), hiển thị rõ trên UI.

---

## 3. Hợp Đồng Điều Phối GPU / VRAM (`RTX 4050 6 GB`)

Trên máy đích `RTX 4050 Laptop (6 GB VRAM)`, `Ollama` (LLM ~4.7 GB VRAM) và `F5-TTS` (TTS ~3.5 GB VRAM) **không thể chiếm GPU đồng thời**:

- **`GPUCoordinator` (`backend/app/core/gpu_coordinator.py`):**
  - Quản lý khóa độc quyền GPU (`slot ∈ {"llm_local", "tts_f5"}`, file-lock + thread-lock cục bộ).
  - Trước khi cấp GPU cho `tts_f5`: gửi lệnh unload tới Ollama (`POST http://127.0.0.1:11434/api/generate` với `keep_alive: 0`) để giải phóng VRAM sạch sẽ.
  - **`PiperTTSProvider` (CPU ONNX)** không cần khóa GPU (`uses_gpu = False`), có thể chạy song song trên CPU mà không ảnh hưởng VRAM.

---

## 4. Thiết Kế Migration `007_account_local_modes.py` (Chỉ Agent C cấp số sau PoC Gate)

> **Chưa áp dụng trong giai đoạn PoC.** Chỉ tạo `007_account_local_modes.py` (`down_revision = "006"`) sau khi PoC `ACCOUNT_MODE` + `LOCAL_TTS` được Project Owner duyệt chuyển sang giai đoạn phát triển song song:
- `ALTER TABLE providers ADD COLUMN auth_mode TEXT NOT NULL DEFAULT 'API_KEY'` (`API_KEY | OAUTH_SIWC | LOCAL_LOOPBACK | MOCK`)
- `ALTER TABLE providers ADD COLUMN base_url TEXT` (chỉ chấp nhận `http://127.0.0.1:*` hoặc `http://localhost:*` cho `LOCAL_LOOPBACK`)
- `ALTER TABLE routes ADD COLUMN execution_mode TEXT NOT NULL DEFAULT 'API'` (`MOCK | LOCAL | ACCOUNT | API`)
- `CREATE TABLE account_sessions (provider TEXT PRIMARY KEY, account_id TEXT, email TEXT, scope TEXT, status TEXT, quota_reset_at REAL, updated_at REAL)` *(không lưu token)*

---

## 5. Phân Định Quyền Sở Hữu Song Song V1.2 (Sau PoC Gate)

| Agent | Nhánh khuyến nghị | Quyền sở hữu độc quyền |
|---|---|---|
| **Agent A** | `feature/v1.2-account-provider` | `backend/app/ai/oauth_openai.py`, `tests/test_account_oauth.py` |
| **Agent B** | `feature/v1.2-local-tts` | `backend/app/tts/local_piper.py`, `backend/app/tts/local_f5tts.py`, `tests/test_local_tts.py` |
| **Agent C** | `integration/account-local-v1.2` | `docs/V1_2_ARCHITECTURE_CONTRACT.md`, `backend/app/core/gpu_coordinator.py`, `migrations/versions/007_*`, `api.py`, `worker.py`, `tests/contract/test_v12_poc_contracts.py` |
| **Agent D** | `feature/v1.2-local-llm-qa` | `backend/app/ai/local_llm.py`, `tests/test_local_llm.py`, benchmark 5/10/20 Local/Hybrid |
| **Agent E** | `feature/v1.2-frontend` | `frontend/src/pages/*` (UI đăng nhập ChatGPT, Ollama, Local TTS, routing P01–P13, dashboard tài nguyên) |

---

## 6. Cổng Phê Duyệt PoC (PoC Gate — Bắt Buộc Trước Khi Triển Khai Đầy Đủ)

1. **PoC 1 (`ACCOUNT_MODE`):** Kiểm chứng offline PKCE/refresh/revoke/429-no-fallback PASS + Project Owner xác minh đăng nhập thực tế trên tài khoản ChatGPT (nếu OpenAI không mở `dynamic_agent_client` cho tài khoản/khu vực này → báo cáo **`BLOCKED`** cho `ACCOUNT_MODE` và chuyển trọng tâm sang `LOCAL_MODE` + `API_MODE` Free Tier).
2. **PoC 2 (`LOCAL_MODE` LLM + TTS):** Kiểm chứng offline `LocalOpenAIProvider` (loopback-only + JSON schema + unload), `PiperTTSProvider` (`shell=False`, path safe, `$0`), `GPUCoordinator` mutual exclusion, và chạy benchmark thực tế 30/45/60p với lời thoại tiếng Việt thật khi cài binary Piper/F5-TTS + Ollama trên máy.
