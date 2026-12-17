# AGENT A — REAL ACCOUNT MODE POC REPORT (`ACCOUNT_PROVIDER_POC_REPORT.md`)

- **Ngày hoàn tất:** 2026-12-14
- **Baseline:** `f0cd762a3ae06550a04e2fed16ca96ea41be396c`
- **Branch:** `feature/v1.2-account-provider`
- **Kết luận cuối cùng:** **`VERIFIED_LIVE — PASS`** *(Đã xác minh thành công toàn tuyến tài khoản ChatGPT Plus thật bằng OAuth 2.0 + OIDC + PKCE S256 chính thức: đăng nhập, cấp quyền `chatgpt.tokens.use.direct`, tải danh sách model, gửi đúng 1 request Structured JSON trên `gpt-6.2-sol` với `$0` phí API ngoài gói, xoay vòng `refresh_token` thật, thu hồi token từ xa `revoked_remote=True`, và xóa sạch Windows Credential Manager).*

---

## 1. Đối Chiếu `oauth_openai.py` Với Tài Liệu Sign in with ChatGPT Chính Thức (Mục 1 & 2)

Đã đối chiếu trực tiếp với **OpenID Connect Discovery Document chính thức của OpenAI** (`https://auth.openai.com/.well-known/openid-configuration`, xác minh ngày 2026-12-14) và kiểm chứng thực tế trên luồng sống:

| Tham số | Baseline `f0cd762` (`oauth_openai.py`) | Chuẩn chính thức OpenAI (xác minh live 2026-12-14) | Kết quả xử lý |
|---|---|---|---|
| **Issuer** | Không khai báo | `https://auth.openai.com` | Bổ sung `OPENAI_ISSUER` & `OPENAI_OIDC_DISCOVERY_URL` |
| **Authorization Endpoint** | `https://auth.openai.com/oauth/authorize` ❌ | `https://auth.openai.com/api/accounts/authorize` ✅ | **Đã sửa & xác minh live** |
| **Token Endpoint** | `https://auth.openai.com/oauth/token` ❌ | `https://auth.openai.com/api/accounts/oauth/token` ✅ | **Đã sửa & xác minh live (exchange + refresh)** |
| **Revocation Endpoint** | `https://auth.openai.com/oauth/revoke` ❌ | `https://auth.openai.com/api/accounts/oauth/revoke` ✅ | **Đã sửa & xác minh live (`revoked_remote=True`)** |
| **UserInfo Endpoint** | Thiếu | `https://auth.openai.com/api/accounts/oauth/userinfo` ✅ | Bổ sung `OPENAI_USERINFO_URL` |
| **Client ID** | Cố định `dynamic_agent_client` | Bootstrap `dynamic_agent_client` + `ext_agent_host_id=urn:uuid:<uuid4>` + `agent_name_hint` + `nonce`; OpenAI cấp `oaiapp_*` cố định cho máy | **Đã sửa & xác minh live** (OpenAI cấp `oaiapp_[REDACTED]`) |
| **Resource (RFC 8707)** | `https://api.openai.com/v1` | `https://api.openai.com/v1` | **Xác minh live** ✅ |
| **Scope** | `openid profile email offline_access chatgpt.tokens.use.direct` | `openid profile email offline_access resource.invoke chatgpt.tokens.use.direct` | **Đã bổ sung `resource.invoke` & xác minh live đủ 6/6 scope** |
| **Models Endpoint** | Parse `data[].id` ❌ | `GET /v1/models` trả `{"models": [{"slug": ..., "visibility": "list"}]}` | **Đã sửa hỗ trợ cả `models[].slug` và `data[].id`** |
| **Responses API Endpoint** | `POST /v1/responses` (chỉ JSON, thiếu `instructions`/`store:false`/SSE) | `POST /v1/responses` với `instructions`, `input` message array, `store: false`, hỗ trợ SSE `event:`/`data:` & `stream: true` | **Đã sửa & xác minh live với `gpt-6.2-sol`** ✅ |

### Các phát hiện kỹ thuật thực tế chỉ lộ diện khi chạy LIVE:
1. `ext_agent_host_id` dạng UUID trần bị OpenAI từ chối (`invalid_authorize_request`, `param: ext_agent_host_id`); bắt buộc phải dùng URI chuẩn **`urn:uuid:<uuid4>`** (hoặc `urn:ietf:params:oauth:jwk-thumbprint:...`).
2. `GET /v1/models` của `ACCOUNT_MODE` trả schema `models[].slug` thay vì `data[].id`.
3. `POST /v1/responses` của `ACCOUNT_MODE` yêu cầu payload chuẩn hóa (`instructions`, `input` dạng message array, `store: false`) và có thể trả về dạng SSE (`event:`/`data:`), đồng thời model reasoning dòng mới cần `max_output_tokens` đủ lớn (512 thay vì 64) để không bị cắt trước phần JSON.

---

## 2. Xử Lý V12-001, V12-002, V12-003 & Giới Hạn Windows Credential Manager (Mục 3, 4, 5, 6, 12)

### V12-001 — Kiểm tra chính xác Redirect URI bằng URL Parser (Mục 3)
- **Khắc phục:** `validate_loopback_redirect_uri()` dùng `urllib.parse.urlsplit` kiểm tra chặt: `scheme == "http"`, không có `username`/`password`, `hostname == "127.0.0.1"`, `port ∈ [1..65535]`, `netloc == f"127.0.0.1:{port}"`, không có `query`/`fragment`, không chứa khoảng trắng/ký tự điều khiển, path callback hợp lệ không có `..`.
- **Kiểm chứng:** 17/17 test case (`test_v12_001_*`) PASS.

### V12-002 — Xác minh Scope được cấp thực tế, không tự mặc định quyền (Mục 4)
- **Khắc phục:** Không bao giờ mặc định `OPENAI_SIWC_SCOPE` khi phản hồi thiếu `scope`. Lưu chính xác `granted_scopes` từ token response; `ChatGPTOAuthProvider` bắt buộc gọi `_assert_usage_scope()` và fail-closed `403 oauth_scope_missing` nếu thiếu `chatgpt.tokens.use.direct`.
- **Kiểm chứng:** 3/3 unit test (`None`, `""`, `"openid profile email"`) PASS + xác minh live đủ 6/6 scope.

### V12-003 — Bảo vệ Refresh Token đồng thời (Mục 5)
- **Khắc phục:** `threading.RLock()` kèm double-checked locking trong `OpenAIOAuthManager` bảo vệ `get_valid_access_token()`, `handle_callback()`, `logout_and_revoke()`.
- **Kiểm chứng:** `test_v12_003_concurrent_refresh_executes_exactly_once` (8 thread đồng thời với barrier → gọi `/api/accounts/oauth/token` đúng 1 lần) PASS.

### Giới hạn lưu token của Windows Credential Manager (Mục 6)
- **Đo thực nghiệm trực tiếp trên Windows 11 (`win32cred.CredWrite`):**
  - `1280` ký tự (`2560` bytes UTF-16-LE): **OK**
  - `1281` ký tự (`2562` bytes UTF-16-LE): **FAIL** (`WinError 1783: The stub received bad data`)
- **Khắc phục:** Lưu phân mảnh an toàn (`MAX_VAULT_CHUNK_CHARS = 1000`, <= `2000` bytes UTF-16-LE/mục) tại `ASF:oauth:openai:part:{i}` kèm manifest kiểm toàn vẹn SHA-256 tại `ASF:oauth:openai`; xóa sạch manifest + toàn bộ `:part:{i}` khi logout.
- **Kiểm chứng:**
  - Offline/Real Vault test (`test_real_windows_credential_manager_chunked_roundtrip`, > 3300 ký tự): **PASS**.
  - Live ChatGPT Plus login: **`vault_chunked: true`** — xác nhận token thật của OpenAI thực sự vượt ngưỡng đơn mục và cơ chế phân mảnh đã lưu/đọc xuyên qua lần restart server thành công 100%.

---

## 3. Callback Localhost & Giao Diện PoC Tối Thiểu (Mục 7)

- **File:** `backend/app/ai/oauth_poc_server.py` (cô lập hoàn toàn trong module của Agent A, không sửa `backend/app/api.py`, `migrations/`, `frontend/`).
- **Địa chỉ:** `http://127.0.0.1:8765/` (loopback-only, CSRF bảo vệ mọi POST endpoint, tuyệt đối không lộ token ra HTML/JSON/URL/log).
- **Callback:** `http://127.0.0.1:8765/api/v1/auth/openai/callback`.

---

## 4. Bằng Chứng Xác Minh Thực Tế Tài Khoản ChatGPT Plus (Mục 8, 9, 10, 11)

### Mục 8 — Project Owner trực tiếp đăng nhập & cấp quyền: **PASS**
- Tài khoản và account_id đã được ẩn.
- `client_id` động được OpenAI cấp: `oaiapp_[REDACTED]`
- `granted_scopes` thực tế: `["chatgpt.tokens.use.direct", "email", "offline_access", "openid", "profile", "resource.invoke"]`
- `has_direct_usage_scope`: `true`, `has_refresh_token`: `true`, `vault_chunked`: `true`

### Mục 9 & 10 — Gửi đúng 1 request ngắn sau phê duyệt & xác minh Structured JSON, usage, quota: **PASS**
```json
{
  "ok": true,
  "model": "gpt-6.2-sol",
  "mode": "ACCOUNT_MODE",
  "cost_microusd": 0,
  "paid_fallback": false,
  "complete": true,
  "structured_json_valid": true,
  "parsed_json": {
    "status": "ok",
    "mode": "ACCOUNT_MODE",
    "summary_vi": "Xác minh Account Mode thành công"
  },
  "usage": {
    "input_tokens": 103,
    "output_tokens": 30
  },
  "quota_headers": {}
}
```
- **Structured JSON:** Hợp lệ 100% theo `json_schema` (`strict: true`), `complete: true`.
- **Usage:** `input_tokens = 103`, `output_tokens = 30`.
- **Chi phí ngoài phê duyệt:** `cost_microusd = 0`, `paid_fallback = false`, không mua credit, không dùng Paid API Key.
- **Lưu ý quota headers:** OpenAI không trả header `x-ratelimit-*` trên phản hồi thành công này (`quota_headers: {}`); khi chạm giới hạn `429`, `ChatGPTOAuthProvider` bắt `retry-after` và ném `QuotaExhaustedError` fail-closed (không fallback Paid API).

### Mục 11 — Kiểm tra Refresh Token, Token Expiry, Logout & Revoke: **PASS**
- **Refresh Token (Live):** `POST /api/v1/auth/openai/refresh` → `200 OK`, `expires_at` gia hạn thành công từ `1797216788.719073` → `1797219350.065083`.
- **Token Expiry (Unit Test):** `test_expired_token_without_refresh_token_raises_oauth_expired` (`401 oauth_expired`) và `test_v12_003_concurrent_refresh_executes_exactly_once` PASS.
- **Logout & Revoke (Live):** `POST /api/v1/auth/openai/logout` → `{"logged_out": true, "revoked_remote": true}`, trạng thái chuyển ngay sang `connected: false`, `vault_chunked: false`, toàn bộ mảnh token trong Windows Credential Manager đã bị xóa sạch.

---

## 5. Kết Quả Kiểm Thử Tự Động & Kiểm Tra An Toàn

- **Pytest:** `.venv\Scripts\python.exe -m pytest tests/test_account_oauth.py tests/contract/test_v12_poc_contracts.py -q` → **32/32 PASSED**.
- **Tuân thủ tuyệt đối các ràng buộc:**
  - Không sử dụng cookie.
  - Không lấy mật khẩu.
  - Không sử dụng API nội bộ không công bố.
  - Không tự mua credit.
  - Không fallback sang Paid API.
  - Không lưu bất kỳ token/key nào trong Git, SQLite, log hoặc frontend.
